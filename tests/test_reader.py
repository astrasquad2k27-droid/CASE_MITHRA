"""Extra checks for the Reader."""
import io
import csv
import json

from parts import reader


def test_private_numbers_are_hidden():
    text = ("Call +91 98765 43210 or 987-654-3210. Bike AP 39 AB 1234, car 22BH1234AA, IMEI 356789012345678, "
            "ID 1234 5678 9012, UPI ravi@okbank. Stolen at 5:30 PM, value 45000 rupees.")
    out = reader.hide_private(text)
    for secret in ["43210", "654-3210", "AB 1234", "22BH", "356789", "5678", "okbank"]:
        assert secret not in out, secret
    assert "5:30 PM" in out and "45000" in out


def test_bad_ai_answers_are_dropped():
    assert reader.clean({"theft_type": "Murder", "method": 5, "place": ["house"], "extra": "x"}) == {}
    assert reader.clean("hello") == {}
    assert reader.clean({"theft_type": "House theft", "method": "fake_buyer"}) == {"theft_type": "House theft"}


def test_ai_failure_uses_the_rules(monkeypatch):
    monkeypatch.setenv("AI_MODE", "ollama")
    def broken(*a, **k): raise OSError("Ollama is not running")
    monkeypatch.setattr(reader.urllib.request, "urlopen", broken)
    assert reader.extract("My Vivo phone was taken while charging at the hospital")["method"] == "charging"


def test_ollama_request_and_answer(monkeypatch):
    monkeypatch.setenv("AI_MODE", "ollama")
    sent = {}
    def fake(request, timeout):
        sent.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"message": {"content": '{"theft_type": "Shop theft", "method": "roof"}'}}).encode())
    monkeypatch.setattr(reader.urllib.request, "urlopen", fake)
    assert reader.extract("They came from the top and took everything. Call 9876543210")["method"] == "roof"
    assert sent["think"] is False and "9876543210" not in json.dumps(sent)


def test_complaint_is_not_in_the_saved_file(monkeypatch):
    monkeypatch.setattr(reader, "ask_ai", lambda t: {"theft_type": "House theft"})
    reader.extract("Zebra curtains were taken from our home")
    assert "Zebra" not in open(reader.saved_file()).read()


def test_numbers_written_in_other_ways_are_hidden():
    for number in ["98 76 54 32 10", "9876.543.210", "0091 9876543210", "AP.99.ZZ.1234", "AP/99/ZZ/1234", "AP 99 - ZZ - 1234", "AP-99-1234",
                   "4111 1111 1111 1111", "123456789012345678", "35 678901 234567 8", "ABCDE1234F"]:
        out = reader.hide_private(f"The number is {number} sir")
        assert out.startswith("The number is [") and out.endswith("] sir"), out
    safe = "At 10 pm 2000 rupees and 1,50,000 more were taken on 8-12-2026"
    assert reader.hide_private(safe) == safe


def test_new_wording_keeps_its_score():
    """If a change makes the Reader worse on new wording, this fails."""
    for name, least in (("tuned", 32), ("check", 32)):
        with open(f"data/new_wording_{name}.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert sum(reader.extract(r["complaint"])["method"] == r["method"] for r in rows) >= least, name


def test_post_office_is_not_a_police_officer():
    d = reader.extract("He wanted to know where the post office is, then he grabbed my gold chain and ran.")
    assert d["method"] == "asked_address"
