"""Checks for step 5, part 1: the function that gives the accuracy number."""

import pytest

from bagfinder.evaluate import hit_rate

# Each search has a ranked list, exactly as rank_bags returns it.
FOUND_FIRST = [("A", 0.9), ("B", 0.8), ("C", 0.7)]
FOUND_THIRD = [("X", 0.9), ("Y", 0.8), ("A", 0.7)]
NOT_FOUND = [("X", 0.9), ("Y", 0.8), ("Z", 0.7)]


def test_all_found_is_one():
    assert hit_rate([FOUND_FIRST, FOUND_THIRD], ["A", "A"]) == 1.0


def test_none_found_is_zero():
    assert hit_rate([NOT_FOUND], ["A"]) == 0.0


def test_three_of_four_found():
    assert hit_rate([FOUND_FIRST, FOUND_THIRD, NOT_FOUND, FOUND_FIRST], ["A", "A", "A", "B"]) == 0.75


def test_empty_result_list_counts_as_not_found():
    assert hit_rate([[], FOUND_FIRST], ["A", "A"]) == 0.5


def test_no_searches_is_refused():
    """0 of 0 is not an accuracy."""
    with pytest.raises(ValueError):
        hit_rate([], [])


def test_missing_answers_are_refused():
    with pytest.raises(ValueError):
        hit_rate([FOUND_FIRST, NOT_FOUND], ["A"])
