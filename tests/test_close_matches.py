"""Bags far below the best score are not shown."""

from datetime import date

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from bagfinder import database, web
from bagfinder.search import close_matches


@pytest.mark.parametrize("ranked, kept", [
    ([], []),  # no bags in the system
    ([("a", 0.9)], ["a"]),  # a single bag is always its own best
    ([("a", 0.93), ("b", 0.77), ("c", 0.65)], ["a"]),  # one clear match
    ([("a", 0.93), ("b", 0.90), ("c", 0.65)], ["a", "b"]),  # two that look alike
    ([("a", 0.9), ("b", 0.9)], ["a", "b"]),  # equal scores
    ([("a", 0.75), ("b", 0.5)], ["a"]),
    ([("a", -0.05), ("b", -0.1), ("c", -0.5)], ["a", "b"]),  # text scores can be negative
])
def test_only_bags_close_to_the_best_are_kept(ranked, kept):
    assert [bag for bag, _ in close_matches(ranked, gap=0.1)] == kept


def test_exactly_on_the_limit_is_still_shown():
    assert len(close_matches([("a", 0.75), ("b", 0.5)], gap=0.25)) == 2


@pytest.mark.parametrize("text, photo, shown", [("koffer", False, 1), ("", True, 2), ("koffer", True, 3)])
def test_each_kind_of_search_uses_its_own_limit(tmp_path, monkeypatch, text, photo, shown):
    """Four bags score 1.00, 0.92, 0.85 and 0.50: the limits 0.05, 0.10 and 0.20 keep 1, 2 and 3 of them."""
    monkeypatch.setenv("BAGFINDER_DATA", str(tmp_path))
    vectors = np.zeros((4, 768), dtype=np.float32)
    vectors[:, 0] = [1.0, 0.92, 0.85, 0.5]
    search = np.zeros(768, dtype=np.float32)
    search[0] = 1
    monkeypatch.setattr(web, "search_vector", lambda photo, text: search)
    monkeypatch.setattr(database, "photos_to_search", lambda db, day: (vectors, [1, 2, 3, 4]))
    monkeypatch.setattr(database, "bag_details", lambda db, bag: {"id": bag, "station": "Köln Hbf", "found_on": "x", "file": "x"})
    Image.new("RGB", (9, 9)).save(tmp_path / "p.png")
    files = {"photo": ("p.png", (tmp_path / "p.png").read_bytes()) if photo else ("", b"")}
    page = TestClient(web.app).post("/", data={"text": text, "lost_on": str(date.today())}, files=files).text
    assert page.count("<br>Bag ") == shown
