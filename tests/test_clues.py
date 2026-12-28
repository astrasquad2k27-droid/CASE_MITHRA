import app as site
from parts import clues, reader


def names(text): return [c["name"] for c in clues.find_clues(text)]


def test_every_useful_clue_is_found():
    found = names("Two men on a black pulsar snatched my chain. They ran towards NAD Junction. The watchman saw them and there is a cctv.")
    assert {"People", "Vehicle they used", "Which way they went", "Camera", "Someone may have seen"} <= set(found)


def test_what_is_denied_is_not_a_clue():
    found = names("There is no cctv. There was no watchman. My phone is missing.")
    assert "Camera" not in found and "Someone may have seen" not in found


def test_own_travel_is_not_an_escape():
    assert "Which way they went" not in names("My front lock was broken when we went to village")


def test_words_come_from_the_complaint():
    text = "Shop owner says two boys came at night. The shutter lock was cut."
    for c in clues.find_clues(text): assert c["words"] in text


def test_garbled_complaints():
    d = reader.extract("sirr yestrdy nite 9pm nenu gajuwka bustand lo unna,2 persns helmt petkoni bike ap31ab7788 medha vachi naa gold chian lagesaru")
    assert (d["theft_type"], d["method"], d["place"], d["area"]) == ("Chain snatching", "bike_pull", "bus_stand", "Gajuwaka")
    d = reader.extract("my hous frnt dor lok brokn wen we went to vilage 2 days,gld bangels n cash gon,seethamadhara")
    assert (d["theft_type"], d["method"]) == ("House theft", "front_lock_away")
    d = reader.extract("electrcty peple ani chepi 2 members intiki vacharu vallu velaka naa bangles levu aftrnon madhurwada")
    assert (d["theft_type"], d["method"], d["place"]) == ("House theft", "fake_staff", "house")


def test_pattern_counts_are_true():
    mo = reader.extract("Two men came to our house in Seethammadhara at 2 PM to check the meter. My gold bangles were missing.")
    p = clues.pattern(mo, site.CASES)
    same = [c for c in site.CASES if c["mo"]["method"] == "fake_staff"]
    assert p["count"] == len(same)
    for line in p["lines"]:
        assert line["times"] <= len(same)
    assert clues.pattern(reader.extract("hello"), site.CASES) is None


def test_clues_are_on_the_page(officer):
    officer.post("/", data={"complaint": "Two men on a black pulsar pulled my gold chain from my neck in Gajuwaka", "token": officer.token()})
    page = officer.get("/result", follow_redirects=True).text + officer.get("/matches", follow_redirects=True).text
    assert "Clues to follow" in page and "What older cases show" in page
