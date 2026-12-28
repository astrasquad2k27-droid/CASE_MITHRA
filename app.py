"""MEMBER 2 owns this file. It joins the five parts and the five screens."""
import csv
import io
import os
import re
import secrets
from datetime import date, timedelta

from flask import Flask, abort, redirect, render_template, request, send_file, session, url_for

from parts import clues, grouper, guide, linker, matcher, messy, overview, reader, rules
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
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=100_000)
vault = Vault(DB, os.environ["DATA_KEY"], os.environ["SECRET_KEY"])


def load_cases():
    with open(os.path.join(HERE, "data", "theft_firs.csv"), newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    for c in cases:
        c["latitude"], c["longitude"] = float(c["latitude"]), float(c["longitude"])
        c["mo"] = rules.extract(c["fir_contents"])  # rules only, so the free AI limit is not used up
    return cases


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
    if request.method == "POST" and not secrets.compare_digest(request.form.get("token", ""), session.get("token", "none")):
        abort(400, "The form is too old. Open the page again.")


@app.after_request
def protect(answer):
    answer.headers.update({"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})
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
            return redirect(url_for("complaint"))
        return render_template("login.html", wrong=True), 401
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    vault.write_log(session["user"], "logout", "")
    ON_SCREEN.pop(session["user"], None)
    session.clear()
    return redirect(url_for("login"))


NUMBERS = ("suspect_vehicle", "suspect_phone", "suspect_account")
MORE = ("other_vehicles", "other_parts", "property_id_no")  # more numbers of the thief, and the number of a stolen vehicle


def study(text, vehicle="", mo=None, skip="", phone="", account="", more=None):
    """mo is given when an officer corrected the details. skip is the case itself, so it is not its own match."""
    mo = mo or reader.extract(text)
    vehicle, part = messy.split_vehicle(vehicle)
    place = rules.AREAS.get(mo.get("area"), (0.0, 0.0))
    case = {"record_id": "NEW", "fir_contents": text, "suspect_vehicle": vehicle, "suspect_phone": phone, "suspect_account": account, "partial_vehicle": part, **(more or {}), "mo": mo, "theft_date": mo.get("date", ""), "latitude": place[0], "longitude": place[1]}
    old = [c for c in all_cases() if c["record_id"] != skip]
    matches = matcher.find_matches(mo, old)
    links = [l for l in linker.find_links(old + [case]) if "NEW" in l[:2]]
    # Strong lead needs both in the same old case: a high score and a shared detail
    linked = {i for l in links for i in l[:2] if i != "NEW"}
    linked_best = max((m["score"] for m in matcher.find_matches(mo, [c for c in old if c["record_id"] in linked])), default=0)
    best = matches[0]["score"]
    level = matcher.lead_level(best, bool(links) and (best < matcher.STRONG or linked_best >= matcher.STRONG))
    return {"case": case, "mo": mo, "matches": matches, "links": links, "linked": sorted(linked), "level": level,
            "clues": clues.find_clues(text), "pattern": clues.pattern(mo, old), "possible": clues.possible_numbers(case, old),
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
    return {"pretty": rules.pretty, "hide_number": linker.hide_number, "names": rules.FIELDS, "token": session.get("token", ""), "user": session.get("user"), "role": session.get("role")}


@app.route("/", methods=["GET", "POST"])
def complaint():
    if request.method == "POST" and request.form["complaint"].strip():
        text = request.form["complaint"]
        mo = reader.finish({**reader.extract(text, story=True), "date": messy.real_date(request.form.get("date", ""))})
        result = study(text, request.form.get("vehicle", ""), mo)
        result["saved_as"] = vault.save_case(session["user"], result["case"])
        use_watch_list(result)
        ON_SCREEN[session["user"]] = result
        return redirect(url_for("ask" if messy.missing(mo) or whose(result["case"]) else "matches"))
    return render_template("complaint.html", ai=os.getenv("AI_MODE", "off").strip().lower(), today=date.today().isoformat())


@app.route("/overview")
def overview_page():
    return render_template("overview.html", o=overview.summary(all_cases(), request.args.get("type", "")))


@app.route("/matches")
def matches():
    return render_template("matches.html", now=current(), blanks=messy.missing(current()["mo"]) if current() else [], allowed=reader.ALLOWED, kinds=rules.BY_TYPE, today=date.today().isoformat())


def whose(case):
    """Numbers written in the complaint that are not saved as the thief's yet. The officer must say whose they are."""
    known = [case.get(f) for f in (*NUMBERS, "partial_vehicle", "property_id_no")] + case.get("other_vehicles", []) + case.get("other_parts", [])
    typed = {re.sub(r"[^A-Z0-9]", "", str(n or "").upper()) for n in known}
    return [(f, n) for f, n in messy.find_numbers(case["fir_contents"]) if re.sub(r"[^A-Z0-9]", "", n.upper()) not in typed]


def search_again(answers, action, more=None):
    """Use the officer's answers, save them and find the matches again. The complaint text stays the same."""
    now = current()
    old = now["case"]
    mo = {**reader.correct({**answers, "clock": now["mo"].get("clock", "")}), "asked": True}
    if action == "details added":  # after a correction the AI summary may be wrong, so it is dropped
        mo["story"] = now["mo"].get("story", "")
    before = {**old, "suspect_vehicle": old.get("suspect_vehicle") or old.get("partial_vehicle", "")}
    vehicle, phone, account = (" ".join(str(answers.get(f, before.get(f, ""))).split())[:40] for f in NUMBERS)
    more = {**{f: old[f] for f in MORE if old.get(f)}, **(more or {})}
    result = study(old["fir_contents"], vehicle, mo, now["saved_as"], phone, account, more)
    result.update(saved_as=now["saved_as"], corrected=now.get("corrected") or action == "details corrected")
    vault.change_case(session["user"], now["saved_as"], result["case"], action)
    use_watch_list(result, now.get("watched", False))
    ON_SCREEN[session["user"]] = result


@app.route("/ask", methods=["GET", "POST"])
def ask():
    """Ask only for the details that the complaint did not mention. Everything can be skipped."""
    now = current()
    blanks = messy.missing(now["mo"]) if now else []
    found = whose(now["case"]) if now else []
    empty = [f for f in NUMBERS if now and not (now["case"].get(f) or f == "suspect_vehicle" and now["case"].get("partial_vehicle"))]
    more = {}
    if request.method == "POST" and now:
        given = {f: request.form[f] for f in blanks + empty if request.form.get(f, "").strip() and "skip" not in request.form}
        for i, (field, number) in enumerate(found):
            answer = "" if "skip" in request.form else request.form.get(f"whose_{i}")
            if answer == "thief" and field in empty and field not in given:
                given[field] = number
            elif answer == "thief" and field == "suspect_vehicle":
                full, part = messy.split_vehicle(number)
                kind = "other_vehicles" if full else "other_parts"
                more[kind] = more.get(kind, now["case"].get(kind, [])) + [full or part]
            elif answer == "own" and field == "suspect_vehicle" and "Two-wheeler theft" in (now["mo"]["theft_type"], given.get("theft_type")):
                more["property_id_no"] = number
        if given or more:
            search_again({**now["mo"], **given}, "details added", more)
        else:
            now["mo"]["asked"] = True
    if request.method == "POST" or not (blanks or found):
        return redirect(url_for("matches"))
    return render_template("ask.html", now=now, blanks=blanks, found=found, empty=empty, allowed=reader.ALLOWED, kinds=rules.BY_TYPE, today=date.today().isoformat())


@app.route("/correct", methods=["GET", "POST"])
def correct():
    if request.method == "POST" and current():
        search_again(request.form.to_dict(), "details corrected")
    return redirect(url_for("matches"))


@app.route("/groups")
def groups():
    cases, found = all_cases(), {}
    for case, number in zip(cases, grouper.find_groups(cases)):
        if number != -1:
            found.setdefault(int(number), []).append(case)
    shared = {n: grouper.group_reasons(g) for n, g in found.items()}
    return render_template("groups.html", groups=found, shared=shared, total=len(cases))


@app.route("/links")
def links():
    found = linker.find_links(all_cases())
    return render_template("links.html", links=found, graph=linker.graph_data(found))


@app.route("/steps")
def steps():
    return render_template("steps.html", now=current())


@app.route("/report.pdf")
def report():
    now = current()
    pdf = now and guide.make_report({**now["case"], "record_id": now["saved_as"], "officer": session["user"]},
                                    now["level"], now["matches"], now["links"], now["steps"])
    if not pdf:
        return redirect(url_for("steps"))
    vault.write_log(session["user"], "report downloaded", now["saved_as"])
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name="case_report.pdf")


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
def problem(error):
    title, text = {400: ("This form is too old", "Open the page again, then send the form."),
                   403: ("Only a supervisor can open this", "Your login is an officer login."),
                   404: ("This page does not exist", "Check the address, or start from New complaint.")}[error.code]
    return render_template("error.html", title=title, text=text), error.code


@app.route("/records", methods=["GET", "POST"])
def records():
    if request.method == "POST":
        if session["role"] != "supervisor": abort(403)
        vault.close_case(session["user"], request.form["case"])
        return redirect(url_for("records"))
    vault.write_log(session["user"], "records opened", "")
    return render_template("records.html", cases=vault.load_cases())


@app.route("/open/<case_id>")
def open_case(case_id):
    """Show a saved case again, with matches found from today's cases."""
    case = next((c for c in vault.load_cases() if c["record_id"] == case_id), None)
    if not case: abort(404)
    result = study(case["fir_contents"], case.get("suspect_vehicle") or case.get("partial_vehicle", ""), case["mo"], case_id,
                   case.get("suspect_phone", ""), case.get("suspect_account", ""), {f: case[f] for f in MORE if case.get(f)})
    result["saved_as"] = case_id
    use_watch_list(result)
    ON_SCREEN[session["user"]] = result
    vault.write_log(session["user"], "case opened", case_id)
    return redirect(url_for("matches"))


@app.route("/activity")
def activity():
    if session["role"] != "supervisor": abort(403)
    return render_template("activity.html", lines=vault.read_log(), broken=vault.broken_log_line())


if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False)  # only this computer can open it
