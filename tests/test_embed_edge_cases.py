"""Unusual photos that will really happen at a station."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, UnidentifiedImageError

from bagfinder.embed import embed_image, load_image


def bag(mode="RGB", background="white"):
    image = Image.new(mode, (400, 300), background)
    ImageDraw.Draw(image).rectangle((50, 50, 150, 250), fill="black")
    return image


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        embed_image(tmp_path / "missing.jpg")


def test_file_that_is_not_a_photo_is_reported(tmp_path):
    path = tmp_path / "notes.jpg"
    path.write_text("hello")
    with pytest.raises(UnidentifiedImageError):
        embed_image(path)


def test_half_uploaded_photo_is_reported(tmp_path):
    path = tmp_path / "half.jpg"
    bag().save(path)
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    with pytest.raises(OSError):
        embed_image(path)


def test_sideways_phone_photo_is_turned_upright(tmp_path):
    path = tmp_path / "phone.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # the phone's note: "turn me by 90 degrees"
    bag().save(path, exif=exif)
    assert load_image(path).size == (300, 400)


def test_transparent_background_does_not_hide_a_black_bag(tmp_path):
    path = tmp_path / "cutout.png"
    bag("RGBA", (0, 0, 0, 0)).save(path)
    pixels = np.asarray(load_image(path))
    assert pixels.max() > 200, "bag and background are both black"


@pytest.mark.parametrize("name, image", [
    ("iphone.heic", bag()),
    ("black_and_white.png", bag().convert("L")),
    ("tiny.png", Image.new("RGB", (1, 1), "black")),
    ("very_wide.png", Image.new("RGB", (4000, 20), "black")),
])
def test_unusual_but_valid_photos_work(tmp_path, name, image):
    path = tmp_path / name
    image.save(path)
    vector = embed_image(path)
    assert vector.shape == (768,)
    assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-4)


def test_transparent_palette_png_does_not_hide_a_black_bag(tmp_path):
    """Some apps save PNGs with a small colour list, where one entry means 'transparent'."""
    path = tmp_path / "palette.png"
    image = Image.new("P", (400, 300), 0)
    image.putpalette([0, 0, 0, 0, 0, 0])  # entries 0 and 1 are both black
    ImageDraw.Draw(image).rectangle((50, 50, 150, 250), fill=1)
    image.save(path, transparency=0)
    pixels = np.asarray(load_image(path))
    assert pixels[0, 0].tolist() == [255, 255, 255]
    assert pixels[100, 100].tolist() == [0, 0, 0]
