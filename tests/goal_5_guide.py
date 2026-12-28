import app as site
from parts import guide, matcher, rules

MO = rules.extract("Two men came to our house at 2 PM to check the meter. My gold bangles are missing.")
MATCHES = matcher.find_matches(MO, site.CASES)
LINK = [("NEW", "DEMO-125", "suspect_vehicle", "AP99ZZ12")]


def test_each_level_gives_different_steps():
    levels = ["Strong lead", "Medium lead", "Weak lead", "New method"]
    answers = [tuple(guide.next_steps(MO, level, MATCHES, LINK if level == "Strong lead" else [])) for level in levels]
    assert len(set(answers)) == 4 and all(answers)


def test_report_is_a_pdf():
    case = {"record_id": "NEW", "fir_contents": "Test complaint", "mo": MO}
    pdf = guide.make_report(case, "Medium lead", MATCHES, [], ["Check CCTV"])
    assert pdf and bytes(pdf)[:4] == b"%PDF"
