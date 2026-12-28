"""Extra checks for the Reader."""
import io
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
