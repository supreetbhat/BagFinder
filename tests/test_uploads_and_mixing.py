"""Problems found in a review of step 8: risky file types, huge search photos, and photo + text together."""

from datetime import date
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, web


def picture(kind, colour="red", size=(60, 40), **options):
    file = BytesIO()
    Image.new("RGB", size, colour).save(file, kind, **options)
    return file.getvalue()


def fake_image(path):
    """The average colour as a direction: red, green, blue."""
    vector = np.zeros(768, dtype=np.float32)
    vector[:3] = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32).mean(axis=(0, 1))
    return vector / np.linalg.norm(vector)


def fake_blue_text(text):
    vector = np.zeros(768, dtype=np.float32)
    vector[2] = 1
    return vector


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    monkeypatch.setattr(database, "embed_image", fake_image)
    monkeypatch.setattr(web, "embed_image", fake_image)
    monkeypatch.setattr(web, "embed_text", fake_blue_text)
    connection = database.connect(tmp_path / "bagfinder.db")
    yield connection
    connection.close()


def search(upload, text=""):
    return TestClient(web.app).post("/", data={"text": text, "lost_on": str(date.today())},
                                    files={"photo": ("bag.jpg", upload, "image/jpeg")})


@pytest.mark.parametrize("kind", ["EPS", "TIFF"])
def test_risky_file_types_are_refused_before_they_are_decoded(monkeypatch, kind):
    # Opening an EPS file can start another program (Ghostscript), so it must never get that far.
    monkeypatch.setattr(database, "load_image", lambda file: pytest.fail("the file was decoded"))
    with pytest.raises(ValueError, match="not a photo we can open"):
        database.open_upload(picture(kind))


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP", "HEIF"])
def test_normal_photo_types_still_work(kind):
    assert database.open_upload(picture(kind)).size == (60, 40)


def test_sideways_iphone_photo_can_be_searched(db):
    exif = Image.Exif()
    exif[0x0112] = 6
    assert search(picture("HEIF", exif=exif)).status_code == 200


def test_huge_search_photo_is_refused(db, monkeypatch):
    monkeypatch.setattr(web, "MAX_FILE_SIZE", 100)
    answer = search(picture("JPEG"))
    assert answer.status_code == 400 and "larger than 20 MB" in answer.text


def test_photo_and_text_both_count(db, tmp_path):
    """Red photo + the text "blue": the purple bag wins only if both are used."""
    bags = {colour: database.add_bag(db, {"station": "Köln Hbf"}, [picture("PNG", colour)], tmp_path / "photos")
            for colour in ("red", "blue", "magenta")}
    first = search(picture("PNG", "red"), "blau").text.split("<br>Bag ")[1]
    assert int(first.split(",")[0]) == bags["magenta"]
