import os
import re
import sys
import tempfile

import pytest
from cryptography.fernet import Fernet

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(SECRET_KEY="test-key", DATA_KEY=Fernet.generate_key().decode(), AI_MODE="off",
                  MO_DB=os.path.join(tempfile.mkdtemp(), "test.db"))
import app as site  # noqa: E402

site.vault.add_user("asha", "test-password-1", "officer")
site.vault.add_user("ravi", "test-password-2", "supervisor")


def token(page, address):
    return re.search(r'name="token" value="(\w+)"', page.get(address).text)[1]


@pytest.fixture
def enter():
    def go(name, password):
        page = site.app.test_client()
        page.post("/login", data={"name": name, "password": password, "token": token(page, "/login")})
        page.token = lambda: token(page, "/")
        return page
    return go


@pytest.fixture
def officer(enter): return enter("asha", "test-password-1")


@pytest.fixture
def supervisor(enter): return enter("ravi", "test-password-2")
