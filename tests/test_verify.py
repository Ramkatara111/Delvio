"""Tests for research_agent.report.verify (the free number check, D-040)."""
from research_agent.report.synthesis import KeyPoint
from research_agent.report.verify import (
    check_point,
    note_numbers,
    numbers_in,
    unverified_numbers,
)


def test_numbers_are_found_and_normalised() -> None:
    text = "Founded July 2023; 671B parameters, 128,000 tokens, $5.58 million, 97.3% on MATH-500."
    assert numbers_in(text) == {"2023", "671", "128000", "5.58", "97.3", "500"}


def test_small_whole_numbers_and_names_are_ignored() -> None:
    # "V3", "R1", "6 models", "GPT-4o" would give false alarms ("six" vs "6").
    assert numbers_in("V3 and R1 come in 6 sizes, unlike GPT-4o") == set()
    assert numbers_in("Python 3.14 and version 2.0") == {"3.14", "2"}


def test_trailing_zeros_do_not_matter() -> None:
    assert numbers_in("costs 5.60 dollars") == {"5.6"}
    assert unverified_numbers("costs 5.60 dollars", "about 5.6 dollars") == []


def test_thousands_written_differently_still_match() -> None:
    assert unverified_numbers("a context of 128,000 tokens", "a 128K context window") == []
    assert unverified_numbers("a 128K context", "a context of 128,000 tokens") == []
    assert {"2788", "2788000"} <= note_numbers("2,788,000 GPU hours")


def test_missing_numbers_are_reported_sorted() -> None:
    notes = "DeepSeek was founded in July 2023 and has about 270 researchers."
    assert unverified_numbers("Founded in 2022 with 270 researchers and 1500 GPUs", notes) == ["1500", "2022"]


def test_number_inside_a_longer_number_does_not_count() -> None:
    # "202" must not match the "2023" in the notes.
    assert unverified_numbers("It has 202 employees", "founded in 2023") == ["202"]


def test_check_point_uses_all_cited_sources() -> None:
    point = KeyPoint("Released in 2025 for $294K.", [1, 2])
    check_point(point, {1: ["Released in January 2025."], 2: ["The RL stage cost $294K."], 3: ["2026"]})
    assert point.unverified == []
    point = KeyPoint("Released in 2026.", [1, 2])
    check_point(point, {1: ["Released in January 2025."], 3: ["2026"]})
    assert point.unverified == ["2026"]
