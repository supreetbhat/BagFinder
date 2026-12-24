"""Checks for step 2: what embed_text must do."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from bagfinder.embed import embed_image, embed_text


@pytest.fixture
def pictures(tmp_path):
    result = {}
    for colour in ("black", "red", "blue"):
        image = Image.new("RGB", (400, 400), "white")
        ImageDraw.Draw(image).rounded_rectangle((100, 60, 300, 360), 40, fill=colour)
        path = tmp_path / f"{colour}.png"
        image.save(path)
        result[colour] = embed_image(path)
    return result


def test_returns_768_numbers_with_length_one():
    vector = embed_text("schwarzer Rucksack")
    assert vector.shape == (768,)
    assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-4)


@pytest.mark.parametrize("text, expected", [
    ("ein schwarzes Rechteck", "black"),
    ("ein rotes Rechteck", "red"),
    ("ein blaues Rechteck", "blue"),
])
def test_german_text_finds_the_right_picture(pictures, text, expected):
    vector = embed_text(text)
    best = max(pictures, key=lambda colour: vector @ pictures[colour])
    assert best == expected


def test_capital_letters_make_no_difference():
    assert embed_text("EIN ROTES RECHTECK") @ embed_text("ein rotes rechteck") == pytest.approx(1.0, abs=1e-3)


def test_very_long_text_works():
    assert embed_text("schwarzer Rucksack " * 200).shape == (768,)


@pytest.mark.parametrize("text", ["", "   ", "\n"])
def test_empty_text_is_refused(text):
    with pytest.raises(ValueError, match="Please describe your bag"):
        embed_text(text)


def test_umlauts_work(tmp_path, pictures):
    path = tmp_path / "green.png"
    image = Image.new("RGB", (400, 400), "white")
    ImageDraw.Draw(image).rounded_rectangle((100, 60, 300, 360), 40, fill="green")
    image.save(path)
    pictures["green"] = embed_image(path)
    for text in ("ein grünes Rechteck", "EIN GRÜNES RECHTECK"):
        vector = embed_text(text)
        assert max(pictures, key=lambda colour: vector @ pictures[colour]) == "green"


def test_both_ways_to_store_an_umlaut_give_the_same_result():
    """Some devices store ü as one character, others as u plus two dots."""
    one, two = "gr\u00fcner Rucksack", "gru\u0308ner Rucksack"
    assert embed_text(one) @ embed_text(two) == pytest.approx(1.0, abs=1e-3)


@pytest.mark.parametrize("text, expected", [
    ("a black rectangle", "black"),
    ("a red rectangle", "red"),
    ("A BLUE RECTANGLE", "blue"),
    ("ein red Rechteck", "red"),  # people mix both languages
])
def test_english_and_mixed_text_find_the_right_picture(pictures, text, expected):
    vector = embed_text(text)
    assert max(pictures, key=lambda colour: vector @ pictures[colour]) == expected
