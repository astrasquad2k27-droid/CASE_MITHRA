import score_reader
from parts import reader

ROWS = 'complaint,theft_type,method\n"Curtains one gone from somewhere",House theft,back_door\n"Curtains two gone from somewhere",House theft,back_door\n'


def run(tmp_path, monkeypatch, answer):
    path, waits = tmp_path / "c.csv", []
    path.write_text(ROWS)
    monkeypatch.setenv("AI_MODE", "groq")
    monkeypatch.setattr(reader, "ask_ai", answer)
    monkeypatch.setattr(reader, "STORIES", {})
    monkeypatch.setattr(score_reader.time, "sleep", waits.append)
    score_reader.main(path)
    assert reader.ask_ai is answer  # put back as it was
    return waits


def test_failures_are_reported(tmp_path, monkeypatch, capsys):
    waits = run(tmp_path, monkeypatch, lambda t: None)
    assert waits == [score_reader.PAUSE] and "NOT fair" in capsys.readouterr().out


def test_waits_between_questions_but_not_for_saved_answers(tmp_path, monkeypatch, capsys):
    good = lambda t: {"theft_type": "House theft", "method": "back_door"}
    assert run(tmp_path, monkeypatch, good) == [score_reader.PAUSE]
    assert run(tmp_path, monkeypatch, good) == []
    out = capsys.readouterr().out
    assert "method 2 right, 0 blank, 0 wrong" in out and "method 0 right, 2 blank" in out
