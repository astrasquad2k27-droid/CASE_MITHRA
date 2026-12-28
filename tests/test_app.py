"""These must always pass. If one fails, do not merge."""
import sqlite3

import app as site

TEXT = "Two men came to our house in Seethammadhara at 2 PM to check the meter. My gold bangles are missing."


def save(page): return page.post("/", data={"complaint": TEXT, "token": page.token()}, follow_redirects=True)


def test_every_screen_opens(officer):
    assert "CASE-" in save(officer).text
    for address in ["/", "/matches", "/groups", "/links", "/steps", "/records"]:
        assert officer.get(address, follow_redirects=True).status_code == 200


def test_the_five_promises():
    from parts import grouper, guide, linker, matcher, reader
    mo = reader.extract("My black Splendor was stolen near the hospital in Gajuwaka at 3 PM")
    assert set(reader.FIELDS) <= set(mo)
    matches = matcher.find_matches(mo, site.CASES)
    assert matches[0]["score"] >= matches[-1]["score"]
    assert len(grouper.find_groups(site.CASES)) == len(site.CASES)
    assert isinstance(linker.find_links(site.CASES), list)
    assert guide.next_steps(mo, "New method", matches, [])


def test_no_page_opens_without_login():
    page = site.app.test_client()
    for rule in site.app.url_map.iter_rules():
        if rule.endpoint not in ("login", "static", "logout"):
            assert page.get(rule.rule).headers.get("Location") == "/login", rule.rule


def test_form_without_token_is_refused(officer):
    assert officer.post("/", data={"complaint": TEXT}).status_code == 400


def test_only_supervisor_sees_the_log(officer, supervisor):
    assert officer.get("/activity").status_code == 403
    assert supervisor.get("/activity").status_code == 200


def test_complaint_is_encrypted_on_disk(officer):
    save(officer)
    with sqlite3.connect(site.DB) as db:
        secret = db.execute("select secret from cases").fetchall()
    assert secret and all(b"bangles" not in s[0] for s in secret)


def test_five_wrong_passwords_lock_the_account():
    site.vault.add_user("lock", "test-password-3", "officer")
    for _ in range(5): assert site.vault.login("lock", "wrong") is None
    assert site.vault.login("lock", "test-password-3") is None


def test_changed_log_is_noticed(tmp_path):
    from cryptography.fernet import Fernet
    from parts.security import Vault
    v = Vault(str(tmp_path / "v.db"), Fernet.generate_key(), "k")
    for n in "123": v.write_log("asha", "case saved", n)
    assert v.broken_log_line() is None
    with v.db() as db: db.execute("update log set who='ravi' where id=2")
    assert v.broken_log_line() == 2
