"""Make "according to N sources" agree with the citations (C-022).

Gemini words claims from weak sources carefully ("According to one source,
..."), but it chooses the count words itself and sometimes gets them wrong:

    "According to one source, the tower was built in 1887-1889. [1][2][3]"

The citation numbers are checked by code; the count in the words was not.
This module rewrites the count to match the real number of cited sources:

    match_source_count("According to some sources, X.", 1) -> "According to one source, X."
    match_source_count("According to one source, X.", 3)   -> "According to three sources, X."

It also drops a reliability word Gemini puts there ("According to low
reliability sources, ... [1]...[9]"): the cited sources often have mixed
ratings, and each source's rating is shown in the source list anyway.

    match_source_count("According to low reliability sources, X.", 9) -> "According to nine sources, X."

Only the count changes; the rest of the sentence is left as Gemini wrote it.
"""
import re

_NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]

# "according to" [the] [count word] [other] [low/medium/high reliability] "source(s)".
# "According to another source" is kept for a single source: natural for a contrasting one.
_SOURCE_COUNT = re.compile(
    r"\b(?P<lead>according to) (?:the )?"
    r"(?:(?P<count>one|a single|another|some|several|other|multiple|many|various|a few|"
    r"two|three|four|five|six|seven|eight|nine|ten|\d+) )?"
    r"(?:other )?"
    r"(?P<rating>(?:low|medium|high)[- ]reliability )?"
    r"sources?\b",
    re.IGNORECASE,
)


def count_words(n: int) -> str:
    """'one source', 'two sources', '12 sources'."""
    word = _NUMBER_WORDS[n] if 0 <= n < len(_NUMBER_WORDS) else str(n)
    return f"{word} source" if n == 1 else f"{word} sources"


def match_source_count(text: str, sources: int) -> str:
    """Rewrite "according to <count> source(s)" so the count is `sources`."""
    if sources < 1:
        return text

    def fix(match: re.Match) -> str:
        count = (match.group("count") or "").lower()
        if sources == 1 and count in ("one", "a single", "another") and not match.group("rating"):
            return match.group(0)                      # already right
        return f"{match.group('lead')} {count_words(sources)}"

    return _SOURCE_COUNT.sub(fix, text)
