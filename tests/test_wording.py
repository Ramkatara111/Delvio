"""Tests for research_agent.report.wording: source counts in words match the citations (C-022)."""
from research_agent.report.wording import match_source_count


def test_the_count_follows_the_citations() -> None:
    # The real sentences from the live checks of 2026-12-18.
    assert match_source_count("According to one source, it was built in 1887. ", 3) == \
        "According to three sources, it was built in 1887. "
    assert match_source_count("According to some sources, the highest cost was X.", 1) == \
        "According to one source, the highest cost was X."
    assert match_source_count("according to several other sources, Y.", 2) == "according to two sources, Y."


def test_right_or_natural_wording_is_kept() -> None:
    for text in ("According to one source, X.", "According to another source, X.", "According to a single source, X."):
        assert match_source_count(text, 1) == text
    assert match_source_count("According to two sources, X.", 2) == "According to two sources, X."


def test_other_text_is_left_alone() -> None:
    assert match_source_count("Sources say little. Open source code exists.", 3) == \
        "Sources say little. Open source code exists."
    assert match_source_count("According to the report, X.", 2) == "According to the report, X."
    assert match_source_count("According to 15 sources, X.", 12) == "According to 12 sources, X."


def test_a_reliability_word_is_replaced_by_the_true_count() -> None:
    # Live check 2026-12-18: nine sources with mixed ratings, called "low reliability sources".
    assert match_source_count("According to low reliability sources, it was built in 1887.", 9) == \
        "According to nine sources, it was built in 1887."
    assert match_source_count("According to medium-reliability sources, X.", 1) == "According to one source, X."
    assert match_source_count("According to the sources, X.", 2) == "According to two sources, X."
