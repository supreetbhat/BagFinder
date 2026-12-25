"""The public demo: private copies, limits, and no way in when demo mode is off."""

import json
import re
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, demo, web

TODAY = date.today()


def photo(colour="red", size=(60, 40)):
    file = BytesIO()
    Image.new("RGB", size, colour).save(file, "PNG")
    return file.getvalue()


def fake_image(path):
    vector = np.zeros(768, dtype=np.float32)
    vector[:3] = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32).mean(axis=(0, 1))
    return vector / np.linalg.norm(vector)


@pytest.fixture
def clock(monkeypatch):
    """A clock we can move, so no test has to wait an hour."""
    now = [1_000_000.0]
    # Only demo.py gets the fake clock. date.today() must keep working for everyone else.
    monkeypatch.setattr(demo, "time", SimpleNamespace(time=lambda: now[0]))
    return now


@pytest.fixture
def demo_on(tmp_path, monkeypatch, clock):
    bags = tmp_path / "bags"
    bags.mkdir()
    (bags / "blue.png").write_bytes(photo("blue"))
    (bags / "bags.json").write_text(json.dumps([
        {"photos": ["blue.png"], "station": "Berlin Hbf", "days_ago": 3},
        {"photos": ["blue.png"], "station": demo.STATION, "days_ago": 0}]))
    monkeypatch.setenv("BAGFINDER_DEMO", "1")
    monkeypatch.setenv("BAGFINDER_DEMO_BAGS", str(bags))
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path / "real_data"))
    monkeypatch.setattr(database, "embed_image", fake_image)
    monkeypatch.setattr(web, "embed_image", fake_image)
    demo.prepare()
    yield tmp_path
    demo.stop()


def visitor(role="clerk"):
    client = TestClient(web.app)
    assert client.post("/demo", data={"role": role}).status_code == 200
    return client


def add(client, *uploads):
    return client.post("/clerk/bags", files=[("photos", ("bag.png", upload, "image/png")) for upload in uploads])


def search(client, upload, lost_on=TODAY):
    return client.post("/", data={"lost_on": str(lost_on)}, files={"photo": ("bag.png", upload, "image/png")})


def photos_on(page):
    return re.findall(r'<img src="(/photos/[^"]+)"', page.text)


def test_visitor_adds_a_bag_as_clerk_and_finds_it_as_passenger(demo_on):
    client = visitor("clerk")
    mine = photos_on(add(client, photo("red")))[0]
    client.post("/demo", data={"role": "passenger"})  # changing sides keeps the same copy
    assert photos_on(search(client, photo("red")))[0] == mine
    assert client.get(mine).status_code == 200


def test_another_visitor_sees_neither_the_bag_nor_its_photo(demo_on):
    first, second = visitor(), visitor()
    mine = photos_on(add(first, photo("red")))[0]
    assert mine not in search(second, photo("red")).text and mine not in second.get("/clerk").text
    assert second.get(mine).status_code == 404
    assert second.post("/clerk/bags/3/returned").status_code == 400  # it does not exist for them


def test_returning_a_starting_bag_changes_only_your_own_copy(demo_on):
    first, second = visitor(), visitor()
    assert "waiting here (0)" in first.post("/clerk/bags/2/returned").text
    assert "waiting here (1)" in second.get("/clerk").text


@pytest.mark.parametrize("page", ["/", "/clerk"])
def test_without_starting_you_land_on_the_demo_page(demo_on, page):
    assert TestClient(web.app).get(page).url.path == "/demo"


def test_made_up_visitor_key_opens_nothing(demo_on):
    client = TestClient(web.app)
    client.cookies.set(demo.COOKIE, "../template")
    assert client.get("/clerk").url.path == "/demo"


def test_after_an_hour_the_copy_is_closed_and_deleted(demo_on, clock):
    client = visitor()
    mine = photos_on(add(client, photo("red")))[0]
    folder = next(iter(demo.visits.values())).folder
    clock[0] += demo.MINUTES * 60
    assert client.get(mine).url.path == "/demo"
    assert not folder.exists()


def test_stopping_the_server_deletes_all_uploads(demo_on):
    add(visitor(), photo("red"))
    root = demo.root
    demo.stop()
    assert not root.exists() and not demo.visits


def test_limits_on_bags_photos_and_file_size(demo_on, monkeypatch):
    client = visitor()
    assert "1 to 3 photos" in add(client, *[photo()] * 4).text
    for _ in range(demo.MAX_ADDED_BAGS):
        assert add(client, photo()).status_code == 200
    answer = add(client, photo())
    assert answer.status_code == 400 and "allows 10 added bags" in answer.text
    assert "waiting here (11)" in client.get("/clerk").text
    monkeypatch.setattr(demo, "MAX_FILE_SIZE", 10)
    assert "larger than 10 MB" in add(client, photo()).text and "larger than 10 MB" in search(client, photo()).text


def test_returning_bags_does_not_get_around_the_limit(demo_on, monkeypatch):
    monkeypatch.setattr(demo, "MAX_ADDED_BAGS", 1)
    client = visitor()
    add(client, photo())
    client.post("/clerk/bags/3/returned")
    assert "allows 1 added" in add(client, photo()).text


def test_full_demo_says_busy_and_frees_quiet_places(demo_on, monkeypatch, clock):
    monkeypatch.setattr(demo, "MAX_VISITORS", 2)
    quiet, active = visitor(), visitor()
    late = TestClient(web.app)
    answer = late.post("/demo", data={"role": "clerk"})
    assert answer.status_code == 503 and "The demo is busy" in answer.text
    clock[0] += demo.IDLE_MINUTES * 60
    active.get("/clerk")
    assert late.post("/demo", data={"role": "clerk"}).url.path == "/clerk"
    assert quiet.get("/clerk").url.path == "/demo" and active.get("/clerk").url.path == "/clerk"


def test_found_dates_count_back_from_today(demo_on):
    client = visitor("passenger")
    assert str(TODAY - timedelta(days=3)) in search(client, photo("blue"), TODAY - timedelta(days=3)).text
    assert "Berlin" not in search(client, photo("blue")).text


def test_every_page_warns_visitors(demo_on):
    client = visitor()
    for page in ("/demo", "/", "/clerk"):
        assert "do not upload people, bag contents or personal details" in client.get(page).text


def test_password_login_is_off_in_the_demo(demo_on):
    client = TestClient(web.app)
    assert client.get("/clerk/login").url.path == "/demo"
    assert client.post("/clerk/login", data={"email": "demo@bagfinder.example", "password": "x"}).url.path == "/demo"


def test_demo_does_not_touch_the_real_data(demo_on):
    add(visitor(), photo())
    assert not (demo_on / "real_data").exists()


@pytest.mark.parametrize("value", [None, "", "0", "true"])
def test_with_demo_mode_off_nobody_gets_in_without_a_password(tmp_path, monkeypatch, value):
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    monkeypatch.delenv("BAGFINDER_DEMO", raising=False)
    if value is not None:
        monkeypatch.setenv("BAGFINDER_DEMO", value)
    client = TestClient(web.app)
    assert client.get("/demo").status_code == 404
    assert client.post("/demo", data={"role": "clerk"}).status_code == 404
    client.cookies.set(demo.COOKIE, "anything")
    assert client.get("/clerk").url.path == "/clerk/login"
    assert "This is a demo" not in client.get("/").text


def test_photo_with_too_many_pixels_is_refused_before_decoding(monkeypatch):
    monkeypatch.setattr(database, "MAX_PIXELS", 100)
    monkeypatch.setattr(database, "load_image", lambda file: pytest.fail("the photo was decoded"))
    with pytest.raises(ValueError, match="50 megapixels"):
        database.open_upload(photo())


def test_lost_date_is_filled_in_only_in_the_demo(demo_on, monkeypatch):
    week_ago = f'value="{TODAY - timedelta(days=7)}"'
    assert week_ago in visitor("passenger").get("/").text
    monkeypatch.delenv("BAGFINDER_DEMO")
    assert week_ago not in TestClient(web.app).get("/").text


def test_all_starting_bags_are_complete_and_credited():
    folder = Path(__file__).resolve().parents[1] / "demo"
    bags = json.loads((folder / "bags.json").read_text())
    assert len(bags) >= 15 and any(bag["station"] == demo.STATION for bag in bags)
    for bag in bags:
        assert bag["photo by"] and bag["licence"] and 0 <= bag["days_ago"] <= 7
        assert all((folder / name).exists() for name in bag["photos"])


# --- Problems found in the review before going online ---

def test_copy_that_ends_during_an_upload_is_deleted_afterwards(demo_on, monkeypatch, clock):
    client = visitor()
    folder = next(iter(demo.visits.values())).folder

    def slow_model(path):
        clock[0] += demo.MINUTES * 60  # the hour ends while the model is working
        TestClient(web.app).get("/demo")  # and somebody else's visit triggers the cleaning
        assert folder.exists()
        return np.ones(768, dtype=np.float32)

    monkeypatch.setattr(database, "embed_image", slow_model)
    answer = add(client, photo())
    assert answer.url.path == "/demo" and answer.status_code == 200
    assert not folder.exists()


def test_opening_the_demo_page_deletes_ended_copies(demo_on, clock):
    visitor()
    folder = next(iter(demo.visits.values())).folder
    clock[0] += demo.MINUTES * 60
    TestClient(web.app).get("/demo")
    assert not folder.exists()


def test_all_uploads_together_are_limited(demo_on, monkeypatch):
    first, second = visitor(), visitor()
    assert demo.stored_mb() == 0  # starting photos do not count
    add(first, photo())
    assert demo.stored_mb() > 0
    monkeypatch.setattr(demo, "MAX_STORED_MB", demo.stored_mb())
    answer = add(second, photo())
    assert answer.status_code == 400 and "cannot store more photos" in answer.text


def test_places_taken_by_a_script_are_free_after_a_minute(demo_on, monkeypatch, clock):
    monkeypatch.setattr(demo, "MAX_VISITORS", 2)
    person = visitor()
    TestClient(web.app).post("/demo", follow_redirects=False)  # takes a place and never comes back
    clock[0] += demo.UNUSED_SECONDS
    assert visitor().get("/clerk").url.path == "/clerk"
    assert person.get("/clerk").url.path == "/clerk"


@pytest.mark.parametrize("text, status", [("a" * 230, 200), ("a\r\n" * 115, 200), ("a" * 231, 400), ("a" * 500_000, 400)])
def test_length_of_the_description_is_checked_on_the_server(demo_on, monkeypatch, text, status):
    monkeypatch.setattr(web, "embed_text", lambda text: np.ones(768, dtype=np.float32))
    answer = visitor("passenger").post("/", data={"text": text, "lost_on": str(TODAY)}, files={"photo": ("", b"")})
    assert answer.status_code == status and len(answer.text) < 20_000


@pytest.mark.parametrize("number", ["0", "-1", "99999999999999999999", "abc"])
def test_impossible_bag_numbers_do_not_crash(demo_on, number):
    assert visitor().post(f"/clerk/bags/{number}/returned").status_code == 422
