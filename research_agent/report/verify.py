"""Check that the sources a fact cites really contain its numbers (D-040).

The code already guarantees that every fact cites a source used for its
question (D-035). That does not prove the source SAYS it. Checking meaning
would need another LLM call; numbers can be checked for free, and invented
or mixed-up numbers (years, amounts, percentages, sizes) are the most
harmful mistakes in a report.

The rule: every number in a fact must appear in the notes taken from at
least one of the sources it cites. A number that is not found is recorded
in `KeyPoint.unverified`, and the report marks the fact for the reader to
check. Nothing is deleted: the check can miss a number written differently
(e.g. "six" in the notes, "6" in the fact).

    numbers_in("Founded in July 2023 with 671B parameters")  -> {"2023", "671"}
"""
import re

from research_agent.agent.researcher import ResearchResult
from research_agent.report.synthesis import KeyPoint, QuestionSynthesis

# A number: digits, optionally with thousands commas and a decimal part,
# e.g. 2023, 128,000, 5.58. An optional k/K right after it means thousands.
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?([kK]\b)?")

# Numbers below this (without decimals) are ignored: "V3", "R1", "6 models"
# vs "six models" would give too many false alarms, and they matter less.
MIN_CHECKED_NUMBER = 10


def _normalise(whole: str, decimals: str | None) -> str:
    """'128,000' -> '128000', '5.60' -> '5.6', '3.0' -> '3'."""
    text = whole.replace(",", "") + (decimals or "")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def numbers_in(text: str) -> set[str]:
    """The numbers in a fact that should be checked, normalised."""
    found = set()
    for whole, decimals, k in _NUMBER.findall(text):
        value = _normalise(whole, decimals)
        if decimals or float(value) >= MIN_CHECKED_NUMBER:
            found.add(value)
    return found


def note_numbers(text: str) -> set[str]:
    """Every number in the notes, in all the forms a fact might use.

    "128K" also counts as 128000, and 128000 also as 128, so a fact saying
    "128,000 tokens" matches notes saying "128K" and the other way round.
    """
    found = set()
    for whole, decimals, k in _NUMBER.findall(text):
        value = _normalise(whole, decimals)
        found.add(value)
        number = float(value)
        if k:
            found.add(_normalise(str(round(number * 1000, 6)), None))
        if not decimals and number >= 1000 and number % 1000 == 0:
            found.add(str(int(number // 1000)))
    return found


def unverified_numbers(text: str, notes_text: str) -> list[str]:
    """The numbers in `text` that do not appear in `notes_text`, sorted."""
    available = note_numbers(notes_text)
    return sorted(numbers_in(text) - available, key=float)


def notes_by_source(run: ResearchResult) -> dict[int, list[str]]:
    """Source id -> every note taken from that source (over all questions)."""
    result: dict[int, list[str]] = {}
    for findings in run.findings:
        for page in findings.pages:
            result.setdefault(run.source_id(page.url), []).extend(page.notes)
    return result


def check_point(point: KeyPoint, notes: dict[int, list[str]]) -> None:
    """Fill in `point.unverified` from the notes of the sources it cites."""
    cited_notes = " ".join(note for sid in point.source_ids for note in notes.get(sid, []))
    point.unverified = unverified_numbers(point.text, cited_notes)


def verify_sections(
    sections: list[QuestionSynthesis], summary: list[KeyPoint], run: ResearchResult
) -> tuple[int, int]:
    """Check every key point, contradiction version and summary sentence.

    Returns (facts with numbers, facts with a number not found).
    """
    notes = notes_by_source(run)
    points = list(summary)
    for section in sections:
        points += section.key_points
        for contradiction in section.contradictions:
            points += contradiction.claims
    with_numbers = flagged = 0
    for point in points:
        check_point(point, notes)
        with_numbers += bool(numbers_in(point.text))
        flagged += bool(point.unverified)
    return with_numbers, flagged
