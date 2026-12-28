import app as site
from parts import reader

TEXT = "Two men came to our house in Seethammadhara at 2 PM to check the meter. After they left, my gold bangles were missing. Both wore helmets."


def level(monkeypatch, linked_case):
    """The lead level when only linked_case has the same made-up vehicle number."""
    cases = [{**c, "suspect_vehicle": "AP99ZZ7001" if c["record_id"] == linked_case else ""} for c in site.CASES]
    monkeypatch.setattr(site, "CASES", cases)
    return site.study(TEXT, "ap99 zz-7001")


def test_strong_lead_needs_the_same_case(monkeypatch):
    assert level(monkeypatch, "DEMO-125")["level"] == "Strong lead"  # best match and shared vehicle in one case
    other = level(monkeypatch, "DEMO-001")  # a phone theft: only the vehicle is the same
    assert other["matches"][0]["score"] >= 85 and other["level"] == "Medium lead" and other["linked"] == ["DEMO-001"]


def test_link_alone_is_a_medium_lead(monkeypatch):
    cases = [{**c, "suspect_vehicle": "AP99ZZ7001" if c["record_id"] == "DEMO-001" else ""} for c in site.CASES]
    monkeypatch.setattr(site, "CASES", cases)
    assert site.study("something is missing", "AP99ZZ7001", reader.extract("something is missing"))["level"] == "Medium lead"
