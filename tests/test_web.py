"""The clerk pages, used the way a browser uses them."""

from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, web

PASSWORD = "test-password"


def photo(size=(60, 40), **options):
    file = BytesIO()
    Image.new("RGB", size, "red").save(file, "JPEG", **options)
    return file.getvalue()


def files(*contents):
    return [("photos", (f"{n}.jpg", content, "image/jpeg")) for n, content in enumerate(contents)]


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    monkeypatch.setattr(database, "embed_image", lambda path: np.ones(768, dtype=np.float32))
    connection = database.connect(tmp_path / "bagfinder.db")
    database.add_clerk(connection, "katharina@bagfinder.example", PASSWORD, "Köln Hbf")
    database.add_clerk(connection, "jonas@bagfinder.example", PASSWORD, "München Hbf")
    yield connection
    connection.close()


def browser(name=None):
    client = TestClient(web.app)
    if name:
        answer = client.post("/clerk/login", data={"email": f"{name}@bagfinder.example", "password": PASSWORD})
        assert answer.url.path == "/clerk"
    return client


def count_bags(db):
    return db.execute("SELECT count(*) FROM bags").fetchone()[0]


def first_photo(db):
    return "/photos/" + db.execute("SELECT file FROM photos").fetchone()[0]


@pytest.mark.parametrize("method, page", [("GET", "/clerk"), ("POST", "/clerk/bags"), ("POST", "/clerk/bags/1/returned")])
def test_without_login_you_land_on_the_login_page(db, method, page):
    answer = browser().request(method, page, files=files(photo()) if page == "/clerk/bags" else None)
    assert answer.url.path == "/clerk/login"
    assert count_bags(db) == 0


def test_made_up_key_is_not_a_login(db):
    client = browser()
    client.cookies.set(web.COOKIE, "made-up")
    assert client.get("/clerk").url.path == "/clerk/login"


@pytest.mark.parametrize("email, message", [("katharina@bagfinder.example", "Wrong email or password"),
                                            ("katharina@gmail.com", "Please use your @bagfinder.example email"),
                                            ("", "Please use your @bagfinder.example email")])
def test_refused_login_shows_why(db, email, message):
    answer = browser().post("/clerk/login", data={"email": email, "password": "wrong"})
    assert answer.status_code == 400 and message in answer.text
    assert web.COOKIE not in answer.cookies


def test_typed_code_is_shown_as_text_and_not_run(db):
    answer = browser().post("/clerk/login", data={"email": '"><script>alert(1)</script>', "password": "x"})
    assert "<script>alert" not in answer.text


def test_login_key_is_protected_in_the_browser(db):
    answer = browser().post("/clerk/login", data={"email": "jonas@bagfinder.example", "password": PASSWORD},
                            follow_redirects=False)
    cookie = answer.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_logout_ends_the_login_even_for_a_copied_key(db):
    client = browser("katharina")
    key = client.cookies[web.COOKIE]
    client.post("/clerk/logout")
    client.cookies.set(web.COOKIE, key)
    assert client.get("/clerk").url.path == "/clerk/login"


def test_login_ends_after_a_while(db):
    client = browser("katharina")
    db.execute("UPDATE logins SET ends_at = '2020-01-01T00:00:00'")
    db.commit()
    assert client.get("/clerk").url.path == "/clerk/login"


def test_added_bag_is_listed_at_the_clerks_station_only(db):
    answer = browser("katharina").post("/clerk/bags", files=files(photo(), photo()))
    assert answer.status_code == 200 and "Köln Hbf" in answer.text and "Bags waiting here (1)" in answer.text
    assert first_photo(db) in answer.text
    assert "Bags waiting here (0)" in browser("jonas").get("/clerk").text


@pytest.mark.parametrize("upload, message", [
    ([], "1 to 5 photos"),
    ([("photos", ("", b"", "application/octet-stream"))], "1 to 5 photos"),
    (files(*[b"x"] * 6), "1 to 5 photos"),
    (files(b"I am a text file"), "not a photo we can open"),
])
def test_wrong_upload_shows_a_message_and_saves_nothing(db, upload, message):
    answer = browser("katharina").post("/clerk/bags", files=upload)
    assert answer.status_code == 400 and message in answer.text
    assert count_bags(db) == 0


def test_huge_file_is_refused(db, monkeypatch):
    monkeypatch.setattr(web, "MAX_FILE_SIZE", 100)
    answer = browser("katharina").post("/clerk/bags", files=files(photo()))
    assert "larger than 20 MB" in answer.text and count_bags(db) == 0


def test_sideways_phone_photo_is_shown_upright(db):
    exif = Image.Exif()
    exif[0x0112] = 6  # the phone's note: "turn me a quarter to see me upright"
    client = browser("katharina")
    client.post("/clerk/bags", files=files(photo(size=(60, 40), exif=exif)))
    assert Image.open(BytesIO(client.get(first_photo(db)).content)).size == (40, 60)


def test_returned_bag_and_its_photo_disappear(db):
    client = browser("katharina")
    client.post("/clerk/bags", files=files(photo()))
    assert browser().get(first_photo(db)).status_code == 200  # passengers see it without logging in
    assert "Bags waiting here (0)" in client.post("/clerk/bags/1/returned").text
    assert browser().get(first_photo(db)).status_code == 404
    assert "already returned" in client.post("/clerk/bags/1/returned").text


def test_clerk_at_another_station_cannot_return_it(db):
    browser("katharina").post("/clerk/bags", files=files(photo()))
    answer = browser("jonas").post("/clerk/bags/1/returned")
    assert answer.status_code == 400 and "only a clerk there" in answer.text


@pytest.mark.parametrize("file", ["bagfinder.db", "..%2Fbagfinder.db", "nothing.jpg"])
def test_other_files_cannot_be_downloaded(db, file):
    assert browser().get(f"/photos/{file}").status_code == 404
