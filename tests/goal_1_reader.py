from parts import reader

TEXT = "Somebody took my scooter last night after cutting something near the front wheel."


def test_ai_answer_is_used_and_asked_once(monkeypatch):
    calls = []
    def fake_ai(text):
        calls.append(text)
        return {"theft_type": "Two-wheeler theft", "method": "lock_broken", "place": "moon"}
    monkeypatch.setattr(reader, "ask_ai", fake_ai)
    first = reader.extract(TEXT)
    assert first["method"] == "lock_broken"
    assert first["place"] != "moon", "A value outside ALLOWED must be dropped"
    assert reader.extract(TEXT) == first
    assert len(calls) == 1, "The same text was sent to the AI twice"


def test_private_numbers_never_reach_the_ai(monkeypatch):
    sent = []
    monkeypatch.setattr(reader, "ask_ai", lambda text: sent.append(text))
    reader.extract("Call me on 98765 43210. My scooter AP99ZZ1234 was stolen at the market at 5 PM.")
    assert sent and "43210" not in sent[0] and "ZZ1234" not in sent[0]


def test_rules_work_without_ai(monkeypatch):
    monkeypatch.setattr(reader, "ask_ai", lambda text: None)
    assert reader.extract("My Redmi phone was taken while charging at the hospital, 11 PM")["method"] == "charging"
