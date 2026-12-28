import app as site
from parts import grouper


def test_meter_staff_cases_form_one_group():
    label = dict(zip([c["record_id"] for c in site.CASES], grouper.find_groups(site.CASES)))
    numbers = {int(label[f"DEMO-{n}"]) for n in ["125", "126", "128", "134", "142"]}
    assert len(numbers) == 1 and -1 not in numbers
    assert label["DEMO-014"] == -1, "The back-door case must stay a loner"


def test_reasons_are_shown():
    cases = [c for c in site.CASES if c["record_id"] in ("DEMO-125", "DEMO-128", "DEMO-142")]
    assert any("meter staff" in str(r).lower() for r in grouper.group_reasons(cases))
