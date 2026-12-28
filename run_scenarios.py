"""Run realistic complaints through the whole app and write a report. Run: python run_scenarios.py
Every complaint is registered, questioned and compared on the real pages, in a new empty database that is deleted afterwards.
The expected answers are in tests/scenarios.json. TS-01 is the reference complaint. All the others are invented for testing."""
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def start():
    """The app with its own test database. It must be imported only after the settings are changed."""
    from cryptography.fernet import Fernet
    os.environ.update(SECRET_KEY="scenario-key", DATA_KEY=Fernet.generate_key().decode(), AI_MODE=os.getenv("SCENARIO_AI", "off"), MO_DB=os.path.join(tempfile.mkdtemp(), "scenario.db"))
    import app as site
    return site


def run(site):
    from parts import connect, explain, fir, intake, questions
    with open(os.path.join(HERE, "tests", "scenarios.json"), encoding="utf-8") as f: scenarios = json.load(f)
    tag = os.urandom(3).hex()
    pages = {}
    for role in ("officer", "supervisor"):
        site.vault.add_user(role + tag, "scenario-password", role)
        page = pages[role] = site.app.test_client()
        page.post("/login", data={"name": role + tag, "password": "scenario-password", "token": token(page, "/login")})
    officer, boss, name, numbers, results = pages["officer"], pages["supervisor"], "officer" + tag, {}, []
    for s in scenarios:
        checks = []
        def check(what, ok, got=""): checks.append({"what": what, "ok": bool(ok), "got": str(got)})
        officer.post("/", data={"complaint": s["complaint"], "token": token(officer, "/")})
        now = site.ON_SCREEN[name]
        case_id = numbers[s["id"]] = now["saved_as"]
        check("It gets its own case number", re.fullmatch(r"CASE-\d{4,}", case_id) and list(numbers.values()).count(case_id) == 1, case_id)
        if s.get("whose"):
            form = {"token": token(officer, "/"), **{f"whose_{i}": s["whose"] for i in range(len(site.whose(now["case"])))}}
            officer.post("/ask", data=form)
            now = site.ON_SCREEN[name]
        page = officer.get(f"/case/{case_id}").text + officer.get(f"/case/{case_id}?tab=questions").text + officer.get(f"/case/{case_id}?tab=similar").text
        now = site.ON_SCREEN[name]
        case, who = now["case"], fir.profile(now["case"])
        for field, want in s["expect"].items():
            got = who.get(field, {}).get("value", "") if field in ("count", "face", "clothes", "vehicle", "direction", "approach") else now["mo"].get(field, "")
            check(f"{field.replace('_', ' ').capitalize()} is {want or 'left blank'}", got == want, got or "blank")
        asked, left_out = questions.build(case)
        ids = [q["id"] for q in asked]
        for q in s["ask"]: check(f"Asks about: {q}", q in ids, "asked" if q in ids else "not asked")
        for q in s["never"]: check(f"Does not ask about: {q}", q not in ids, "asked" if q in ids else "not asked")
        for q in ("cctv", "witness"):
            if s.get(q): check(f"The {q} question fits the complaint", any(a["id"] == q and a["ask"].startswith(s[q]) for a in asked), next((a["ask"] for a in asked if a["id"] == q), ""))
        check("Every question gives its reason", all(q["because"] for q in asked))
        others = [c for c in site.all_cases() if c["record_id"] != case_id]
        joined = connect.for_case(now, others)
        mine = {v: k for k, v in numbers.items()}
        for other, kind in s["similar"]:
            hit = next((j for j in joined if j["case"] == numbers[other]), None)
            check(f"Shows a possible connection to {other}", hit and (kind == "any" or hit["kind"] == kind), hit["kind"] if hit else "none")
        for other in s["apart"]: check(f"Shows no connection to {other}", all(j["case"] != numbers[other] for j in joined))
        check("Each connection shows its proof, points and differences", all(j["proof"] and "points" in j and j["details"] for j in joined))
        clashes = intake.clashes(case)
        if s.get("clash"): check(f"Shows {s['clash']} or more statements that do not fit", len(clashes) >= s["clash"], len(clashes))
        if s.get("expect_number"): check("The confirmed number is saved", case["suspect_vehicle"] == s["expect_number"], "saved" if case["suspect_vehicle"] else "blank")
        told = explain.explain(now, joined)
        shown = json.dumps([now["mo"]["summary"], told["rows"], told["actions"], told["trace"], [q["ask"] for q in asked]])
        for word in s.get("quiet", []): check(f"\"{word}\" is not repeated by the app", word not in shown)
        for word in s.get("private", []): check("Caste is not shown outside the original text", word not in page.replace(re.search(r'<p class="original">.*?</p>', page, re.S)[0], ""))
        check("The original complaint is unchanged", site.saved(case_id)["fir_contents"] == s["complaint"])
        if s.get("flow"): flow(site, officer, boss, name, case_id, check)
        results.append({**s, "case": case_id, "summary": now["mo"]["summary"], "sheet": fir.sheet(case), "asked": asked, "left_out": left_out, "clashes": clashes, "checks": checks, "passed": all(c["ok"] for c in checks),
                        "joined": [{**j, "name": mine.get(j["case"], j["case"])} for j in joined]})
    return results


def flow(site, officer, boss, name, case_id, check):
    """Update, answer, close, add evidence, reopen. The history must keep every step."""
    at = f"/case/{case_id}"
    def send(page, **data): return page.post(at, data={"token": token(page, at), **data})  # the same buttons as in the case workspace
    status = lambda: site.saved(case_id)["status"]
    before = site.saved(case_id)["fir_contents"]
    send(officer, do="answers", q_who_knew="Two old workers", s_who_knew="Known", q_value="", s_value="Unknown")
    answers = site.saved(case_id).get("answers", {})
    check("Known and Unknown answers are saved", answers.get("who_knew", {}).get("state") == "Known" and answers.get("value", {}).get("state") == "Unknown")
    send(officer, do="update", kind="Statement", text="Night watchman was questioned.")
    check("An officer cannot close a case", send(officer, do="close", text="Done").status_code == 403 and status() == "open")
    check("Closing needs a reason", send(boss, do="close", text=" ").status_code == 400 and status() == "open")
    send(boss, do="close", text="No further leads for now.")
    check("A supervisor closes it with a reason", status() == "closed", status())
    officer.get(f"/open/{case_id}")
    place = site.saved(case_id)["mo"]["area"]
    officer.post("/correct", data={"area": "Pendurthi", "token": token(officer, "/")})
    send(officer, do="answers", q_value="50000", s_value="Known")
    check("A closed case is locked", site.saved(case_id)["mo"]["area"] == place and site.saved(case_id)["answers"]["value"]["state"] == "Unknown")
    send(officer, do="update", kind="Camera video", text="A shop across the road found a video from that night.")
    check("New evidence can be added and is pointed out", "1 new update was added after it was closed" in boss.get(at).text and status() == "closed")
    check("An officer cannot reopen a case", send(officer, do="reopen", text="Video").status_code == 403)
    send(boss, do="reopen", text="New camera video was found.")
    check("It is reopened with the same number", status() == "reopened", status())
    kinds = [e["kind"] for e in site.vault.events(case_id) if not e.get("auto")]
    check("The history keeps every step in order", [k for k in kinds if k != "answer"] == ["registered", "update", "closed", "update", "reopened"] and kinds.count("answer") == 2, ", ".join(kinds))
    check("Answers and complaint from before are kept", site.saved(case_id)["answers"]["who_knew"]["text"] == "Two old workers" and site.saved(case_id)["fir_contents"] == before)
    send(officer, do="answers", q_value="About 50000", s_value="Known")
    check("Work continues after reopening", site.saved(case_id)["answers"]["value"]["state"] == "Known")
    check("Nobody changed the history", site.vault.changed_events() == [] and site.vault.broken_log_line() is None)


def token(page, address):
    return re.search(r'name="token" value="(\w+)"', page.get(address).text)[1]


def write(results, path):
    good, checks = sum(r["passed"] for r in results), [c for r in results for c in r["checks"]]
    lines = ["# Scenario test report", "", f"**{good} of {len(results)} scenarios passed, {sum(c['ok'] for c in checks)} of {len(checks)} checks.** AI: {os.environ['AI_MODE']}.", "",
             "TS-01 is the reference complaint. Every other complaint is invented for testing. Expected answers were written before the first run.", "", "| Test | Title | Result |", "|---|---|---|"]
    lines += [f"| {r['id']} | {r['title']} | {'Pass' if r['passed'] else 'FAIL'} |" for r in results]
    for r in results:
        lines += ["", f"## {r['id']}: {r['title']}", "", f"**{'Pass' if r['passed'] else 'FAIL'}** · registered as {r['case']}", "", "**Complaint**", "", *("> " + (line or "") for line in r["complaint"].split("\n")), "",
                  "**Invented for this test:** " + ("nothing, this is the reference complaint" if not r["invented"] else "; ".join(r["invented"])), "", "**What the app understood**", "", r["summary"], "", "| Fact | Value |", "|---|---|"]
        lines += [f"| {x['label']} | {x['value'] or 'Not stated'} |" for x in r["sheet"]]
        lines += ["", "**Questions asked** (each answer starts as \"Not mentioned\")", ""] + [f"- {q['ask']}  \n  *{q['because']}*" for q in r["asked"]]
        if r["left_out"]: lines += ["", "**Not asked**", ""] + [f"- {t}: {why}" for t, why in r["left_out"]]
        if r["clashes"]: lines += ["", "**Does not fit together**", ""] + [f"- {c['text']} {c['question']}" for c in r["clashes"]]
        lines += ["", "**Possible connections**", ""] + ([f"- {j['name']} ({j['kind']}, score {j['score']}): {j['proof']}. Different: {', '.join(j['different']).lower() or 'nothing'}." for j in r["joined"][:6]] or ["- None"])
        lines += ["", f"**Expected behaviour:** {r['behaviour'] or 'Reads the facts and registers the case.'}", "", "| Check | Found | Result |", "|---|---|---|"] + [f"| {c['what']} | {c['got'] or 'as expected' if c['ok'] else c['got'] or 'not as expected'} | {'Pass' if c['ok'] else 'FAIL'} |" for c in r["checks"]]
    with open(path, "w", encoding="utf-8") as f: f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    found = run(start())
    for r in found:
        print("PASS" if r["passed"] else "FAIL", r["id"], r["title"])
        for c in r["checks"]:
            if not c["ok"]: print("     ", c["what"], "| found:", c["got"])
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    write(found, os.path.join(HERE, "docs", "scenario_report.md"))
    print("Report: docs/scenario_report.md")
    sys.exit(not all(r["passed"] for r in found))
