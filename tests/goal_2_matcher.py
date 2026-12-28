from parts import matcher, rules


def test_lead_levels():
    assert matcher.lead_level(85, True) == "Strong lead"
    assert matcher.lead_level(85, False) == "Medium lead"
    assert matcher.lead_level(10, True) == "Medium lead"
    assert matcher.lead_level(84, False) == "Weak lead"
    assert matcher.lead_level(50, False) == "Weak lead"
    assert matcher.lead_level(49, False) == "New method"


def test_watch_list_remembers(tmp_path):
    db = str(tmp_path / "watch.db")
    drain = rules.extract("Gold chain pulled from my neck by two men on a bike near the temple at 7 AM")
    matcher.save_to_watch_list(db, "CASE-1", drain)
    assert matcher.check_watch_list(db, drain) == ["CASE-1"]
    other = rules.extract("My laptop bag was taken while I was asleep at the railway station at 11 PM")
    assert matcher.check_watch_list(db, other) == []
