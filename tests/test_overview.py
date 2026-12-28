import app as site
from parts import overview


def test_counts_agree_with_the_cases():
    o = overview.summary(site.CASES)
    in_heat = sum(n for _, _, cells in o["heat"] for _, n, _ in cells)
    assert o["total"] == len(site.CASES) == in_heat + o["no_time"] == sum(n for _, n, _ in o["months"])


def test_filter_and_empty_list():
    o = overview.summary(site.CASES, "Chain snatching")
    assert o["total"] == sum(c["mo"]["theft_type"] == "Chain snatching" for c in site.CASES) > 0
    assert overview.summary(site.CASES, "wrong name")["total"] == len(site.CASES)
    assert overview.summary([])["total"] == 0


def test_page_opens(officer):
    assert "When thefts happen" in officer.get("/overview?type=Chain+snatching").text
