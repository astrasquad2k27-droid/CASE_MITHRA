"""MEMBER 5: extra checks for the Guide. These must always pass."""
import io
import re

import pytest
from pypdf import PdfReader

import app as site
from parts import guide, rules

METER = "Two men came to our house in Seethammadhara at 2 PM to check the meter. My gold bangles are missing."


def read(pdf):
    pages = PdfReader(io.BytesIO(pdf)).pages
    return len(pages), " ".join(" ".join(p.extract_text() for p in pages).split())


def report(text, vehicle="", officer="asha"):
    r = site.study(text, vehicle)
    return r, *read(guide.make_report({**r["case"], "officer": officer}, r["level"], r["matches"], r["links"], r["steps"]))


def test_report_has_every_part():
    r, pages, text = report(METER, "AP99ZZ1234")
    assert pages == 1
    for words in ("NEW", "Downloaded by asha", "Lead level: " + r["level"], "Posed as meter staff", guide.NOTE, r["matches"][0]["case"]["record_id"], "Next steps"):
        assert words in text


def test_private_numbers_and_blame_are_hidden():
    _, _, text = report(METER + " Call me on 9876543210. The bike was AP 99 ZZ 1234. I suspect my neighbour Ramesh. We were asleep.", "AP99ZZ1234")
    assert not re.search(r"9876543210|AP ?99 ?ZZ ?1234|Ramesh", text) and "We were asleep" in text


def test_shared_number_shows_only_the_last_four():
    links = [("DEMO-125", "NEW", "suspect_vehicle", "AP99ZZ7001")]
    mo = rules.extract(METER)
    steps = guide.next_steps(mo, "Medium lead", [], links)
    _, text = read(guide.make_report({"record_id": "NEW", "fir_contents": METER, "mo": mo}, "Medium lead", [], links, steps))
    assert "******7001" in text and "AP99" not in text and "DEMO-125" in steps[1]


@pytest.mark.parametrize("text", [METER * 300, "word " * 9000, "x" * 9000, "నా బంగారు గాజులు పోయాయి. " * 50, "My phone\u2019s gone \u2013 \u20b95000"])
def test_any_complaint_fits_one_page(text):
    assert report(text)[1] == 1


def test_unknown_method_is_not_called_a_new_method():
    steps = guide.next_steps(rules.extract("Something is gone"), "New method", [], [])
    assert "how the theft was done" in steps[0] and not any("watch list" in s for s in steps)


def test_officer_can_download_the_report(officer):
    officer.post("/", data={"complaint": METER, "token": officer.token()})
    answer = officer.get("/report.pdf")
    assert answer.mimetype == "application/pdf" and "Downloaded by asha" in read(answer.data)[1]
