"""SHARED: login, encrypted records and the activity log. Ask the team before changing this file."""
import hashlib
import hmac
import json
import os
import sqlite3
from datetime import datetime, timedelta

from cryptography.fernet import Fernet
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
            create table if not exists log(id integer primary key autoincrement, at text, who text, action text, target text, seal text);""")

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
        return f"CASE-{number:04d}"

    def load_cases(self):
        with self.db() as db:
            rows = db.execute("select id, made_at, made_by, status, secret from cases order by id").fetchall()
        return [{**json.loads(self.box.decrypt(r[4])), "record_id": f"CASE-{r[0]:04d}", "date_from": r[1][:10],
                 "made_by": r[2], "status": r[3]} for r in rows]

    def change_case(self, who, case_id, case, action="details corrected"):
        """Save corrected details. The complaint text itself never changes."""
        with self.db() as db:
            db.execute("update cases set secret=? where id=?", (self.box.encrypt(json.dumps(case).encode()), int(case_id.split("-")[1])))
        self.write_log(who, action, case_id)

    def close_case(self, who, case_id):
        with self.db() as db:
            done = db.execute("update cases set status='closed' where id=?", (int(case_id.split("-")[1]),)).rowcount
        if done: self.write_log(who, "case closed", case_id)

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
