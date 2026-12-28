import app as site

TEXT = "Someone stole gold bangles from our house in Gajuwaka."


def test_correction_is_saved_and_searched_again(officer):
    officer.post("/", data={"complaint": TEXT, "date": "2026-11-02", "token": officer.token()})
    name = site.ON_SCREEN["asha"]["saved_as"]
    page = officer.post("/correct", data={"theft_type": "House theft", "method": "back_door", "area": "Gajuwaka", "item": "gold bangles",
                                          "date": "2026-11-03", "token": officer.token()}, follow_redirects=True).text
    assert "Back door lock broken" in page and "03 Nov 2026" in page and "Corrected by you" in page
    saved = next(c for c in site.vault.load_cases() if c["record_id"] == name)
    assert saved["mo"]["method"] == "back_door" and saved["fir_contents"] == TEXT
    assert all(m["case"]["record_id"] != name for m in site.ON_SCREEN["asha"]["matches"])
    assert any("details corrected" in line for line in site.vault.read_log())
    assert site.vault.broken_log_line() is None


def test_date_of_theft_reaches_the_charts(officer):
    from parts import overview
    before = dict((m, n) for m, n, _ in overview.summary(site.all_cases())["months"])
    officer.post("/", data={"complaint": TEXT, "date": "2026-02-02", "token": officer.token()})
    after = dict((m, n) for m, n, _ in overview.summary(site.all_cases())["months"])
    assert after["Feb 2026"] == before["Feb 2026"] + 1


def test_correction_needs_the_form_token(officer):
    assert officer.post("/correct", data={"theft_type": "House theft"}).status_code == 400


def test_saved_case_can_be_opened_again(officer):
    officer.post("/", data={"complaint": TEXT, "token": officer.token()})
    name = site.ON_SCREEN["asha"]["saved_as"]
    site.ON_SCREEN.clear()  # as after a logout or a restart
    page = officer.get(f"/open/{name}", follow_redirects=True).text
    assert name in page and "Similar cases" in page
    assert officer.get("/open/CASE-9999").status_code == 404
