"""Checks for step 1. Read these first: they say what embed_image must do."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from bagfinder.embed import embed_image


@pytest.fixture
def photo(tmp_path):
    def make(name, colour):
        image = Image.new("RGB", (400, 400), "white")
        ImageDraw.Draw(image).rounded_rectangle((100, 60, 300, 360), 40, fill=colour)
        path = tmp_path / name
        image.save(path)
        return path

    return make


def test_returns_768_numbers(photo):
    assert embed_image(photo("a.png", "black")).shape == (768,)


def test_length_is_one(photo):
    vector = embed_image(photo("a.png", "black"))
    assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-4)


def test_similar_photo_scores_higher_than_different_photo(photo):
    black = embed_image(photo("black.png", "black"))
    dark_grey = embed_image(photo("grey.png", "#222222"))
    red = embed_image(photo("red.png", "red"))
    assert black @ dark_grey > black @ red
