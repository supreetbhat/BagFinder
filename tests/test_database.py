"""The rules for clerks and bags. A fake embedding keeps these fast; one test uses the real model."""

from datetime import date, timedelta
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from bagfinder import database
from bagfinder.embed import embed_text
from bagfinder.search import rank_bags

PASSWORD = "test-password"
TODAY = date.today()


def photo(colour="red", kind="JPEG", **options):
    file = BytesIO()
    Image.new("RGB", (60, 40), colour).save(file, kind, **options)
    return file.getvalue()


@pytest.fixture
def db(tmp_path):
    connection = database.connect(tmp_path / "test.db")
    yield connection
    connection.close()


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "photos"


@pytest.fixture
def fake_model(monkeypatch):
    vector = np.zeros(768, dtype=np.float32)
    vector[0] = 1
    monkeypatch.setattr(database, "embed_image", lambda path: vector)


@pytest.fixture
def katharina(db):
    database.add_clerk(db, "katharina@bagfinder.example", PASSWORD, "Köln Hbf")
    return database.log_in(db, "katharina@bagfinder.example", PASSWORD)


@pytest.fixture
def jonas(db):
    database.add_clerk(db, "jonas@bagfinder.example", PASSWORD, "München Hbf")
    return database.log_in(db, "jonas@bagfinder.example", PASSWORD)


def nothing_saved(db, folder):
    rows = db.execute("SELECT (SELECT count(*) FROM bags) + (SELECT count(*) FROM photos)").fetchone()[0]
    return rows == 0 and not (folder.exists() and list(folder.iterdir()))


# --- Login ---

def test_login_gives_the_clerk_and_station(katharina):
    assert katharina["station"] == "Köln Hbf"


def test_capitals_and_spaces_in_the_email_do_not_matter(db, katharina):
    assert database.log_in(db, " Katharina@BagFinder.example ", PASSWORD)["id"] == katharina["id"]


@pytest.mark.parametrize("email", ["", "katharina", "@bagfinder.example", "k@gmail.com", "k@evilbagfinder.example",
                                   "k@bagfinder.example.com", "k@evil.com@bagfinder.example"])
def test_other_emails_are_refused(db, email):
    with pytest.raises(ValueError, match="Please use your @bagfinder.example email"):
        database.add_clerk(db, email, PASSWORD, "Köln Hbf")
    with pytest.raises(ValueError, match="Please use your @bagfinder.example email"):
        database.log_in(db, email, PASSWORD)


def test_wrong_password_and_unknown_email_get_the_same_answer(db, katharina):
    for email, password in [("katharina@bagfinder.example", "wrong"), ("katharina@bagfinder.example", ""),
                            ("nobody@bagfinder.example", PASSWORD), ("nobody@bagfinder.example", "nobody")]:
        with pytest.raises(ValueError, match="^Wrong email or password$"):
            database.log_in(db, email, password)


def test_password_is_not_stored_readable(db, katharina):
    assert PASSWORD not in katharina["password_hash"]


def test_same_password_is_stored_differently_for_each_clerk(katharina, jonas):
    assert katharina["password_hash"] != jonas["password_hash"]


def test_same_email_twice_is_refused(db, katharina):
    with pytest.raises(ValueError, match="already has an account"):
        database.add_clerk(db, "KATHARINA@bagfinder.example", PASSWORD, "Bonn Hbf")


@pytest.mark.parametrize("password, station", [("short", "Köln Hbf"), (PASSWORD, "  ")])
def test_short_password_or_missing_station_is_refused(db, password, station):
    with pytest.raises(ValueError):
        database.add_clerk(db, "k@bagfinder.example", password, station)


# --- Adding a bag ---

def test_bag_gets_the_clerks_station_and_todays_date(db, katharina, folder, fake_model):
    bag = database.add_bag(db, katharina, [photo()], folder)
    row = db.execute("SELECT * FROM bags WHERE id = ?", (bag,)).fetchone()
    assert (row["station"], row["found_on"]) == ("Köln Hbf", TODAY.isoformat())


@pytest.mark.parametrize("count", [1, 5])
def test_one_to_five_photos_work(db, katharina, folder, fake_model, count):
    bag = database.add_bag(db, katharina, [photo()] * count, folder)
    vectors, bag_ids = database.photos_to_search(db, TODAY)
    assert vectors.shape == (count, 768) and bag_ids == [bag] * count
    assert len(list(folder.iterdir())) == count


@pytest.mark.parametrize("count", [0, 6])
def test_no_photo_or_too_many_is_refused(db, katharina, folder, fake_model, count):
    with pytest.raises(ValueError, match="1 to 5 photos"):
        database.add_bag(db, katharina, [photo()] * count, folder)
    assert nothing_saved(db, folder)


@pytest.mark.parametrize("bad", [b"", b"hello, I am a text file", photo()[:200], b"%PDF-1.7 fake"])
def test_one_bad_file_means_no_bag_is_saved(db, katharina, folder, fake_model, bad):
    with pytest.raises(ValueError, match="not a photo we can open"):
        database.add_bag(db, katharina, [photo(), bad], folder)
    assert nothing_saved(db, folder)


def test_if_the_model_fails_halfway_nothing_is_saved(db, katharina, folder, monkeypatch):
    calls = []

    def breaks_on_second(path):
        calls.append(path)
        if len(calls) == 2:
            raise RuntimeError("model broke")
        return np.ones(768, dtype=np.float32)

    monkeypatch.setattr(database, "embed_image", breaks_on_second)
    with pytest.raises(RuntimeError):
        database.add_bag(db, katharina, [photo(), photo()], folder)
    assert nothing_saved(db, folder)


def test_gps_position_is_removed_from_saved_photos(db, katharina, folder, fake_model):
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"
    upload = photo(exif=exif)
    assert Image.open(BytesIO(upload)).getexif().get_ifd(0x8825)  # it really was there
    database.add_bag(db, katharina, [upload], folder)
    assert not Image.open(next(folder.iterdir())).getexif()


@pytest.mark.parametrize("kind", ["PNG", "HEIF"])
def test_other_photo_types_are_saved_as_jpeg(db, katharina, folder, fake_model, kind):
    database.add_bag(db, katharina, [photo(kind=kind)], folder)
    assert Image.open(next(folder.iterdir())).format == "JPEG"


def test_future_date_found_is_refused(db, katharina, folder, fake_model):
    with pytest.raises(ValueError, match="future"):
        database.add_bag(db, katharina, [photo()], folder, TODAY + timedelta(days=1))
    assert nothing_saved(db, folder)


# --- Returned ---

def test_returned_bag_is_no_longer_searched(db, katharina, folder, fake_model):
    returned = database.add_bag(db, katharina, [photo()], folder)
    waiting = database.add_bag(db, katharina, [photo()], folder)
    database.mark_returned(db, katharina, returned)
    assert database.photos_to_search(db, TODAY)[1] == [waiting]


def test_clerk_at_another_station_cannot_return_it(db, katharina, jonas, folder, fake_model):
    bag = database.add_bag(db, katharina, [photo()], folder)
    with pytest.raises(ValueError, match="Köln Hbf"):
        database.mark_returned(db, jonas, bag)
    assert database.photos_to_search(db, TODAY)[1] == [bag]


def test_returning_twice_or_an_unknown_bag_is_refused(db, katharina, folder, fake_model):
    bag = database.add_bag(db, katharina, [photo()], folder)
    database.mark_returned(db, katharina, bag)
    with pytest.raises(ValueError, match="already returned"):
        database.mark_returned(db, katharina, bag)
    with pytest.raises(ValueError, match="does not exist"):
        database.mark_returned(db, katharina, 999)


# --- Lost date ---

def test_lost_on_the_10th_searches_from_the_9th(db, katharina, folder, fake_model):
    bags = {day: database.add_bag(db, katharina, [photo()], folder, date(2026, 3, day)) for day in (8, 9, 10, 11)}
    assert database.photos_to_search(db, date(2026, 3, 10))[1] == [bags[9], bags[10], bags[11]]


def test_one_day_before_works_across_new_year(db, katharina, folder, fake_model):
    bag = database.add_bag(db, katharina, [photo()], folder, date(2025, 12, 31))
    assert database.photos_to_search(db, date(2026, 1, 1))[1] == [bag]


def test_missing_lost_date_is_refused(db):
    with pytest.raises(ValueError, match="date you lost"):
        database.photos_to_search(db, None)


def test_empty_database_can_still_be_searched(db):
    vectors, bag_ids = database.photos_to_search(db, TODAY)
    assert vectors.shape == (0, 768)
    assert rank_bags(np.ones(768, dtype=np.float32), vectors, bag_ids) == []


def test_bags_are_still_there_after_a_restart(db, katharina, folder, fake_model, tmp_path):
    bag = database.add_bag(db, katharina, [photo()], folder)
    again = database.connect(tmp_path / "test.db")
    assert database.photos_to_search(again, TODAY)[1] == [bag]
    again.close()


# --- Everything together, with the real model ---

def test_german_search_finds_the_right_stored_bag(db, katharina, jonas, folder):
    database.add_bag(db, katharina, [photo("blue")], folder)
    red = database.add_bag(db, jonas, [photo("red")], folder)
    vectors, bag_ids = database.photos_to_search(db, TODAY)
    assert rank_bags(embed_text("ein rotes Rechteck"), vectors, bag_ids)[0][0] == red
