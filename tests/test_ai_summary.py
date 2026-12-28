import app as site
from parts import messy, reader

TEXT = "My scooter was parked near the hospital in Gajuwaka. At 6 PM the lock was broken and it was gone. Call 9876543210."
GOOD = "The complainant parked a scooter near a hospital in Gajuwaka. At 6 PM the lock was found broken and the scooter was missing."


def test_good_summary_is_kept():
    assert messy.safe_story(GOOD, TEXT) == GOOD


def test_added_facts_are_refused():
    for bad in ["A scooter worth 80000 was stolen near a hospital in Gajuwaka.", "The scooter was stolen near a hospital in Pendurthi.",
                "The scooter was stolen near a temple in Gajuwaka.", "The scooter was stolen by Ramesh near a hospital.",
                "A gang stole the scooter near a hospital in Gajuwaka.", "short", None, ["list"], "x" * 900]:
        assert messy.safe_story(bad, TEXT) == "", bad


def answer(summary):
    return lambda text: {"theft_type": "Two-wheeler theft", "method": "lock_broken", "summary": summary}


def test_summary_is_shown_and_not_saved_in_plain_text(officer, monkeypatch):
    monkeypatch.setattr(reader, "ask_ai", answer(GOOD))
    officer.post("/", data={"complaint": TEXT, "token": officer.token()})
    assert GOOD in officer.get("/result", follow_redirects=True).text and "Written by AI" in officer.get("/result", follow_redirects=True).text
    assert "complainant parked" not in open(reader.saved_file()).read()
    assert "complainant parked" not in open(site.vault.path, "rb").read().decode("latin-1")


def test_summary_stays_after_answers_but_goes_after_a_correction(officer, monkeypatch):
    monkeypatch.setattr(reader, "ask_ai", answer(GOOD))
    officer.post("/", data={"complaint": TEXT, "token": officer.token()})
    officer.post("/ask", data={"item": "grey Activa", "token": officer.token()})
    assert "Written by AI" in officer.get("/result", follow_redirects=True).text
    officer.post("/correct", data={"theft_type": "Shop theft", "token": officer.token()})
    assert "Written by AI" not in officer.get("/result", follow_redirects=True).text


def test_no_ai_means_no_ai_summary(officer):
    officer.post("/", data={"complaint": TEXT + " Please help.", "token": officer.token()})
    assert "Written by AI" not in officer.get("/result", follow_redirects=True).text


def test_scoring_does_not_ask_again(monkeypatch):
    calls = []
    monkeypatch.setattr(reader, "ask_ai", lambda t: calls.append(t) or {"theft_type": "House theft", "summary": ""})
    for story in (False, False, True, True): reader.extract("Curtains were taken from our home today", story)
    assert len(calls) == 1
