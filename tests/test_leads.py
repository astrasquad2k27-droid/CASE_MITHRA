"""Checks for leads: what is saved, who may change it, the due dates and where an overdue lead is shown."""
import re
from datetime import date, timedelta

import pytest

import app as site
from parts import leads
from test_workspace import METER, press

DAY = lambda n: (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def case(officer):
    officer.post("/", data={"complaint": METER, "token": officer.token()})
    return site.ON_SCREEN["asha"]["saved_as"]


def add(page, case, task="Collect the shop video", **more): return press(page, case, "lead_add", tab="leads", **{"task": task, "due": DAY(3), "priority": "Normal", **more})
def known(case, **more): return leads.build(site.vault.events(case), **more)
def brief(case): return next(b for c, _, b in site.briefs() if c["record_id"] == case)


def move(monkeypatch, days):
    """Pretend that some days have passed."""
    real = leads.build
    monkeypatch.setattr(leads, "build", lambda events, today=None: real(events, date.today() + timedelta(days=days)))
    site.BRIEFS.clear()


def test_a_lead_from_start_to_finish_with_a_follow_up(officer, case):
    assert "The lead was added for asha" in add(officer, case, why="A camera faces the gate", source="Shop owner").text
    first = known(case)[0]
    assert (first["state"], first["officer"], first["due"], first["source"]) == ("Open", "asha", DAY(3), "Shop owner")
    press(officer, case, "lead_progress", tab="leads", lead=first["key"], text="Asked the owner")
    assert (known(case)[0]["state"], known(case)[0]["note"]) == ("In progress", "Asked the owner")
    assert press(officer, case, "lead_finish", tab="leads", lead=first["key"], result="Useful", text="").status_code == 400
    assert press(officer, case, "lead_finish", tab="leads", lead=first["key"], result="Guilty", text="x").status_code == 400
    press(officer, case, "lead_finish", tab="leads", lead=first["key"], result="Useful", text="Bike went to Gajuwaka")
    done = known(case)[0]
    assert (done["state"], done["result"], done["open"]) == ("Done", "Useful", False)
    assert "Bike went to Gajuwaka" in officer.get(f"/case/{case}?tab=leads&after={first['key']}").text
    add(officer, case, "Check cameras at Gajuwaka", after=first["key"])
    second, first = known(case)
    assert second["from"]["key"] == first["key"] and first["led_to"][0]["key"] == second["key"]
    page = officer.get(f"/case/{case}?tab=timeline").text
    assert "Lead finished: useful" in page and "Lead added for asha" in page


def test_every_change_is_kept_and_private(officer, case):
    add(officer, case, "Speak to the zebra witness")
    key, before = known(case)[0]["key"], len(site.vault.events(case))
    press(officer, case, "lead_due", lead=key, due=DAY(9), text="The shop is shut")
    press(officer, case, "lead_finish", lead=key, result="Not needed", text="Same person as before")
    press(officer, case, "lead_reopen", lead=key, text="A different person")
    lead = known(case)[0]
    assert len(site.vault.events(case)) == before + 3 and (lead["due"], lead["moved"], lead["state"], lead["result"]) == (DAY(9), 1, "Open", "")
    assert not site.vault.changed_events() and b"zebra" not in open(site.DB, "rb").read()


@pytest.mark.parametrize("more, words", [({"task": "  "}, "Write what has to be done"), ({"due": ""}, "from today onwards"), ({"due": DAY(-1)}, "from today onwards"), ({"due": "2026-02-31"}, "from today onwards"), ({"priority": "Urgent"}, "Choose a priority")])
def test_a_wrong_form_saves_nothing_and_keeps_what_was_typed(officer, case, more, words):
    answer = add(officer, case, **{"why": "Typed reason", **more})
    assert answer.status_code == 400 and words in answer.text and known(case) == [] and 'value="Typed reason"' in answer.text


def test_only_the_officer_of_the_lead_or_a_supervisor_changes_it(officer, supervisor, case):
    assert add(officer, case, to="ravi").status_code == 403 and known(case) == []
    assert add(supervisor, case, to="nobody").status_code == 400 and known(case) == []
    add(supervisor, case, to="ravi")
    key = known(case)[0]["key"]
    for do, more in (("lead_progress", {}), ("lead_due", {"due": DAY(5), "text": "x"}), ("lead_finish", {"result": "Useful", "text": "x"}), ("lead_assign", {"to": "asha"})): assert press(officer, case, do, lead=key, **more).status_code == 403, do
    assert "Finish the lead" not in officer.get(f"/case/{case}?tab=leads").text
    press(supervisor, case, "lead_assign", lead=key, to="asha")
    assert known(case)[0]["officer"] == "asha" and "Finish the lead" in officer.get(f"/case/{case}?tab=leads").text
    assert press(officer, case, "lead_finish", lead="unknown", result="Useful", text="x").status_code == 404


def test_a_due_date_needs_a_reason_and_a_finished_lead_does_not_change(officer, case):
    add(officer, case)
    key = known(case)[0]["key"]
    assert press(officer, case, "lead_due", lead=key, due=DAY(8), text="").status_code == 400 and known(case)[0]["due"] == DAY(3)
    press(officer, case, "lead_finish", lead=key, result="Nothing found", text="No camera")
    before = len(site.vault.events(case))
    for do, more in (("lead_finish", {"result": "Useful", "text": "x"}), ("lead_progress", {"text": "x"}), ("lead_due", {"due": DAY(8), "text": "x"})): assert "already finished" in press(officer, case, do, lead=key, **more).text
    assert len(site.vault.events(case)) == before


def test_a_closed_case_locks_its_leads(officer, supervisor, case):
    add(officer, case)
    assert "1 lead is still open" in supervisor.get(f"/case/{case}").text
    press(supervisor, case, "close", text="Solved")
    key, before = known(case)[0]["key"], len(site.vault.events(case))
    for do, more in (("lead_add", {"task": "x", "due": DAY(1), "priority": "Low"}), ("lead_finish", {"lead": key, "result": "Useful", "text": "x"})): assert "This case is closed" in press(officer, case, do, **more).text
    page = officer.get(f"/case/{case}?tab=leads").text
    assert len(site.vault.events(case)) == before and "Collect the shop video" in page and "Add lead" not in page


def test_dates_and_order(officer, case):
    for task, n, level in (("later", 6, "High"), ("tomorrow low", 1, "Low"), ("tomorrow high", 1, "High")): add(officer, case, task, due=DAY(n), priority=level)
    assert [x["task"] for x in known(case)] == ["tomorrow high", "tomorrow low", "later"]
    assert [x["soon"] for x in known(case)] == [True, True, False] and not any(x["late"] for x in known(case))
    assert [x["late"] for x in known(case, today=date.today() + timedelta(days=3))] == [2, 2, 0]
    assert not any(x["late"] for x in known(case, today=date.today() + timedelta(days=1)))  # a lead is not late on its due date


def test_an_overdue_lead_comes_first(officer, supervisor, case, monkeypatch):
    add(officer, case, "Meet the watchman")
    assert brief(case)["next"]["text"] != "Meet the watchman" and not any("overdue" in a[0] for a in brief(case)["attention"])
    move(monkeypatch, 5)
    b = brief(case)
    assert b["next"]["text"] == "Meet the watchman" and "2 days late" in b["next"]["why"] and any(a[0] == "1 overdue lead" for a in b["attention"])
    assert "Open the leads" in officer.get(f"/case/{case}").text
    for page, title in ((officer, "My leads"), (supervisor, "Open leads")):
        text = page.get("/").text
        assert title in text and "Meet the watchman" in text and "2 days late" in text
    site.BRIEFS.clear()


def test_the_command_centre_shows_officers_only_their_own_leads(officer, supervisor, case):
    add(supervisor, case, "Ravi checks the register", to="ravi")
    shown = lambda page: f"<p>Ravi checks the register</p><small>ravi" in page.get("/").text
    assert not shown(officer) and shown(supervisor)


def test_a_suggested_action_becomes_a_lead(officer, case):
    form = re.search(r'name="do" value="lead_add">(.*?)<button', officer.get(f"/case/{case}").text, re.S)[1]
    sent = {name: site.app.jinja_env.filters["string"](value).replace("&#39;", "'") for name, value in re.findall(r'name="(\w+)" value="([^"]*)"', form)}
    assert sent["action"] == "cctv" and sent["priority"] == "High"
    press(officer, case, "lead_add", tab="leads", **sent)
    b = brief(case)
    assert "cctv" not in [a["key"] for a in b["todo"]] and b["leads"][0]["action"] == "cctv"
    assert any(a[0] == "Camera video not collected" for a in b["attention"])  # it is planned, not done
    assert "already a lead" in press(officer, case, "lead_add", **sent).text and len(known(case)) == 1
    press(officer, case, "lead_finish", lead=known(case)[0]["key"], result="Nothing found", text="The camera is broken")
    b = brief(case)
    assert "cctv" not in [a["key"] for a in b["todo"]] and not any(a[0] == "Camera video not collected" for a in b["attention"])
    assert add(officer, case, action="made_up").status_code == 400


def test_typed_words_are_shown_as_words(officer, case):
    add(officer, case, "<script>alert(1)</script>", why="<b>x</b>")
    for address in (f"/case/{case}?tab=leads", f"/case/{case}?tab=timeline", "/"): assert "<script>alert(1)" not in officer.get(address).text and "&lt;script&gt;" in officer.get(address).text
