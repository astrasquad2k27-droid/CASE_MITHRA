import app as site
from parts import reader


def send(officer, text):
    return officer.post("/", data={"complaint": text, "token": officer.token()})


def test_short_complaint_asks_only_for_what_is_missing(officer):
    answer = send(officer, "my bike was stolen in Gajuwaka")
    assert "tab=questions" in answer.location
    page = officer.get("/ask", follow_redirects=True).text
    assert "How did they do it?" in page and "What time of day?" in page
    assert "Which area?" not in page  # Gajuwaka was said


def test_answers_fill_the_blanks_and_keep_the_rest(officer):
    send(officer, "my bike was stolen in Gajuwaka")
    page = officer.post("/ask", data={"method": "lock_broken", "time_band": "night", "area": "Pendurthi", "token": officer.token()}, follow_redirects=True).text
    mo = site.ON_SCREEN["asha"]["mo"]
    assert (mo["method"], mo["time_band"], mo["area"]) == ("lock_broken", "night", "Gajuwaka")  # an answer never replaces what was said
    page = officer.get("/result", follow_redirects=True).text
    assert "The handle lock was broken" in page and "What is missing" in page


def test_everything_can_be_skipped(officer):
    send(officer, "something is missing")
    page = officer.post("/ask", data={"skip": "1", "token": officer.token()}, follow_redirects=True).text
    assert "Possible connections" in page


def test_summary_reads_like_a_sentence():
    d = reader.extract("Two men came to our house in Seethammadhara at 2 PM to check the meter. My gold bangles were missing. Both wore helmets.")
    assert d["summary"] == ("There was a house theft in Seethammadhara, at about 2 PM. They posed as service staff to get in. "
                            "Property taken: gold bangles. Two persons with helmets were seen.")


def test_every_detail_has_words_for_the_summary():
    from parts import messy, rules
    assert set(messy.METHOD_SAID) == set(rules.LABEL) and set(messy.PLACE_SAID) == {p for p, _ in rules.PLACES}
    assert set(messy.SEEN_SAID) == {s for s, _ in rules.SEEN} and set(messy.HAPPENED) == set(rules.BY_TYPE)


def test_watch_list_follows_the_new_details(officer, monkeypatch):
    from parts import matcher
    send(officer, "my bike was stolen in Rushikonda")
    name = site.ON_SCREEN["asha"]["saved_as"]
    assert "The method is not known yet" in officer.get("/matches", follow_redirects=True).text
    assert not site.ON_SCREEN["asha"]["watched"]
    monkeypatch.setattr(site, "CASES", site.CASES[:1])  # one old phone theft, so this method is really new
    officer.post("/ask", data={"method": "pushed_away", "place": "beach_road", "time_band": "night", "token": officer.token()})
    now = site.ON_SCREEN["asha"]
    assert name not in now["alerts"]  # a case never alerts itself
    assert name in matcher.check_watch_list(site.DB, now["mo"])  # its new details are on the list


def test_matches_with_nothing_in_common_are_not_shown(officer):
    send(officer, "something is missing")
    assert "No similar case found" in officer.get("/matches", follow_redirects=True).text


def test_newest_case_comes_first_and_private_words_stay_out(tmp_path):
    from parts import matcher
    mo = reader.extract("my bike was stolen")
    dates = [m["case"]["date_from"] for m in matcher.find_matches(mo, site.CASES)]
    assert dates == sorted(dates, reverse=True)
    db = str(tmp_path / "w.db")
    matcher.save_to_watch_list(db, "CASE-1", {**mo, "item": "phone of Ramesh 9876543210"})
    assert b"Ramesh" not in open(db, "rb").read()
