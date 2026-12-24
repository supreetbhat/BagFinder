"""Checks for step 3: what rank_bags must do.

These use tiny embeddings with 2 numbers instead of 768, so you can follow the
maths by hand. The search is [1, 0], so a photo's score is simply its first number.
"""

import numpy as np
import pytest

from bagfinder.search import rank_bags

SEARCH = np.array([1.0, 0.0])


def photo(score):
    """A photo with length 1 that gets exactly this score."""
    return [score, np.sqrt(1 - score**2)]


def test_best_photo_wins_not_the_average():
    photos = np.array([photo(s) for s in (0.91, 0.40, 0.35, 0.60, 0.60, 0.60)])
    result = rank_bags(SEARCH, photos, ["A", "A", "A", "B", "B", "B"])
    assert [bag for bag, score in result] == ["A", "B"]
    assert [score for bag, score in result] == pytest.approx([0.91, 0.60])


def test_each_bag_appears_once_even_if_its_photos_are_mixed_up():
    photos = np.array([photo(s) for s in (0.7, 0.9, 0.8, 0.6)])
    result = rank_bags(SEARCH, photos, ["A", "B", "A", "B"])
    assert [bag for bag, score in result] == ["B", "A"]


def test_shows_at_most_five_bags_best_first():
    photos = np.array([photo(s) for s in (0.1, 0.7, 0.3, 0.6, 0.2, 0.5, 0.4)])
    result = rank_bags(SEARCH, photos, list("ABCDEFG"))
    assert [bag for bag, score in result] == ["B", "D", "F", "G", "C"]


def test_one_bag_with_many_photos_does_not_push_out_others():
    photos = np.array([photo(s) for s in (0.9, 0.89, 0.88, 0.87, 0.86, 0.5)])
    result = rank_bags(SEARCH, photos, ["A", "A", "A", "A", "A", "B"])
    assert [bag for bag, score in result] == ["A", "B"]


def test_no_bags_in_the_system_gives_an_empty_result():
    assert rank_bags(SEARCH, np.empty((0, 2)), []) == []


def test_negative_scores_still_rank():
    photos = np.array([photo(s) for s in (-0.5, -0.2)])
    result = rank_bags(SEARCH, photos, ["A", "B"])
    assert [bag for bag, score in result] == ["B", "A"]


def test_equal_scores_show_both_bags():
    photos = np.array([photo(0.8), photo(0.8)])
    result = rank_bags(SEARCH, photos, ["A", "B"])
    assert {bag for bag, score in result} == {"A", "B"}


def test_photos_and_bag_ids_of_different_length_are_refused():
    """Otherwise the last photo would silently be ignored."""
    photos = np.array([photo(0.5), photo(0.9)])
    with pytest.raises(ValueError):
        rank_bags(SEARCH, photos, ["A"])
