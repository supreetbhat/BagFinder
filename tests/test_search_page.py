"""The passenger's search page, used the way a browser uses it. No login anywhere.

The fake model turns a picture or a text into a colour direction, so we know which bag must win.
"""

from datetime import date, timedelta
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, web

TODAY = date.today()
CLERK = {"station": "Köln Hbf"}


def photo(colour="red", kind="JPEG"):
    file = BytesIO()
    Image.new("RGB", (60, 40), colour).save(file, kind)
    return file.getvalue()


def fake_image(path):
    vector = np.zeros(768, dtype=np.float32)
    vector[:3] = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32).mean(axis=(0, 1))
    return vector / np.linalg.norm(vector)


def fake_text(text):
    vector = np.zeros(768, dtype=np.float32)
    vector[2 if "blau" in text else 0] = 1
    return vector


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    monkeypatch.setattr(database, "embed_image", fake_image)
    monkeypatch.setattr(web, "embed_image", fake_image)
    monkeypatch.setattr(web, "embed_text", fake_text)
    connection = database.connect(tmp_path / "bagfinder.db")
    yield connection
    connection.close()


def add(db, tmp_path, *colours, found_on=TODAY, station="Köln Hbf"):
    return database.add_bag(db, {"station": station}, [photo(c) for c in colours], tmp_path / "photos", found_on)


def search(text="", upload=None, lost_on=TODAY):
    files = {"photo": ("bag.jpg", upload, "image/jpeg")} if upload is not None else {"photo": ("", b"")}
    return TestClient(web.app).post("/", data={"text": text, "lost_on": str(lost_on)}, files=files)


def shown(answer):
    """Bag numbers on the page, in order."""
    return [int(part.split(",")[0]) for part in answer.text.split("<br>Bag ")[1:]]


def test_page_opens_without_login(db):
    answer = TestClient(web.app).get("/")
    assert answer.status_code == 200 and "Possible matches" not in answer.text


@pytest.mark.parametrize("given", [{"text": "blauer Koffer"}, {"upload": photo("blue")},
                                   {"upload": photo("blue", "HEIF")}, {"text": "blau", "upload": photo("blue")}])
def test_text_photo_or_both_find_the_right_bag_first(db, tmp_path, given):
    add(db, tmp_path, "red")
    blue = add(db, tmp_path, "blue", station="München Hbf")
    answer = search(**given)
    assert shown(answer)[0] == blue
    assert "München Hbf" in answer.text and TODAY.isoformat() in answer.text


def test_page_says_possible_match_and_bring_proof(db, tmp_path):
    add(db, tmp_path, "red")
    text = search("rot").text
    assert "Possible matches" in text and "bring proof that it is yours" in text
    assert "this is your bag" not in text.lower()


def test_at_most_five_bags_and_each_only_once(db, tmp_path):
    for _ in range(7):
        add(db, tmp_path, "red", "red", "red")
    bags = shown(search("rot"))
    assert len(bags) == 5 == len(set(bags))


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_nothing_given_asks_for_a_description(db, text):
    answer = search(text)
    assert answer.status_code == 400 and "Please describe your bag" in answer.text


@pytest.mark.parametrize("lost_on, message", [("", "Please enter the date"), ("yesterday", "Please enter the date"),
                                              ("2026-02-30", "Please enter the date"),
                                              (TODAY + timedelta(days=1), "cannot be in the future")])
def test_missing_wrong_or_future_date_is_refused_and_text_is_kept(db, lost_on, message):
    answer = search("roter Koffer", lost_on=lost_on)
    assert answer.status_code == 400 and message in answer.text and "roter Koffer" in answer.text


def test_only_bags_from_one_day_before_the_lost_date(db, tmp_path):
    add(db, tmp_path, "red", found_on=TODAY - timedelta(days=2))
    kept = add(db, tmp_path, "red", found_on=TODAY - timedelta(days=1))
    assert shown(search("rot")) == [kept]


def test_very_old_date_does_not_crash(db):
    assert search("rot", lost_on="0001-01-01").status_code == 200


def test_no_bags_gives_a_friendly_answer(db):
    answer = search("rot")
    assert answer.status_code == 200 and "No bags found yet" in answer.text


def test_returned_bag_is_not_shown(db, tmp_path):
    bag = add(db, tmp_path, "red")
    database.mark_returned(db, CLERK, bag)
    assert shown(search("rot")) == []


@pytest.mark.parametrize("bad", [b"I am a text file", photo()[:200]])
def test_file_that_is_not_a_photo_shows_a_message(db, bad):
    answer = search("rot", upload=bad)
    assert answer.status_code == 400 and "not a photo we can open" in answer.text


def test_search_photo_is_not_saved(db, tmp_path):
    add(db, tmp_path, "red")
    before = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    search(upload=photo("blue"))
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == before


def test_typed_code_is_shown_as_text_and_not_run(db):
    assert "<script>alert" not in search("</textarea><script>alert(1)</script>").text
