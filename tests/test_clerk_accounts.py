"""Problems found in a review of step 7, plus iPhone photos and the contents warning."""

import runpy
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, web

PASSWORD = "test-password"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts/add_clerk.py"


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    monkeypatch.setattr(database, "embed_image", lambda path: np.ones(768, dtype=np.float32))
    connection = database.connect(tmp_path / "bagfinder.db")
    database.add_clerk(connection, "jürgen@bagfinder.example", PASSWORD, "Köln Hbf")
    yield connection
    connection.close()


@pytest.mark.parametrize("email", ["jürgen@bagfinder.example", "nobody@bagfinder.example"])
def test_known_and_unknown_emails_do_the_same_slow_work(db, monkeypatch, email):
    calls = []
    real = database.hashlib.scrypt
    monkeypatch.setattr(database.hashlib, "scrypt", lambda *a, **k: calls.append(1) or real(*a, **k))
    with pytest.raises(ValueError):
        database.log_in(db, email, "wrong")
    assert len(calls) == 1


def test_clerk_with_umlaut_can_log_in_and_add_an_iphone_photo(db):
    client = TestClient(web.app)
    assert 'type="email"' not in client.get("/clerk/login").text  # browsers refuse umlauts in that kind of box
    page = client.post("/clerk/login", data={"email": "jürgen@bagfinder.example", "password": PASSWORD})
    assert "never the contents" in page.text
    file = BytesIO()
    Image.new("RGB", (60, 40), "red").save(file, "HEIF")
    page = client.post("/clerk/bags", files={"photos": ("IMG_1.HEIC", file.getvalue(), "image/heic")})
    assert "Bags waiting here (1)" in page.text


@pytest.mark.parametrize("second, saved", [(PASSWORD, True), ("a-typing-mistake", False)])
def test_password_is_asked_twice(db, monkeypatch, second, saved):
    typed = iter([PASSWORD, second])
    monkeypatch.setattr("getpass.getpass", lambda prompt: next(typed))
    monkeypatch.setattr("sys.argv", ["add_clerk.py", "lena@bagfinder.example", "Bonn Hbf"])
    if saved:
        runpy.run_path(str(SCRIPT))
    else:
        with pytest.raises(SystemExit, match="different"):
            runpy.run_path(str(SCRIPT))
    row = db.execute("SELECT 1 FROM clerks WHERE email = 'lena@bagfinder.example'").fetchone()
    assert (row is not None) == saved
