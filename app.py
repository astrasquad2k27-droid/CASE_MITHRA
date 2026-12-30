"""MEMBER 2 owns this file. It joins the parts and the screens.
Command Centre /, All Cases /cases, Investigation Workspace /workspace and /case/<number>, Intelligence /intelligence, Evidence /evidence, Reports /reports, Administration /admin.
The older addresses (/matches, /result, /steps, /groups, /links, /connections, /records, /overview, /activity, /ai) still work and open the new place."""
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for

from parts import ai, clues, connect, explain, fir, grouper, guide, intake, leads, linker, matcher, messy, overview, questions, reader, rules, workflow
from parts.security import Vault

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.getenv("MO_DB", os.path.join(HERE, "data", "mo_matcher.db"))
if not os.getenv("SECRET_KEY") or not os.getenv("DATA_KEY"):
    raise SystemExit("Run this first: python manage.py setup")
app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=11_000_000)  # evidence files. Every other form is limited to 100 KB in guard()
vault = Vault(DB, os.environ["DATA_KEY"], os.environ["SECRET_KEY"])


def first_supervisor(box):
    """A server without a command line cannot run manage.py adduser. FIRST_USER and FIRST_PASSWORD make one supervisor, only while there are no users."""
    name, password = os.getenv("FIRST_USER", "").strip(), os.getenv("FIRST_PASSWORD", "")
    if not name or not password or box.users(): return False
    try: box.add_user(name, password, "supervisor")
    except ValueError as e: print("FIRST_USER was not added:", e, flush=True)
    except sqlite3.IntegrityError: pass  # another worker added it at the same moment
    else: return True
    return False


first_supervisor(vault)


def load_cases():
    with open(os.path.join(HERE, "data", "theft_firs.csv"), newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    for c in cases:
        c["latitude"], c["longitude"] = float(c["latitude"]), float(c["longitude"])
        c["mo"] = rules.extract(c["fir_contents"])  # rules only, so the free AI limit is not used up
    return cases


app.template_filter("public")(fir.public)  # hides caste and religion
CASES = load_cases()
ON_SCREEN = {}  # the complaint each officer is looking at


def current():
    return ON_SCREEN.get(session["user"], {})


def all_cases():
    return CASES + vault.load_cases()  # sample cases and saved cases, so groups update with every new case


@app.before_request
def guard():
    """Every page needs a login, and every form needs its hidden token."""
    if request.endpoint in ("login", "static"):
        pass
    elif "user" not in session:
        return redirect(url_for("login"))
    if request.method == "POST" and request.endpoint != "add_evidence" and (request.content_length or 0) > 100_000: abort(413)
    if request.method == "POST" and not secrets.compare_digest(request.form.get("token", ""), session.get("token", "none")):
        abort(400, "The form is too old. Open the page again.")


@app.after_request
def protect(answer):
    answer.headers.update({"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
    answer.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    return answer


@app.route("/login", methods=["GET", "POST"])
def login():
    session.setdefault("token", secrets.token_hex(16))
    if request.method == "POST":
        role = vault.login(request.form.get("name", "").strip(), request.form.get("password", ""))
        if role:
            session.clear()
            session.permanent = True
            session.update(user=request.form["name"].strip(), role=role, token=secrets.token_hex(16))
            return redirect(url_for("home"))
        return render_template("login.html", wrong=True), 401
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    vault.write_log(session["user"], "logout", "")
    ON_SCREEN.pop(session["user"], None)
    session.clear()
    return redirect(url_for("login"))


NUMBERS = ("suspect_vehicle", "suspect_phone", "suspect_account")
MORE = ("other_vehicles", "other_parts", "property_id_no", "own_numbers")  # more numbers of the thief, and the number of a stolen vehicle


def study(text, vehicle="", mo=None, skip="", phone="", account="", more=None, pool=None):
    """mo is given when an officer corrected the details. skip is the case itself, so it is not its own match."""
    mo = mo or reader.extract(text)
    vehicle, part = messy.split_vehicle(vehicle)
    place = rules.AREAS.get(mo.get("area"), (0.0, 0.0))
    case = {"record_id": "NEW", "fir_contents": text, "suspect_vehicle": vehicle, "suspect_phone": phone, "suspect_account": account, "partial_vehicle": part, **(more or {}), "mo": mo, "theft_date": mo.get("date", ""), "latitude": place[0], "longitude": place[1]}
    old = [c for c in (pool or all_cases()) if c["record_id"] != skip]
    matches = matcher.find_matches(mo, old)
    links = [l for l in linker.find_links(old + [case]) if "NEW" in l[:2]]
    # Strong lead needs both in the same old case: a high score and a shared detail
    linked = {i for l in links for i in l[:2] if i != "NEW"}
    linked_best = max((m["score"] for m in matcher.find_matches(mo, [c for c in old if c["record_id"] in linked])), default=0)
    best = matches[0]["score"]
    level = matcher.lead_level(best, bool(links) and (best < matcher.STRONG or linked_best >= matcher.STRONG))
    return {"case": case, "mo": mo, "matches": matches, "links": links, "linked": sorted(linked), "level": level,
            "clues": [{**c, "words": fir.exact(c["words"], text) or c["words"]} for c in clues.find_clues(fir.story(text))], "pattern": clues.pattern(mo, old), "possible": clues.possible_numbers(case, old),
            "steps": guide.next_steps(mo, level, matches, links)}


def use_watch_list(result, was_watched=False):
    """Find similar cases on the watch list, then add this case if its method is known and new.
    A case that was already on the list gets its new details."""
    result["alerts"] = [c for c in matcher.check_watch_list(DB, result["mo"]) if c != result["saved_as"]]
    result["watched"] = was_watched or (result["level"] == "New method" and bool(result["mo"]["method"]))
    if result["watched"]:
        matcher.save_to_watch_list(DB, result["saved_as"], result["mo"])


@app.context_processor
def helpers():
    return {"found_case": lambda i: i.startswith("CASE-") or any(c["record_id"] == i for c in CASES), "nice_date": messy.nice_date, "ago": workflow.ago, "pretty": rules.pretty, "hide_number": linker.hide_number, "names": rules.FIELDS, "token": session.get("token", ""), "user": session.get("user"), "role": session.get("role")}


def automatic(case_id, kind, text):
    """A line in the history for work done by the app itself, so nobody takes it for an officer's work."""
    vault.add_event("Case Mithra", case_id, kind, text, auto=True)


def tell_connections(now, words="Compared the case with older cases."):
    joined = connect.for_case(now, [c for c in all_cases() if c["record_id"] != now["saved_as"]])
    automatic(now["saved_as"], "auto_links", f"{words} " + (f"Possible connections: {', '.join(j['case'] for j in joined[:6])}{' and more' if len(joined) > 6 else ''}. Not verified." if joined else "No possible connection was found."))
    return joined


@app.route("/", methods=["POST"])
@app.route("/new", methods=["GET", "POST"])
def complaint():
    if request.method == "POST" and request.form["complaint"].strip():
        text = request.form["complaint"]
        mo = reader.finish({**reader.extract(text, story=True), "date": messy.real_date(request.form.get("date", "")) or fir.event(text)["date"]})
        result = study(text, request.form.get("vehicle", ""), mo)
        case_id = result["saved_as"] = vault.save_case(session["user"], result["case"])
        use_watch_list(result)
        ON_SCREEN[session["user"]] = result
        model = ai.chosen()[0]
        found = [rules.FIELDS[f].lower() for f in rules.FIELDS if mo.get(f)]
        automatic(case_id, "auto_read", f"Read the complaint with {'the written rules and ' + model['name'] if model and ai.LOG and ai.LOG[0]['ok'] else 'the written rules'}. Found: {', '.join(found) or 'no clear details'}.")
        automatic(case_id, "auto_questions", f"Prepared {len(questions.build(result['case'])[0]) + len(messy.missing(mo))} questions that fit this complaint.")
        tell_connections(result)
        if result["alerts"]: automatic(case_id, "auto_alert", f"Similar to {', '.join(result['alerts'])} on the watch list.")
        flash(f"{case_id} is registered.")
        return redirect(url_for("case_file", case_id=case_id, tab="questions", new=1))
    return render_template("complaint.html", ai=os.getenv("AI_MODE", "off").strip().lower(), today=date.today().isoformat())


BRIEFS = {}


def briefs():
    """[(case, result, brief)] for every saved case, newest activity first. Kept until something changes."""
    cases, history, items = vault.load_cases(), vault.all_events(), vault.evidence()
    key = hashlib.sha256(json.dumps([id(CASES), len(CASES), date.today().isoformat(), cases, max((e["id"] for lines in history.values() for e in lines), default=0), len(items)], default=str).encode()).hexdigest()
    if BRIEFS.get("key") != key:
        pool, rows = CASES + cases, []
        for case in cases:
            result = look(case, pool)
            joined = connect.for_case(result, [c for c in pool if c["record_id"] != case["record_id"]])
            rows.append((case, result, workflow.brief(case, result, joined, history, [e for e in items if e["case"] == case["record_id"]], len(whose(result["case"])))))
        BRIEFS.update(key=key, rows=sorted(rows, key=lambda r: r[2]["last"], reverse=True))
    return BRIEFS["rows"]


@app.route("/")
def home():
    """Command Centre: what needs work now."""
    rows, everything = briefs(), all_cases()
    active = [r for r in rows if r[0]["status"] != "closed"]
    watch = [(c["record_id"], alerts) for c, r, b in active if (alerts := [a for a in matcher.check_watch_list(DB, r["mo"]) if a != c["record_id"]])]
    alerts = [("warn", f"{case} is similar to {', '.join(others[:3])} on the watch list", url_for("case_file", case_id=case, tab="similar")) for case, others in watch[:3]]
    alerts += [("warn", f"{c['record_id']}: new information was added after closing", url_for("case_file", case_id=c["record_id"], tab="timeline")) for c, _, b in rows if b["new_info"]]
    if session["role"] == "supervisor" and (vault.broken_log_line() or vault.changed_events() or vault.changed_evidence()):
        alerts.insert(0, ("bad", "A saved record was changed outside the app", url_for("admin", view="system")))
    kinds = overview.top(everything, "theft_type", 6)
    history, today = vault.all_events(), date.today().isoformat()
    mine_first = sorted((r for r in active if r[2]["next"]), key=lambda r: (r[2]["officer"] != session["user"], not r[2]["attention"]))
    done = [{**e, "case": c} for c, lines in history.items() for e in lines if e["at"][:10] == today and e["who"] == session["user"] and e["kind"] in ("action", "answer", "link", "evidence", "evidence_review", "reviewed", "update") and e.get("state") != "Open again" or e["at"][:10] == today and e["who"] == session["user"] and e["kind"] == "lead" and e["step"] == "finished"]
    followed = sorted(((c, x) for c, _, b in active for x in b["leads"] if x["open"] and (session["role"] == "supervisor" or x["officer"] == session["user"])), key=lambda pair: leads.order(pair[1]))
    notes = sorted(({**e, "case": c} for c, lines in history.items() for e in lines if e["kind"] in ("update", "reviewed")), key=lambda e: e["id"], reverse=True)[:4]
    registered = Counter(c["made_at"][:10] for c, _, _ in rows)
    mine = {rules.pretty(k): n for k, n in Counter(c["mo"].get("theft_type") for c, _, _ in rows if c["mo"].get("theft_type")).items()}
    return render_template("home.html", followed=followed, rows=rows, active=active, attention=[r for r in rows if r[2]["attention"]], pending=sum(b["pending"] for _, _, b in active), alerts=alerts, kinds=[(n, c, mine.get(n, 0), size) for n, c, size in kinds],
                           days=workflow.activity(vault.all_events()), samples=len(CASES), work=mine_first[:5], more_work=max(0, len(mine_first) - 5), done=sorted(done, key=lambda e: e["id"], reverse=True), notes=notes, registered=registered,
                           stages=[(name, sum(b["stage"]["key"] == key or key == "review" and b["stage"]["key"] == "closed" for _, _, b in active)) for key, name in workflow.STAGES[1:5]], greeting="Good morning" if datetime.now().hour < 12 else "Good afternoon" if datetime.now().hour < 17 else "Good evening")


@app.route("/cases")
@app.route("/records", endpoint="records")
def cases():
    """All Cases: saved cases and the sample cases used for comparison."""
    ask = {k: " ".join(request.args.get(k, "").split()) for k in ("find", "status", "type", "area", "officer", "source")}
    vault.write_log(session["user"], "records opened", "")
    def fits(c):
        words = " ".join([c["record_id"], fir.public(c["fir_contents"]), c.get("police_station") or "", *map(rules.pretty, (c["mo"].get(f) for f in (*rules.FIELDS, "area")))]).lower()
        return all(w in words for w in ask["find"].lower().split()) and ask["type"] in ("", c["mo"].get("theft_type")) and ask["area"] in ("", c["mo"].get("area"))
    rows = [r for r in briefs() if fits(r[0]) and ask["officer"] in ("", r[2]["officer"]) and (not ask["status"] or r[0]["status"] == ask["status"] or ask["status"] == "active" and r[0]["status"] != "closed" or ask["status"] == "attention" and r[2]["attention"])]
    samples = [c for c in sorted(CASES, key=lambda c: c["date_from"], reverse=True) if fits(c)]
    return render_template("cases.html", ask=ask, rows=rows, samples=samples, total=len(briefs()), all_samples=len(CASES), types=sorted(rules.BY_TYPE), areas=sorted(rules.AREAS), officers=sorted({b["officer"] for _, _, b in briefs()}))


@app.route("/workspace")
def workspace():
    """Every active case under its current stage. Mine first."""
    who = request.args.get("who", "")
    active = [r for r in briefs() if r[0]["status"] != "closed" and who in ("", r[2]["officer"])]
    columns = [(name, [r for r in active if r[2]["stage"]["key"] == key or key == "review" and r[2]["stage"]["key"] == "closed"]) for key, name in workflow.STAGES[1:5]]
    return render_template("workspace.html", columns=columns, who=who, now=current(), total=len(active))


@app.route("/find.json")
def find():
    """Quick find (Ctrl + K). Only short details, never the complaint."""
    words = request.args.get("q", "").lower().split()[:6]
    short = lambda c: {"id": c["record_id"], "text": ", ".join(x for x in (c["mo"].get("theft_type") or "Not clear yet", c["mo"].get("area"), messy.nice_date(c["mo"].get("date") or c.get("date_from"))) if x), "to": url_for("case_file", case_id=c["record_id"])}
    found = [f for f in map(short, vault.load_cases()[::-1] + CASES) if words and all(w in f"{f['id']} {f['text']}".lower() for w in words)]
    return jsonify(found[:8])


KEEP = ("answers", "ai_questions")


def is_closed(case_id):
    return any(c["record_id"] == case_id and c["status"] == "closed" for c in vault.load_cases())


def what_changed(old, new):
    """Old and new value of every detail that changed, for the case history. Numbers are hidden."""
    lines = [f"{name}: {rules.pretty(old['mo'].get(f))} \u2192 {rules.pretty(new['mo'].get(f))}" for f, name in {**rules.FIELDS, "area": "Area", "date": "Date"}.items() if (old["mo"].get(f) or "") != (new["mo"].get(f) or "")]
    for f, name in (("suspect_vehicle", "Thief's vehicle"), ("partial_vehicle", "Part of the vehicle number"), ("suspect_phone", "Thief's phone"), ("suspect_account", "Thief's account"), ("property_id_no", "Number of the property")):
        if (old.get(f) or "") != (new.get(f) or ""): lines.append(f"{name}: {linker.hide_number(old[f]) if old.get(f) else 'Not found'} \u2192 {linker.hide_number(new[f]) if new.get(f) else 'Not found'}")
    return lines


def look(case, pool=None):
    """A saved case with matches found from today's cases. Nothing is saved."""
    result = study(case["fir_contents"], case.get("suspect_vehicle") or case.get("partial_vehicle", ""), case["mo"], case["record_id"],
                   case.get("suspect_phone", ""), case.get("suspect_account", ""), {f: case[f] for f in (*MORE, *KEEP) if case.get(f)}, pool)
    result["saved_as"] = case["record_id"]
    return result


def show(case):
    """Put a saved case on the screen."""
    result = look(case)
    use_watch_list(result)
    ON_SCREEN[session["user"]] = result
    return result


def saved(case_id):
    case = next((c for c in vault.load_cases() if c["record_id"] == case_id), None)
    if not case: abort(404)
    return case


def save_answers(case_id):
    """Save the answers to the questions about this complaint. An empty answer changes nothing."""
    now = current()
    case, given = now["case"], {}
    before = case.get("answers") or {}
    for q in questions.build(case)[0]:
        text, state = " ".join(request.form.get(f"q_{q['id']}", "").split())[:300], request.form.get(f"s_{q['id']}", "")
        if text and state not in ("Unknown", "Not applicable"): state = "Known"
        if state not in questions.STATES[1:] or (state == "Known" and not text): continue
        if (state, text) != (q["state"], q["text"]): given[q["id"]] = {"state": state, "text": text, "ask": q["ask"], "by": session["user"], "at": datetime.now().isoformat(timespec="seconds")}
    if not given or is_closed(case_id): return 0
    answers = {**before, **given}
    fresh, mo = {**case, "answers": answers}, now["mo"]
    extra = {}
    if given.get("number", {}).get("state") == "Known": extra["suspect_vehicle"] = given["number"]["text"]
    who = fir.profile(fresh)
    if not mo.get("seen"):  # two of the known descriptions follow from the answers
        face, count = who.get("face", {}).get("value", "").lower(), who.get("count", {}).get("value")
        if "helmet" in face and count == "2": extra["seen"] = "Two persons with helmets"
        elif "mask" in face and count == "1": extra["seen"] = "One person with face mask"
    search_again({**mo, **extra}, "questions answered", {"answers": answers})
    for a in given.values(): vault.add_event(session["user"], case_id, "answer", f"{a['ask']} {a['state']}" + (f": {reader.hide_private(a['text'])}" if a["text"] else ""))
    return len(given)


UPDATES = ["New evidence", "Statement", "Camera video", "Laboratory report", "Property found", "Officer note"]


TABS = ("overview", "questions", "leads", "evidence", "similar", "timeline")
LEAD_STEPS = ("lead_add", "lead_progress", "lead_due", "lead_assign", "lead_finish", "lead_reopen")
LOCKED = ("answers", "ai", "action", "link", "review_request", "reviewed", "assign", *LEAD_STEPS)  # not possible while a case is closed


def go(case_id, tab="", **more):
    return redirect(url_for("case_file", case_id=case_id, tab=tab if tab in TABS else None, **more))


def change(case, do):
    """One button of the case workspace. Returns a sentence for the officer."""
    form, who, case_id = request.form, session["user"], case["record_id"]
    text, boss, closed = " ".join(form.get("text", "").split())[:2000], session["role"] == "supervisor", case["status"] == "closed"
    if do in ("close", "reopen", "reviewed", "assign") and not boss: abort(403)
    if closed and do in LOCKED: return "This case is closed. Reopen it first."
    if do in ("close", "reopen", "reviewed") and not text: return abort_with("Write a reason first.")
    if do in LEAD_STEPS: return change_lead(case_id, do)
    if do == "close": vault.close_case(who, case_id, text); return "The case is closed. New information can still be added."
    if do == "reopen": vault.reopen_case(who, case_id, text); return "The case is open again with the same number and history."
    if do == "update" and text and form.get("kind") in UPDATES:
        vault.add_event(who, case_id, "update", text, about=form["kind"], after_closing=closed); return "The update was added."
    if do == "review_request": vault.add_event(who, case_id, "review_request", text or "Sent for supervisor review"); return "Sent for supervisor review."
    if do == "reviewed": vault.add_event(who, case_id, "reviewed", text); return "The review was saved."
    if do == "assign" and form.get("to") in [u["name"] for u in vault.users()]:
        vault.add_event(who, case_id, "assigned", f"Assigned to {form['to']}", to=form["to"]); return f"Assigned to {form['to']}."
    if do == "action" and form.get("state") in ("Done", "Not needed", "Open again") and form.get("about"):
        vault.add_event(who, case_id, "action", f"{form['about'][:200]}" + (f". {text}" if text else ""), key=form.get("key", "")[:40], state=form["state"]); return "Saved."
    if do == "link" and form.get("state") in workflow.DECISIONS and any(c["record_id"] == form.get("other") for c in all_cases()):
        if form["state"] != "review" and not text: return abort_with("Write why you decided this.")
        vault.add_event(who, case_id, "link", text or "Marked for a closer look", other=form["other"], state=form["state"]); return f"The decision about {form['other']} was saved."
    if do == "answers":
        show(case)
        n = save_details(case_id)
        return f"{n} answer{'' if n == 1 else 's'} saved. Similar cases were compared again." if n else "Nothing new to save."
    if do == "ai":
        found = questions.from_ai(show(case)["case"])
        if not found: return "The AI gave no question that fits this complaint."
        vault.change_case(who, case_id, {**current()["case"], "ai_questions": found}, "AI questions added")
        automatic(case_id, "auto_questions", f"The AI suggested {len(found)} more question{'' if len(found) == 1 else 's'}.")
        return f"{len(found)} question{'' if len(found) == 1 else 's'} added. Decide if they are useful."
    return "Nothing was changed."


def change_lead(case_id, do):
    """Add or change one lead. An officer works on their own leads. Only a supervisor gives a lead to someone else."""
    form, who, boss = request.form, session["user"], session["role"] == "supervisor"
    typed = lambda name, most=300: " ".join(form.get(name, "").split())[:most]
    known, note, due = leads.build(vault.events(case_id)), typed("text", 1000), leads.good_day(form.get("due"))
    if do in ("lead_add", "lead_due") and not due: return abort_with("Choose a due date from today onwards.")
    to = typed("to") or who
    if do in ("lead_add", "lead_assign"):
        if to != who and not boss or do == "lead_assign" and not boss: abort(403)
        if to not in [u["name"] for u in vault.users()]: return abort_with("Choose an officer from the list.")

    def write(key, step, about, words, **more): vault.add_event(who, case_id, "lead", words, about=about, lead=key, step=step, **more)

    if do == "lead_add":
        task, action, after = typed("task"), form.get("action", ""), form.get("after", "")
        if not task: return abort_with("Write what has to be done.")
        if form.get("priority") not in leads.PRIORITIES: return abort_with("Choose a priority from the list.")
        if action and action not in [a[0] for a in explain.ACTIONS] or after and after not in [x["key"] for x in known]: abort(400)
        if action and any(x["action"] == action for x in known): return "This action is already a lead."
        write(secrets.token_hex(6), "added", f"Lead added for {to}, due {messy.nice_date(due)}", task, why=typed("why"), source=typed("source"), to=to, due=due, priority=form["priority"], action=action, after=after)
        return f"The lead was added for {to}."
    lead = next((x for x in known if x["key"] == form.get("lead")), None)
    if not lead: abort(404)
    if lead["officer"] != who and not boss: abort(403)
    key, task = lead["key"], lead["task"]
    if do == "lead_reopen":
        if lead["open"]: return "This lead is already open."
        if not note: return abort_with("Write why the lead is opened again.")
        write(key, "reopened", "Lead opened again", f"{task}. {note}", note=note); return "The lead is open again. Check its due date."
    if not lead["open"]: return "This lead is already finished. Open it again to change it."
    if do == "lead_progress": write(key, "progress", "Lead in progress", f"{task}. {note}" if note else task, note=note); return "The lead was updated."
    if do == "lead_due":
        if not note: return abort_with("Write why the due date changes.")
        if due == lead["due"]: return "The due date is the same as before."
        write(key, "due", f"Lead due date changed: {messy.nice_date(lead['due'])} \u2192 {messy.nice_date(due)}", f"{task}. {note}", due=due); return "The due date was changed."
    if do == "lead_assign":
        if to == lead["officer"]: return f"The lead is already with {to}."
        write(key, "assigned", f"Lead given to {to}", task, to=to); return f"The lead was given to {to}."
    if form.get("result") not in leads.RESULTS or not note: return abort_with("Choose a result and write what you found.")
    write(key, "finished", f"Lead finished: {form['result'].lower()}", f"{task}. {note}", result=form["result"], note=note)
    return "The lead is finished. If it points somewhere new, add a follow-up."


def abort_with(words):
    """A sentence that is shown as a problem, with the form still open."""
    flash(words, "problem")
    return ""


@app.route("/case/<case_id>", methods=["GET", "POST"])
def case_file(case_id):
    """Investigation Workspace for one case: a header and six tabs. Each tab shows only its own part."""
    sample = next((c for c in CASES if c["record_id"] == case_id), None)
    if sample: return render_template("sample.html", c=sample, sheet=fir.sheet(sample))
    case, bad = saved(case_id), False
    if request.method == "POST":
        words = change(case, request.form.get("do"))
        if words: flash(words)
        else: bad = True
        if not bad: return go(case_id, request.form.get("tab", ""), **({"with": request.form["with"]} if request.form.get("with") else {}))
    tab = request.values.get("tab", "overview")
    if tab not in TABS: tab = "overview"
    entered = "tab" not in request.args or current().get("saved_as") != case_id  # coming to this case, not only changing the tab
    before = vault.last_opened(session["user"], case_id)
    now = show(case)
    if entered: vault.write_log(session["user"], "case opened", case_id)
    others, history, items = [c for c in all_cases() if c["record_id"] != case_id], vault.all_events(), vault.evidence(case_id)
    events = history.get(case_id) or [{"id": 0, "at": case["made_at"], "who": case["made_by"], "kind": "registered", "text": "Complaint registered"}]
    joined, found = connect.for_case(now, others), whose(now["case"])
    b = workflow.brief(case, now, joined, history, items, len(found))
    closed_at = next((e["at"] for e in reversed(events) if e["kind"] == "closed"), "") if case["status"] == "closed" else ""
    later = [j for j in joined if closed_at and next((c.get("made_at", "") for c in others if c["record_id"] == j["case"]), "") > closed_at]
    more = {}
    if tab == "questions":
        left_out = questions.build(now["case"])[1]
        empty = [f for f in NUMBERS if not (now["case"].get(f) or f == "suspect_vehicle" and now["case"].get("partial_vehicle"))]
        more = {"left_out": left_out, "groups": [(g, [q for q in b["asked"] if q["group"] == g]) for g in questions.GROUPS], "core": {f: questions.core(f, now["case"]) for f in b["blanks"]}, "found": found, "empty": empty, "states": questions.STATES,
                "allowed": reader.ALLOWED, "kinds": rules.BY_TYPE, "today": date.today().isoformat(), "ai_on": ai.chosen()[0] is not None, "why": {k: w for k, _, _, w, _ in intake.MAIN}}
    elif tab == "leads":
        more = {"after": next((x for x in b["leads"] if x["key"] == request.values.get("after")), None), "typed": request.form if bad and request.form.get("do") == "lead_add" else {}, "today": date.today().isoformat(),
                "usual": (date.today() + timedelta(days=7)).isoformat(), "priorities": leads.PRIORITIES, "results": leads.RESULTS}
    elif tab == "similar":
        ids = {j["case"] for j in joined}
        other = next((c for c in others if c["record_id"] == request.args.get("with")), None)
        more = {"weaker": [m for m in now["matches"] if m["score"] >= 30 and m["case"]["record_id"] not in ids], "by_id": {c["record_id"]: c for c in others if c["record_id"] in ids}, "other": other,
                "side": other and {"details": connect.compare(now["mo"], other["mo"]) + connect.compare_people(now["case"], other), "points": connect.points(now["case"], other), "days": connect.days_apart(now["case"], other), "line": next((j for j in joined if j["case"] == other["record_id"]), None)}}
    elif tab == "overview":
        more = {"sheet": fir.sheet(now["case"]), "times": fir.timeline(case["fir_contents"]), "allowed": reader.ALLOWED, "kinds": rules.BY_TYPE, "today": date.today().isoformat(),
                "lead_due": {True: (date.today() + timedelta(days=2)).isoformat(), False: (date.today() + timedelta(days=7)).isoformat()}}
    return render_template("case.html", tab=tab, now=now, case=case, b=b, events=events, items=items, joined=joined, later=later, updates=UPDATES, kinds_of=EVIDENCE_KINDS, checked=workflow.CHECKED, decisions=workflow.DECISIONS, users=vault.users() if session["role"] == "supervisor" else [],
                           fresh=[e for e in events if before and e["at"] > before and e["who"] != session["user"]] if entered else [], new=request.args.get("new"), **more), 400 if bad else 200


# Evidence
EVIDENCE_KINDS = ["Camera video", "Photo", "Document", "Statement", "Laboratory report", "Digital record", "Physical item"]
FILES = {"jpg": ("image/jpeg", b"\xff\xd8\xff"), "jpeg": ("image/jpeg", b"\xff\xd8\xff"), "png": ("image/png", b"\x89PNG"), "webp": ("image/webp", b"RIFF"), "pdf": ("application/pdf", b"%PDF"),
         "mp4": ("video/mp4", b"ftyp"), "mp3": ("audio/mpeg", b""), "wav": ("audio/wav", b"RIFF"), "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK"), "txt": ("text/plain", b"")}


@app.route("/evidence")
def evidence_page():
    ask = {k: request.args.get(k, "") for k in ("kind", "status", "case")}
    items = vault.evidence()
    shown = [e for e in items if ask["kind"] in ("", e["kind"]) and ask["status"] in ("", e["status"]) and ask["case"] in ("", e["case"])]
    return render_template("evidence.html", items=shown, total=len(items), ask=ask, kinds_of=EVIDENCE_KINDS, checked=workflow.CHECKED, cases=[c["record_id"] for c in vault.load_cases()][::-1], today=date.today().isoformat())


@app.route("/evidence/add", methods=["POST"])
def add_evidence():
    form, file = request.form, request.files.get("file")
    case = saved(form.get("case_id", ""))
    name, source = (" ".join(form.get(f, "").split())[:200] for f in ("name", "source"))
    data, ending = file.read() if file and file.filename else b"", (file.filename.rsplit(".", 1)[-1].lower() if file and "." in (file.filename or "") else "")
    problem = "Write a name and where it came from." if not name or not source or form.get("kind") not in EVIDENCE_KINDS else ""
    if not problem and file and file.filename:
        if not data: problem = "The file is empty."
        elif len(data) > 10_000_000: problem = "The file is larger than 10 MB."
        elif ending not in FILES: problem = "This kind of file is not accepted. Use " + ", ".join(sorted(FILES)) + "."
        elif FILES[ending][1] not in data[:12]: problem = f"The file does not look like a real {ending} file."
    if problem: flash(problem, "problem")
    else:
        details = {"name": name, "kind": form["kind"], "source": source, "collected": messy.real_date(form.get("collected", "")), "note": " ".join(form.get("note", "").split())[:1000],
                   "filename": re.sub(r"[^\w .()-]", "_", os.path.basename(file.filename.replace("\\", "/")))[-100:] if data else "", "type": FILES[ending][0] if data else ""}
        number = vault.add_evidence(session["user"], case["record_id"], details, data, case["status"] == "closed")
        flash(f"{number} was added. Someone else should check it.")
    return go(case["record_id"], "evidence") if form.get("back") != "all" else redirect(url_for("evidence_page"))


def one_item(evidence_id):
    item = next((e for e in vault.evidence() if e["id"] == evidence_id), None)
    if not item: abort(404)
    return item


@app.route("/evidence/<evidence_id>", methods=["GET", "POST"])
def evidence_item(evidence_id):
    """One item with its file, its checks and its own history."""
    item = one_item(evidence_id)
    if request.method == "POST":
        state, text = request.form.get("state"), " ".join(request.form.get("text", "").split())[:500]
        if item["who"] == session["user"]: flash("Someone other than the person who added it must check it.", "problem")
        elif state not in workflow.CHECKED[1:] or not text: flash("Choose a result and write what you checked.", "problem")
        else:
            vault.add_event(session["user"], item["case"], "evidence_review", text, evidence=evidence_id, state=state, name=item["name"])
            flash(f"{evidence_id} is marked: {state}.")
        return redirect(url_for("evidence_item", evidence_id=evidence_id))
    same = vault.evidence_file(evidence_id)[1] if item["has_file"] else None
    copies = [e for e in vault.evidence() if item["sha256"] and e["sha256"] == item["sha256"] and e["id"] != evidence_id]
    vault.write_log(session["user"], "evidence opened", f"{item['case']} {evidence_id}")
    return render_template("evidence_item.html", e=item, same=same, copies=copies, checked=workflow.CHECKED, lines=[x for x in vault.events(item["case"]) if x.get("evidence") == evidence_id])


@app.route("/evidence/<evidence_id>/file")
def evidence_file(evidence_id):
    item, (data, same) = one_item(evidence_id), vault.evidence_file(evidence_id)
    if data is None: abort(404)
    view = "view" in request.args and item["type"].startswith("image/")
    if not view: vault.write_log(session["user"], "evidence downloaded", f"{item['case']} {evidence_id}")
    answer = send_file(io.BytesIO(data), mimetype=item["type"], as_attachment=not view, download_name=item["filename"])
    answer.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return answer


def whose(case):
    """Numbers written in the complaint that are not saved as the thief's yet. The officer must say whose they are."""
    known = [case.get(f) for f in (*NUMBERS, "partial_vehicle", "property_id_no")] + case.get("other_vehicles", []) + case.get("other_parts", [])
    known += case.get("own_numbers", [])
    typed = {re.sub(r"[^A-Z0-9]", "", str(n or "").upper()) for n in known}
    return [(f, n) for f, n in messy.find_numbers(case["fir_contents"]) if re.sub(r"[^A-Z0-9]", "", n.upper()) not in typed]


def search_again(answers, action, more=None):
    """Use the officer's answers, save them and find the matches again. The complaint text stays the same."""
    now = current()
    if is_closed(now["saved_as"]): return  # a closed case is not changed. It must be reopened first
    old = now["case"]
    mo = {**reader.correct({**{f: now["mo"][f] for f in ("doubt", "doubt_why") if now["mo"].get(f)}, **answers, "clock": now["mo"].get("clock", "")}), "asked": True}
    if action == "details added":  # after a correction the AI summary may be wrong, so it is dropped
        mo["story"] = now["mo"].get("story", "")
    before = {**old, "suspect_vehicle": old.get("suspect_vehicle") or old.get("partial_vehicle", "")}
    vehicle, phone, account = (" ".join(str(answers.get(f, before.get(f, ""))).split())[:40] for f in NUMBERS)
    more = {**{f: old[f] for f in (*MORE, *KEEP) if old.get(f)}, **(more or {})}
    result = study(old["fir_contents"], vehicle, mo, now["saved_as"], phone, account, more)
    if now["mo"].get("date") and not mo.get("date"): mo["date"] = now["mo"]["date"]
    result.update(saved_as=now["saved_as"], corrected=now.get("corrected") or action == "details corrected")
    vault.change_case(session["user"], now["saved_as"], result["case"], action)
    changes = what_changed(old, result["case"])
    if changes: vault.add_event(session["user"], now["saved_as"], "details", "; ".join(changes))
    use_watch_list(result, now.get("watched", False))
    ON_SCREEN[session["user"]] = result
    ids = lambda r: {j["case"] for j in connect.for_case(r, [c for c in all_cases() if c["record_id"] != now["saved_as"]])}
    if ids(result) != ids(now): tell_connections(result, "Compared again with the new details.")


def save_details(case_id):
    """Everything on the Questions tab: answers, missing main details and numbers. Returns how many were saved."""
    if is_closed(case_id): return 0
    count, now, more = save_answers(case_id), current(), {}
    blanks, found = messy.missing(now["mo"]), whose(now["case"])
    empty = [f for f in NUMBERS if not (now["case"].get(f) or f == "suspect_vehicle" and now["case"].get("partial_vehicle"))]
    given = {f: request.form[f] for f in blanks + empty if request.form.get(f, "").strip()}
    for i, (field, number) in enumerate(found):
        answer = request.form.get(f"whose_{i}")
        if answer == "thief" and field in empty and field not in given:
            given[field] = number
        elif answer == "thief" and field == "suspect_vehicle":
            full, part = messy.split_vehicle(number)
            kind = "other_vehicles" if full else "other_parts"
            more[kind] = more.get(kind, now["case"].get(kind, [])) + [full or part]
        elif answer == "own" and field == "suspect_vehicle" and "Two-wheeler theft" in (now["mo"]["theft_type"], given.get("theft_type")):
            more["property_id_no"] = number
        elif answer == "own": more["own_numbers"] = more.get("own_numbers", now["case"].get("own_numbers", [])) + [number]
    if given or more: search_again({**now["mo"], **given}, "details added", more)
    else: now["mo"]["asked"] = True
    return count + len(given) + sum(1 for i in range(len(found)) if request.form.get(f"whose_{i}"))


# The older addresses. They open the same information in its new place
@app.route("/ask", methods=["GET", "POST"])
def ask():
    if not current(): return redirect(url_for("workspace"))
    if request.method == "POST":
        if "skip" in request.form: current()["mo"]["asked"] = True
        else: save_details(current()["saved_as"])
        return go(current()["saved_as"], "similar")
    return go(current()["saved_as"], "questions")


@app.route("/correct", methods=["GET", "POST"])
def correct():
    if request.form.get("case_id"): show(saved(request.form["case_id"]))  # another case may be open in a second window
    if not current(): return redirect(url_for("workspace"))
    if request.method == "POST":
        if is_closed(current()["saved_as"]): flash("This case is closed. Reopen it first.", "problem")
        else:
            search_again({k: v for k, v in request.form.items() if k != "case_id"}, "details corrected")
            flash("Corrected by you. Similar cases were compared again.")
    return go(current()["saved_as"], "overview")


@app.route("/matches", endpoint="matches")
@app.route("/result", endpoint="result")
@app.route("/steps", endpoint="steps")
def old_page():
    if not current(): return redirect(url_for("workspace"))
    return go(current()["saved_as"], "similar" if request.endpoint == "matches" else "overview")


# Intelligence & Patterns
VIEWS = {"network": "Case network", "map": "Crime map", "patterns": "Patterns", "numbers": "Shared numbers", "method_map": "Method map"}


def network(cases, series):
    """Dots and lines for the case network: a number that is in two records, and cases that work in a similar way."""
    by_id, nodes, edges = {c["record_id"]: c for c in cases}, {}, []
    def add(i, group=0):
        c = by_id[i]
        if i not in nodes: nodes[i] = {"id": i, "label": i, "kind": "case", "group": group, "saved": "made_by" in c, "type": c["mo"].get("theft_type") or "Not clear yet", "area": c["mo"].get("area") or "Area not given", "how": rules.pretty(c["mo"]["method"]) if c["mo"].get("method") else "", "date": messy.nice_date(c.get("theft_date") or c.get("date_from")), "to": url_for("case_file", case_id=i)}
        nodes[i]["group"] = nodes[i]["group"] or group
    for s in series:
        for c in s["cases"]: add(c["record_id"], s["number"])
        edges += [{"from": a, "to": b, "kind": "similar", "label": "They work in a similar way"} for score, a, b in s["pairs"] if score >= matcher.STRONG]
    hubs = {}
    for a, b, field, value in linker.find_links(cases): hubs.setdefault((field, value), set()).update((a, b))
    for n, ((field, value), ids) in enumerate(sorted(hubs.items())):
        name = {"suspect_vehicle": "Vehicle", "suspect_phone": "Phone", "suspect_account": "Account"}[field]
        nodes[f"n{n}"] = {"id": f"n{n}", "label": f"{name} {linker.hide_number(value)[-6:]}", "kind": "number", "group": 0, "type": f"{name} number in {len(ids)} records", "area": "", "date": "", "to": ""}
        for i in sorted(ids): add(i); edges.append({"from": i, "to": f"n{n}", "kind": "exact", "label": f"This {name.lower()} number is in the record"})
    for case_id, lines in vault.all_events().items():
        for other, e in workflow.decisions(case_id, {case_id: lines}).items():
            if e["state"] == "confirmed" and other in by_id and case_id in by_id: add(case_id); add(other); edges.append({"from": case_id, "to": other, "kind": "confirmed", "label": f"Confirmed by {e['who']}"})
    return {"nodes": list(nodes.values()), "edges": edges}


def intelligence_view(view):
    cases, more = all_cases(), {}
    kind = request.args.get("type", "")
    if view in ("network", "patterns"):
        found = connect.series(cases)
        more = {"net": network(cases, found)} if view == "network" else {"series": found, "graphs": {s["number"]: connect.graph(s) for s in found}}
    elif view == "map":
        chosen = [c for c in cases if kind in ("", c["mo"].get("theft_type"))]
        places = [{"name": a, "lat": p[0], "lon": p[1], "n": len(here), "top": overview.top(here, "theft_type", 3), "to": url_for("cases", area=a, type=kind)} for a, p in rules.AREAS.items() for here in [[c for c in chosen if c["mo"].get("area") == a]]]
        more = {"places": sorted(places, key=lambda p: -p["n"]), "unplaced": sum(not c["mo"].get("area") for c in chosen)}
    elif view == "numbers": more = {"numbers": connect.shared_numbers(cases)}
    elif view == "method_map":
        groups = {}
        for c, n in zip(cases, grouper.find_groups(cases)): groups.setdefault(int(n), []).append(c["record_id"])
        more = {"places": grouper.map_positions(cases), "groups": groups}
    return render_template("intelligence.html", view=view, views=VIEWS, total=len(cases), kind=kind, types=sorted(rules.BY_TYPE), **more)


@app.route("/intelligence")
def intelligence():
    view = request.args.get("view", "network")
    return intelligence_view(view if view in VIEWS else "network")


@app.route("/groups")
def groups():
    return intelligence_view("patterns")


@app.route("/connections")
def connections():
    return intelligence_view("patterns")


@app.route("/links")
def links():
    return intelligence_view("numbers")


# Reports & Analytics
@app.route("/reports")
@app.route("/overview", endpoint="overview_page")
def reports():
    return render_template("reports.html", o=overview.summary(all_cases(), request.args.get("type", "")), rows=briefs())


@app.route("/reports/cases.csv")
def cases_csv():
    """The case register without complaint text, names or numbers."""
    out = io.StringIO()
    write = csv.writer(out)
    write.writerow(["Case", "Status", "Stage", "Registered", "Officer", "Kind of theft", "Method", "Area", "Date of theft", "Pending work"])
    safe = lambda v: "'" + v if str(v)[:1] in "=+-@" and v else v  # a spreadsheet must not run it
    for c, _, b in briefs(): write.writerow([safe(v) for v in (c["record_id"], c["status"], b["stage"]["name"], c["made_at"][:10], b["officer"], c["mo"].get("theft_type", ""), rules.pretty(c["mo"]["method"]) if c["mo"].get("method") else "", c["mo"].get("area", ""), c["mo"].get("date", ""), b["pending"])])
    vault.write_log(session["user"], "case register downloaded", "")
    return send_file(io.BytesIO(out.getvalue().encode("utf-8-sig")), mimetype="text/csv", as_attachment=True, download_name="case_register.csv")


@app.route("/report.pdf")
@app.route("/case/<case_id>/report.pdf")
def report(case_id=""):
    now = look(saved(case_id)) if case_id else current()
    if not now: return redirect(url_for("reports"))
    pdf = guide.make_report({**now["case"], "record_id": now["saved_as"], "officer": session["user"]}, now["level"], now["matches"], now["links"], now["steps"])
    vault.write_log(session["user"], "report downloaded", now["saved_as"])
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name=f"{now['saved_as']}_report.pdf" if case_id else "case_report.pdf")


# Administration, for supervisors only
ADMIN = {"users": "Users", "log": "Activity log", "ai": "AI status", "system": "Records check", "technical": "Technical details"}


@app.route("/admin", methods=["GET", "POST"])
def admin(view=""):
    if session["role"] != "supervisor": abort(403)
    view = view or request.args.get("view", "users")
    if request.method == "POST":
        do, name = request.form.get("do"), " ".join(request.form.get("name", "").split())[:40]
        if do == "adduser":
            try: vault.add_user(name, request.form.get("password", ""), request.form.get("role", "")) if name else flash("Write a name.", "problem")
            except ValueError as e: flash(str(e), "problem")
            except Exception: flash("That name is already used.", "problem")
            else:
                if name: vault.write_log(session["user"], "user added by supervisor", name); flash(f"{name} can log in now.")
        elif do == "unlock": vault.unlock(session["user"], name); flash(f"{name} is unlocked.")
        elif do == "backup": flash("Backup saved: " + os.path.basename(vault.backup(os.getenv("BACKUP_FOLDER", os.path.join(HERE, "backups")))))
        return redirect(url_for("admin", view=view))
    more = {}
    if view == "users": more = {"users": vault.users()}
    elif view == "log": more = {"lines": vault.read_log(), "broken": vault.broken_log_line()}
    elif view == "ai": more = {"s": ai.status(), "log": list(ai.LOG)}
    elif view == "system": more = {"broken": vault.broken_log_line(), "events": vault.changed_events(), "files": vault.changed_evidence(), "size": os.path.getsize(DB) if os.path.exists(DB) else 0, "count": len(vault.load_cases())}
    elif view == "technical":
        cases, pick = vault.load_cases(), request.args.get("case", "")
        case = next((c for c in cases if c["record_id"] == pick), cases[-1] if cases else None)
        more = {"cases": [c["record_id"] for c in cases][::-1], "now": None, "weights": [(rules.FIELDS[f], w) for f, w in rules.WEIGHTS.items()] + [("Within 5 km", rules.NEAR)]}
        if case:
            now = look(case)
            joined = connect.for_case(now, [c for c in all_cases() if c["record_id"] != case["record_id"]])
            more.update(now=now, joined=joined, e=explain.explain(now, joined))
    else: abort(404)
    return render_template("admin.html", view=view, views=ADMIN, **more)


@app.route("/activity")
def activity(): return admin("log")


@app.route("/ai")
def ai_page(): return admin("ai")


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
def problem(error):
    title, text = {400: ("This form is too old", "Open the page again, then send the form."),
                   403: ("Only a supervisor can do this", "Your login is an officer login."),
                   413: ("This is too large", "An evidence file can be up to 10 MB. Other forms are much smaller."),
                   404: ("This page does not exist", "Check the address, or start from the Command Centre.")}[error.code]
    return render_template("error.html", title=title, text=text), error.code


@app.route("/open/<case_id>")
def open_case(case_id):
    """Put a saved case on the screen, for the Matches page."""
    show(saved(case_id))
    return go(case_id)


if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False)  # only this computer can open it
