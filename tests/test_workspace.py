"""Checks for the case workspace, evidence, reviews, administration and the plain words on every page."""
import io
import re
import sqlite3

import pytest

import app as site
from parts import questions, workflow

METER = "Two men came to our house in Seethammadhara at 2 PM to check the meter. After they left, my gold bangles were missing. Both wore helmets."
PNG = b"\x89PNG\r\n\x1a\n" + b"picture of a shop camera" * 20


@pytest.fixture
def case(officer):
    officer.post("/", data={"complaint": METER, "token": officer.token()})
    return site.ON_SCREEN["asha"]["saved_as"]


def press(page, case, do, **more): return page.post(f"/case/{case}", data={"token": page.token(), "do": do, **more}, follow_redirects=True)


def upload(page, case, data=PNG, name="still.png", **more):
    form = {"token": page.token(), "case_id": case, "name": "Shop camera still", "kind": "Photo", "source": "Shop owner", **more}
    if data is not None: form["file"] = (io.BytesIO(data), name)
    return page.post("/evidence/add", data=form, content_type="multipart/form-data", follow_redirects=True)


def test_each_tab_shows_only_its_own_part(officer, case):
    heads = {"overview": "What is known", "questions": "Questions about this complaint", "evidence": "Evidence in this case", "similar": "alone never counts", "timeline": "Newest first"}
    for tab in heads:
        page = officer.get(f"/case/{case}?tab={tab}").text
        assert heads[tab] in page and not any(h in page for t, h in heads.items() if t != tab), tab
        assert page.count('aria-current="page"') == 2  # one in the menu and one in the tabs


def test_officers_never_see_technical_words(officer, case):
    pages = ["/", "/cases", "/workspace", "/intelligence", "/intelligence?view=patterns", "/intelligence?view=numbers", "/evidence", "/reports"] + [f"/case/{case}?tab={t}" for t in site.TABS]
    for address in pages:
        page = re.sub(r"<[^>]+>", " ", officer.get(address).text)
        for word in ("Matcher", "Linker", "F1", "DBSCAN", "Lead level", "Reader"): assert not re.search(rf"\b{word}\b", page), (address, word)


def test_administration_is_for_supervisors(officer, supervisor, case):
    for view in ("", "?view=log", "?view=ai", "?view=system", "?view=technical"): assert officer.get("/admin" + view).status_code == 403 and supervisor.get("/admin" + view).status_code == 200
    assert "Matcher" in supervisor.get(f"/admin?view=technical&case={case}").text and "Administration" not in officer.get("/").text
    send = lambda who, **d: who.post("/admin?view=users", data={"token": who.token(), **d}, follow_redirects=True)
    assert send(officer, do="adduser", name="x", password="long-enough-1", role="supervisor").status_code == 403
    assert "10 characters" in send(supervisor, do="adduser", name="meena", password="short", role="officer").text
    assert "can log in now" in send(supervisor, do="adduser", name="meena", password="long-enough-1", role="officer").text
    assert "already used" in send(supervisor, do="adduser", name="meena", password="long-enough-1", role="officer").text
    assert site.vault.login("meena", "long-enough-1") == "officer"
    for _ in range(5): site.vault.login("meena", "wrong")
    assert site.vault.login("meena", "long-enough-1") is None
    send(supervisor, do="unlock", name="meena")
    assert site.vault.login("meena", "long-enough-1") == "officer"


def test_evidence_is_encrypted_checked_by_someone_else_and_tracked(officer, supervisor, case):
    assert "was added" in upload(officer, case).text
    item = site.vault.evidence(case)[0]
    assert b"picture of a shop camera" not in open(site.DB, "rb").read()
    assert officer.get(f"/evidence/{item['id']}/file").data == PNG
    mark = lambda who, **d: who.post(f"/evidence/{item['id']}", data={"token": who.token(), **d}, follow_redirects=True).text
    assert "Someone other" in mark(officer, state="Verified", text="ok") and site.vault.evidence(case)[0]["status"] == "Not reviewed"
    assert "write what you checked" in mark(supervisor, state="Verified", text="")
    mark(supervisor, state="Verified", text="The time fits")
    assert site.vault.evidence(case)[0]["status"] == "Verified"
    assert [e["kind"] for e in site.vault.events(case) if e.get("evidence")] == ["evidence", "evidence_review"]


def test_a_changed_evidence_file_is_noticed(officer, case):
    upload(officer, case)
    number = site.vault.evidence(case)[0]["id"]
    assert number not in site.vault.changed_evidence()
    with sqlite3.connect(site.DB) as db:
        old = db.execute("select data from evidence where id=?", (int(number[3:]),)).fetchone()[0]
        db.execute("update evidence set data=? where id=?", (site.vault.box.encrypt(b"\x89PNG another picture"), int(number[3:])))
    assert number in site.vault.changed_evidence() and "was changed after it was added" in officer.get(f"/evidence/{number}").text
    with sqlite3.connect(site.DB) as db: db.execute("update evidence set data=? where id=?", (old, int(number[3:])))
    assert number not in site.vault.changed_evidence()


@pytest.mark.parametrize("data, name, words", [(b"MZ program", "run.exe", "not accepted"), (b"<script>alert(1)</script>", "photo.png", "does not look like"), (b"", "empty.png", "empty"), (b"\x89PNG" + b"0" * 10_000_001, "big.png", "larger than 10 MB")])
def test_bad_files_are_refused(officer, case, data, name, words):
    assert words in upload(officer, case, data, name).text and site.vault.evidence(case) == []


def test_a_physical_item_needs_no_file_and_names_are_safe(officer, case):
    page = officer.post("/evidence/add", data={"token": officer.token(), "case_id": case, "name": "<b>hook</b>", "kind": "Physical item", "source": "Owner"}, follow_redirects=True).text
    assert "&lt;b&gt;hook" in page and "<b>hook</b>" not in page
    upload(officer, case, name="../../etc/<b>x</b>.png")
    assert not set("/<>") & set(site.vault.evidence(case)[0]["filename"])


def test_only_evidence_may_be_large(officer): assert officer.post("/", data={"complaint": "x" * 200_000, "token": officer.token()}).status_code == 413


def test_a_connection_is_reviewed_and_counts_for_both_cases(officer, case):
    officer.post("/", data={"complaint": METER, "token": officer.token()})
    second = site.ON_SCREEN["asha"]["saved_as"]
    assert press(officer, second, "link", tab="similar", other=case, state="confirmed", text="").status_code == 400
    press(officer, second, "link", tab="similar", other=case, state="confirmed", text="The same words were used")
    both = site.vault.all_events()
    assert workflow.decisions(case, both)[second]["state"] == workflow.decisions(second, both)[case]["state"] == "confirmed"
    assert "Confirmed by an officer" in officer.get(f"/case/{case}?tab=similar").text and '"confirmed"' in officer.get("/intelligence").text.replace("&#34;", '"')
    press(officer, case, "link", tab="similar", other=second, state="rejected", text="Different height")
    assert workflow.decisions(second, site.vault.all_events())[case]["state"] == "rejected"  # the newest decision counts
    assert press(officer, case, "link", other="CASE-9999", state="confirmed", text="x").status_code == 200 and "CASE-9999" not in workflow.decisions(case, site.vault.all_events())


def test_review_assigning_and_closing(officer, supervisor, case):
    for do, more in (("assign", {"to": "asha"}), ("reviewed", {"text": "good"}), ("close", {"text": "done"}), ("reopen", {"text": "new"})): assert press(officer, case, do, **more).status_code == 403
    press(officer, case, "review_request", text="Please check")
    stage = lambda: next(b for c, _, b in site.briefs() if c["record_id"] == case)
    assert stage()["waiting_review"] and stage()["stage"]["key"] == "review" and "A supervisor should review" in supervisor.get(f"/case/{case}").text
    press(supervisor, case, "reviewed", text="Ask about the vehicle")
    press(supervisor, case, "assign", to="ravi")
    assert not stage()["waiting_review"] and stage()["officer"] == "ravi"
    press(supervisor, case, "assign", to="nobody")
    assert stage()["officer"] == "ravi"
    press(supervisor, case, "close", text="No leads")
    before = len(site.vault.events(case))
    for do, more in (("action", {"key": "cctv", "about": "x", "state": "Done"}), ("link", {"other": "DEMO-125", "state": "review"}), ("answers", {"q_value": "5"}), ("review_request", {})): assert "This case is closed" in press(officer, case, do, **more).text
    assert len(site.vault.events(case)) == before
    upload(officer, case)
    assert stage()["new_info"] and any(r[0] == "New information after closing" for r in stage()["attention"])


def test_actions_move_the_work_forward_and_can_be_undone(officer, case):
    found = lambda: next(b for c, _, b in site.briefs() if c["record_id"] == case)
    first = found()["todo"][0]
    press(officer, case, "action", key=first["key"], about=first["text"], state="Done")
    assert first["key"] not in [a["key"] for a in found()["todo"]] and found()["finished"][0]["who"] == "asha"
    press(officer, case, "action", key=first["key"], about=first["text"], state="Open again")
    assert first["key"] in [a["key"] for a in found()["todo"]]


def test_the_timeline_separates_the_app_from_people(officer, case):
    events = site.vault.events(case)
    assert [bool(e.get("auto")) for e in events][:2] == [False, True] and all(e["who"] == "Case Mithra" for e in events if e.get("auto"))
    page = officer.get(f"/case/{case}?tab=timeline").text
    assert "done by the app" in page and 'data-state="person"' in page


def test_a_second_window_cannot_change_the_wrong_case(officer, case):
    officer.post("/", data={"complaint": "My bike was stolen in Gajuwaka.", "token": officer.token()})
    other = site.ON_SCREEN["asha"]["saved_as"]
    officer.post("/correct", data={"token": officer.token(), "case_id": case, "theft_type": "House theft", "area": "Pendurthi"})
    assert site.saved(case)["mo"]["area"] == "Pendurthi" and site.saved(other)["mo"]["area"] == "Gajuwaka"


def test_every_question_has_a_group_a_reason_and_a_need():
    assert set(g for g, _, _ in questions.INFO.values()) <= set(questions.GROUPS) and all(why and need for _, why, need in questions.INFO.values())
    ids = set(re.findall(r'\bask\("(\w+)"', open(questions.__file__, encoding="utf-8").read()))
    assert ids <= set(questions.INFO), ids - set(questions.INFO)


def test_own_numbers_are_not_asked_again(officer):
    officer.post("/", data={"complaint": "A man called me from 9000011111 and took my phone near the temple. My other number is 9000022222.", "token": officer.token()})
    now = site.ON_SCREEN["asha"]
    numbers = site.whose(now["case"])
    press(officer, now["saved_as"], "answers", **{f"whose_{i}": "own" for i in range(len(numbers))})
    assert numbers and site.whose(site.saved(now["saved_as"])) == []


def test_find_reports_and_old_addresses(officer, case):
    assert officer.get(f"/find.json?q={case}").json[0]["to"] == f"/case/{case}" and officer.get("/find.json?q=").json == []
    assert "bangles" not in str(officer.get("/find.json?q=house").json)
    register = officer.get("/reports/cases.csv").text
    assert case in register and "meter staff" in register and "bangles" not in register
    assert officer.get(f"/case/{case}/report.pdf").data[:4] == b"%PDF"
    assert "Sample" in officer.get("/case/DEMO-125").text
    for old, new in (("/matches", "similar"), ("/result", "overview"), ("/steps", "overview"), ("/ask", "questions")): assert officer.get(old).location == f"/case/{case}?tab={new}"
    for old in ("/groups", "/links", "/connections", "/records", "/overview"): assert officer.get(old).status_code == 200


def test_all_filters_work(officer, case):
    page = lambda q: officer.get("/cases?" + q).text
    assert case in page("type=House+theft&area=Seethammadhara&officer=asha&status=active") and case not in page("type=Chain+snatching") and case not in page("status=closed") and f"/case/{case}\"" not in page("officer=ravi")
    assert "DEMO-125" in page("source=samples&find=meter")
    upload(officer, case)
    assert "Shop camera still" in officer.get(f"/evidence?case={case}&kind=Photo&status=Not+reviewed").text and "Shop camera still" not in officer.get(f"/evidence?case={case}&kind=Document").text


def test_an_older_database_gets_the_new_pages(tmp_path, monkeypatch, supervisor):
    from cryptography.fernet import Fernet
    from parts.security import Vault
    old = Vault(str(tmp_path / "old.db"), Fernet.generate_key(), "k")
    old.save_case("asha", {"fir_contents": METER, "mo": site.reader.extract(METER), "latitude": 0.0, "longitude": 0.0})
    with old.db() as db: db.execute("drop table events"); db.execute("drop table evidence"); db.execute("delete from log")
    fresh = Vault(old.path, Fernet.generate_key(), "k"); fresh.box = old.box
    token = supervisor.token()
    monkeypatch.setattr(site, "vault", fresh); site.BRIEFS.clear()
    for address in ("/", "/cases", "/workspace", "/evidence", "/reports", "/intelligence", *(f"/case/CASE-0001?tab={t}" for t in site.TABS)): assert supervisor.get(address).status_code == 200, address
    assert token; site.BRIEFS.clear()
