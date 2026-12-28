"""The first supervisor on a server comes from FIRST_USER and FIRST_PASSWORD."""
import pytest
from cryptography.fernet import Fernet

import app as site
from parts.security import Vault


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRST_USER", " boss ")
    monkeypatch.setenv("FIRST_PASSWORD", "first-password-1")
    return Vault(str(tmp_path / "new.db"), Fernet.generate_key().decode(), "test-key")


def test_first_supervisor_can_log_in(box):
    assert site.first_supervisor(box)
    assert box.login("boss", "first-password-1") == "supervisor"
    assert box.broken_log_line() is None


def test_nothing_changes_when_there_is_a_user(box):
    box.add_user("asha", "test-password-1", "officer")
    assert not site.first_supervisor(box)
    assert box.login("boss", "first-password-1") is None


def test_a_restart_keeps_the_first_password(box, monkeypatch):
    site.first_supervisor(box)
    monkeypatch.setenv("FIRST_PASSWORD", "other-password-2")
    assert not site.first_supervisor(box)
    assert box.login("boss", "first-password-1") == "supervisor"


@pytest.mark.parametrize("setting", ["FIRST_USER", "FIRST_PASSWORD"])
def test_both_settings_are_needed(box, monkeypatch, setting):
    monkeypatch.delenv(setting)
    assert not site.first_supervisor(box)
    assert not box.users()


def test_short_password_is_refused_but_the_app_starts(box, monkeypatch, capsys):
    monkeypatch.setenv("FIRST_PASSWORD", "short")
    assert not site.first_supervisor(box)
    assert not box.users()
    said = capsys.readouterr().out
    assert "at least 10 characters" in said and "short" not in said
