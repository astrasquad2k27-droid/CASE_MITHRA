"""Checks for the case file: scenarios, questions, history, closing and reopening."""
import json
import os
import sqlite3

import pytest
from cryptography.fernet import Fernet

import app as site
import run_scenarios
from parts import ai, fir, questions, reader
from parts.security import Vault

with open(os.path.join(os.path.dirname(__file__), "scenarios.json"), encoding="utf-8") as f: SCENARIOS = json.load(f)
REFERENCE = SCENARIOS[0]["complaint"]


def case(text): return {"fir_contents": text, "mo": reader.extract(text)}
def asks(text): return {q["id"]: q["ask"] for q in questions.build(case(text))[0]}


def test_all_scenarios_pass():
    for r in run_scenarios.run(site):
        assert r["passed"], (r["id"], [c for c in r["checks"] if not c["ok"]])


def test_only_the_reference_is_called_real():
    assert [s["id"] for s in SCENARIOS if not s["invented"]] == ["TS-01"] and len({s["id"] for s in SCENARIOS}) == len(SCENARIOS) >= 10


def test_facts_that_were_not_said_stay_blank():
    facts = {r["label"]: r["value"] for r in fir.sheet(case(REFERENCE))}
    assert facts["Name"] == "P. Savitri Devi" and facts["Weight or size"] == "approximately 2 tolas" and facts["Reported"] == "14 Aug 2026 7:15 PM"
    assert not any(facts[k] for k in ("Face covered with", "Clothes", "Build or marks", "Went towards", "Vehicle number", "Value"))
    assert facts["Vehicle used"] == "A vehicle, kind not stated" and "Kapu" not in json.dumps(fir.sheet(case(REFERENCE)) + fir.timeline(REFERENCE))


def test_personal_particulars_never_reach_the_ai(monkeypatch):
    sent = []
    monkeypatch.setattr(reader, "ask_ai", lambda text: sent.append(text))
    reader.extract(REFERENCE)
    assert sent and not any(w in sent[0] for w in ("Kapu", "18-45/2", "Narayana", "61"))


def test_questions_do_not_assume_a_person():
    nobody = asks("My scooter was stolen from the market yesterday.")
    assert "person" in nobody and not {"face", "clothes", "number", "direction"} & set(nobody)
    someone = asks("A man on a red bike pulled my chain near the temple.")
    assert "person" not in someone and "number" in someone
    assert "Did any of them see it" in asks(REFERENCE)["witness"]


def test_ai_questions_are_kept_only_when_they_fit(monkeypatch):
    monkeypatch.setattr(ai, "ask", lambda chat, task: {"questions": [
        {"ask": "Did the bank staff notice anyone waiting outside?", "quote": "After completing her banking work"},
        {"ask": "What did the witness tell you?", "quote": "After completing her banking work"},
        {"ask": "What colour was his helmet?", "quote": "approached her from behind"},
        {"ask": "What is your caste?", "quote": "approached her from behind"},
        {"ask": "Did he use a key?", "quote": "words that are not there"}, "bad", {"ask": 5}]})
    assert [q["ask"] for q in questions.from_ai(case(REFERENCE))] == ["Did the bank staff notice anyone waiting outside?"]
    monkeypatch.setattr(ai, "ask", lambda chat, task: None)
    assert questions.from_ai(case(REFERENCE)) == []


def test_changed_history_is_noticed(tmp_path):
    v = Vault(str(tmp_path / "v.db"), Fernet.generate_key(), "k")
    number = v.save_case("asha", {"fir_contents": "x"})
    v.add_event("asha", number, "update", "secret evidence")
    assert v.changed_events() == [] and b"secret evidence" not in open(tmp_path / "v.db", "rb").read()
    with v.db() as db: db.execute("delete from events where id=2")
    assert v.changed_events() == [2]


def test_a_case_cannot_be_closed_or_reopened_twice(tmp_path):
    v = Vault(str(tmp_path / "v.db"), Fernet.generate_key(), "k")
    n = v.save_case("asha", {"fir_contents": "x"})
    assert not v.reopen_case("ravi", n, "why") and v.close_case("ravi", n, "done") and not v.close_case("ravi", n, "done")
    assert v.reopen_case("ravi", n, "new video") and v.close_case("ravi", n, "done again") and v.reopen_case("ravi", n, "more")
    assert [e["kind"] for e in v.events(n)] == ["registered", "closed", "reopened", "closed", "reopened"]
    with pytest.raises(ValueError): v.close_case("ravi", n, "  ")


def test_an_older_database_still_opens(tmp_path):
    path, key = str(tmp_path / "old.db"), Fernet.generate_key()
    v = Vault(path, key, "k"); n = v.save_case("asha", {"fir_contents": "x"})
    with sqlite3.connect(path) as db: db.execute("drop table events")
    again = Vault(path, key, "k")
    assert again.load_cases()[0]["record_id"] == n and again.events(n) == [] and again.close_case("ravi", n, "done")


def test_records_can_be_searched(officer):
    officer.post("/", data={"complaint": "My cigarette cartons were taken through the roof of my shop in Bheemili.", "token": officer.token()})
    name = site.ON_SCREEN["asha"]["saved_as"]
    assert name in officer.get("/records?find=roof+bheemili").text and name not in officer.get("/records?find=necklace+bheemili+hostel").text
    assert name not in officer.get("/records?status=closed").text and officer.get("/case/CASE-9999").status_code == 404


def test_numbers_are_unique_when_many_register_at_once():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool: made = list(pool.map(lambda i: site.vault.save_case("asha", {"fir_contents": str(i), "mo": reader.extract("hello"), "latitude": 0.0, "longitude": 0.0}), range(40)))
    assert len(set(made)) == 40 and site.vault.broken_log_line() is None


def test_quotes_are_the_exact_words_of_the_complaint():
    for s in SCENARIOS:
        whole = " ".join(s["complaint"].split())
        for q in questions.build(case(s["complaint"]))[0]:
            if "\u201c" in q["because"]: assert q["because"].split("\u201c")[1].rstrip("\u201d") in whole, (s["id"], q)


def test_a_place_or_car_that_was_only_mentioned_is_not_the_theft():
    asked = reader.extract("A woman asked me the address of the hospital and while I was talking my chain was gone.")
    assert asked["method"] == "asked_address" and not asked["place"]
    assert reader.extract("Laptop stolen from my car near Rushikonda beach. The glass was broken.")["theft_type"] != "Other motor vehicle theft"
    assert not reader.extract("My car was not there when I came back after the movie at 10 pm yesterday.")["clock"]


def test_money_fraud_gets_its_own_questions():
    ids = asks("Caller said he is from the bank and asked OTP, Rs 25000 was debited from my account on 01-12-2026.")
    assert set(ids) == {"payment", "caller", "bank"}


def test_two_people_on_a_bike_keep_their_bike():
    text = "My neighbour Suresh told me he saw two people on a black Pulsar pushing my scooter out at 3:30 AM on 05-12-2026."
    assert "black" in fir.profile(case(text))["vehicle"]["value"].lower()


def test_a_drink_given_by_a_stranger_is_not_a_loan():
    assert not reader.extract("My father was given tea by a co-passenger in the train and he woke up without his bag and ring.")["doubt"] == "unsure"
    assert reader.extract("My cycle is not there. Maybe my brother has taken it.")["doubt"] == "unsure"


def test_a_person_who_saw_it_is_followed_up():
    assert "What did they see themselves" in asks("The temple hundi was broken last night. The priest saw a man in a white shirt jumping the wall.")["witness"]
