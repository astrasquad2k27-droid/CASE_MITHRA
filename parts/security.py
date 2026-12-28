"""SHARED: login, encrypted records and the activity log. Ask the team before changing this file."""
import hashlib
import hmac
import json
import os
import sqlite3
from datetime import datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from werkzeug.security import check_password_hash, generate_password_hash

ROLES = ("officer", "supervisor")
MAX_TRIES, LOCK_MINUTES = 5, 15
NOBODY = generate_password_hash("no such user")


def now():
    return datetime.now().isoformat(timespec="seconds")


class Vault:
    def __init__(self, path, data_key, log_key):
        self.path, self.box, self.log_key = path, Fernet(data_key), log_key.encode()
        with self.db() as db:
            db.executescript("""
            create table if not exists users(name text primary key, password text, role text, tries int default 0, locked_until text default '');
            create table if not exists cases(id integer primary key autoincrement, made_at text, made_by text, status text default 'open', secret blob);
            create table if not exists log(id integer primary key autoincrement, at text, who text, action text, target text, seal text);
            create table if not exists events(id integer primary key autoincrement, case_id integer, at text, who text, kind text, secret blob);
            create table if not exists evidence(id integer primary key autoincrement, case_id integer, at text, who text, secret blob, data blob);""")

    def db(self):
        return sqlite3.connect(self.path, timeout=10)

    # Login
    def add_user(self, name, password, role):
        if role not in ROLES: raise ValueError("Role must be officer or supervisor")
        if len(password) < 10: raise ValueError("Use at least 10 characters")
        with self.db() as db:
            db.execute("insert into users(name, password, role) values(?,?,?)", (name, generate_password_hash(password), role))
        self.write_log("system", "user added", f"{name} ({role})")

    def login(self, name, password):
        """Return the role, or None. Five wrong tries lock the account for 15 minutes."""
        with self.db() as db:
            row = db.execute("select password, role, tries, locked_until from users where name=?", (name,)).fetchone()
        good = check_password_hash(row[0] if row else NOBODY, password)
        if row and row[3] > now(): good = False
        elif row:
            tries = 0 if good else row[2] + 1
            until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds") if tries >= MAX_TRIES else ""
            with self.db() as db:
                db.execute("update users set tries=?, locked_until=? where name=?", (0 if until else tries, until, name))
        self.write_log(name if row else "unknown", "login" if row and good else "login failed", "")
        return row[1] if row and good else None

    # Records: the complaint is encrypted, and there is no delete function on purpose
    def save_case(self, who, case):
        with self.db() as db:
            number = db.execute("insert into cases(made_at, made_by, secret) values(?,?,?)",
                                (now(), who, self.box.encrypt(json.dumps(case).encode()))).lastrowid
        self.write_log(who, "case saved", f"CASE-{number:04d}")
        self.add_event(who, f"CASE-{number:04d}", "registered", "Complaint registered")
        return f"CASE-{number:04d}"

    def load_cases(self):
        with self.db() as db:
            rows = db.execute("select id, made_at, made_by, status, secret from cases order by id").fetchall()
        return [{**json.loads(self.box.decrypt(r[4])), "record_id": f"CASE-{r[0]:04d}", "date_from": r[1][:10], "made_at": r[1],
                 "made_by": r[2], "status": r[3]} for r in rows]

    def change_case(self, who, case_id, case, action="details corrected"):
        """Save corrected details. The complaint text itself never changes."""
        with self.db() as db:
            db.execute("update cases set secret=? where id=?", (self.box.encrypt(json.dumps(case).encode()), int(case_id.split("-")[1])))
        self.write_log(who, action, case_id)

    def _move(self, who, case_id, new, allowed, action, reason):
        """Change the status only from an allowed one, so a case is never closed or reopened twice."""
        if not reason.strip(): raise ValueError("Write a reason")
        with self.db() as db:
            done = db.execute(f"update cases set status=? where id=? and status in ({','.join('?' * len(allowed))})", (new, int(case_id.split("-")[1]), *allowed)).rowcount
        if done:
            self.write_log(who, action, case_id)
            self.add_event(who, case_id, new, reason.strip())
        return bool(done)

    def close_case(self, who, case_id, reason="No reason was written"):
        return self._move(who, case_id, "closed", ("open", "reopened"), "case closed", reason)

    def reopen_case(self, who, case_id, reason):
        """The same case continues with the same number. Nothing from before is changed."""
        return self._move(who, case_id, "reopened", ("closed",), "case reopened", reason)

    # History: lines are only added. Each one is encrypted, and its fingerprint is written in the sealed log
    def add_event(self, who, case_id, kind, text, **more):
        secret = self.box.encrypt(json.dumps({"text": text, **more}).encode())
        with self.db() as db:
            number = db.execute("insert into events(case_id, at, who, kind, secret) values(?,?,?,?,?)", (int(case_id.split("-")[1]), now(), who, kind, secret)).lastrowid
        self.write_log(who, "history line", f"{case_id} #{number} {kind} {hashlib.sha256(secret).hexdigest()[:16]}")

    def events(self, case_id):
        with self.db() as db:
            rows = db.execute("select id, at, who, kind, secret from events where case_id=? order by id", (int(case_id.split("-")[1]),)).fetchall()
        return [{"id": i, "at": at, "who": who, "kind": kind, **json.loads(self.box.decrypt(secret))} for i, at, who, kind, secret in rows]

    def all_events(self):
        """{case number: its history}. Used by the pages that show every case."""
        found = {}
        with self.db() as db:
            rows = db.execute("select id, case_id, at, who, kind, secret from events order by id").fetchall()
        for i, case, at, who, kind, secret in rows:
            found.setdefault(f"CASE-{case:04d}", []).append({"id": i, "at": at, "who": who, "kind": kind, **json.loads(self.box.decrypt(secret))})
        return found

    # Evidence: the file is encrypted, and its SHA-256 mark is written in the history. There is no delete function on purpose
    def add_evidence(self, who, case_id, details, data=None, after_closing=False):
        mark = hashlib.sha256(data).hexdigest() if data else ""
        details = {**details, "sha256": mark, "size": len(data or b"")}
        with self.db() as db:
            number = db.execute("insert into evidence(case_id, at, who, secret, data) values(?,?,?,?,?)", (int(case_id.split("-")[1]), now(), who, self.box.encrypt(json.dumps(details).encode()),
                                self.box.encrypt(data) if data else None)).lastrowid
        self.write_log(who, "evidence added", f"{case_id} EV-{number:04d}")
        self.add_event(who, case_id, "evidence", f"{details['name']} ({details['kind']})", evidence=f"EV-{number:04d}", sha256=mark, after_closing=after_closing)
        return f"EV-{number:04d}"

    def evidence(self, case_id=None):
        """Every item without its file, newest first. The review comes from the history."""
        with self.db() as db:
            rows = db.execute("select id, case_id, at, who, secret, data is not null from evidence order by id desc").fetchall()
        items = [{"id": f"EV-{i:04d}", "case": f"CASE-{case:04d}", "at": at, "who": who, "has_file": bool(there), **json.loads(self.box.decrypt(secret))} for i, case, at, who, secret, there in rows if case_id in (None, f"CASE-{case:04d}")]
        reviews = {e["evidence"]: e for lines in ([self.events(case_id)] if case_id else self.all_events().values()) for e in lines if e["kind"] == "evidence_review"}
        return [{**item, "review": reviews.get(item["id"]), "status": reviews[item["id"]]["state"] if item["id"] in reviews else "Not reviewed"} for item in items]

    def evidence_file(self, evidence_id):
        """(file, unchanged). The mark is read from the history, so changing the file and its own record is still noticed."""
        number = int(evidence_id.split("-")[1])
        with self.db() as db:
            row = db.execute("select case_id, data from evidence where id=?", (number,)).fetchone()
        if not row or row[1] is None: return None, False
        mark = next((e.get("sha256") for e in self.events(f"CASE-{row[0]:04d}") if e["kind"] == "evidence" and e.get("evidence") == evidence_id), None)
        try: data = self.box.decrypt(row[1])
        except InvalidToken: return None, False
        return data, hashlib.sha256(data).hexdigest() == mark

    def changed_evidence(self):
        return [item["id"] for item in self.evidence() if item["sha256"] and not self.evidence_file(item["id"])[1]]

    # Users, for the administration page. Passwords are never shown
    def users(self):
        with self.db() as db:
            return [{"name": n, "role": r, "locked": until > now()} for n, r, until in db.execute("select name, role, locked_until from users order by name")]

    def unlock(self, who, name):
        with self.db() as db: db.execute("update users set tries=0, locked_until='' where name=?", (name,))
        self.write_log(who, "user unlocked", name)

    def last_opened(self, who, case_id):
        with self.db() as db:
            row = db.execute("select at from log where who=? and action='case opened' and target=? order by id desc limit 1", (who, case_id)).fetchone()
        return row[0] if row else ""

    def changed_events(self):
        """Numbers of history lines that were changed or removed after they were written."""
        with self.db() as db:
            now_there = {i: (kind, hashlib.sha256(secret).hexdigest()[:16]) for i, kind, secret in db.execute("select id, kind, secret from events")}
            written = [t.split() for (t,) in db.execute("select target from log where action='history line'")]
        return [int(w[1][1:]) for w in written if now_there.get(int(w[1][1:])) != (w[2], w[3])]

    # Activity log: every line is sealed together with the line before it
    def _seal(self, before, *parts):
        return hmac.new(self.log_key, "|".join([before, *parts]).encode(), hashlib.sha256).hexdigest()

    def write_log(self, who, action, target):
        with self.db() as db:
            db.execute("begin immediate")
            last = db.execute("select seal from log order by id desc limit 1").fetchone()
            line = (now(), who, action, target)
            db.execute("insert into log(at, who, action, target, seal) values(?,?,?,?,?)", (*line, self._seal(last[0] if last else "", *line)))

    def read_log(self, limit=200):
        with self.db() as db:
            return db.execute("select id, at, who, action, target from log order by id desc limit ?", (limit,)).fetchall()

    def broken_log_line(self):
        """Return the first changed line number, or None when the log is clean."""
        before = ""
        with self.db() as db:
            for number, *line, seal in db.execute("select id, at, who, action, target, seal from log order by id"):
                if not hmac.compare_digest(seal, self._seal(before, *line)): return number
                before = seal
        return None

    def backup(self, folder):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"mo_matcher_{datetime.now():%Y%m%d_%H%M%S}.db")
        copy = sqlite3.connect(path)
        with self.db() as db: db.backup(copy)
        copy.close()
        self.write_log("system", "backup made", os.path.basename(path))
        return path
