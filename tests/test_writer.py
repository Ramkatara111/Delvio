"""Tests for research_agent.report.writer (the Markdown report).

Reuses the small research run and fake LLM from test_synthesis.py:
question 1 uses sources a=1 (high), b=2 (low), c=3 (medium); question 2
uses a=1 and d=4 (low); question 3 found nothing.
"""
import json

from research_agent.agent.researcher import Source
from research_agent.llm import LLMError
from research_agent.report.synthesis import KeyPoint, QuestionSynthesis
from research_agent.report.writer import (
    OVERVIEW_SYSTEM_INSTRUCTION,
    Report,
    build_overview_prompt,
    escape_markdown,
    render_markdown,
    report_numbering,
    shorten,
    source_line,
    write_report,
)
from tests.test_synthesis import FakeLLM, contradiction, make_run, points


def overview(*sentences: tuple[str, list[int]], open_questions: list[str] | None = None) -> dict:
    return {"summary": [{"text": t, "source_ids": ids} for t, ids in sentences],
            "open_questions": open_questions or []}


Q1 = points(("DeepSeek was founded in 2023 by Liang Wenfeng.", [1, 2]),
            ("It is funded by the hedge fund High-Flyer.", [3]))
Q2 = points(("R1 was released in January 2025.", [1]),
            ("According to some sources, R1 cost $5.6M to train.", [4]),
            contradictions=[contradiction("R1 training cost", ("$5.6M", [4]), ("$294K", [1]))])


def build(*replies: object) -> tuple:
    llm, sleeps, messages = FakeLLM(*replies), [], []
    # One section at a time: the scripted replies must go to the sections in order.
    report = write_report(make_run(), llm=llm, progress=messages.append,
                          retry_wait=30, sleep=sleeps.append, at_once=1)
    return report, llm, sleeps, messages


# --- Building the report -----------------------------------------------------------------

def test_one_call_per_question_with_notes_plus_one_for_the_summary() -> None:
    report, llm, sleeps, messages = build(
        Q1, Q2, overview(("DeepSeek is a Chinese AI lab founded in 2023.", [1, 2]),
                         open_questions=["Who else founded it?", "  "]))
    assert len(llm.calls) == 3                      # q1, q2, summary (q3 has no notes)
    assert llm.calls[2]["system"] == OVERVIEW_SYSTEM_INSTRUCTION
    assert [p.text for p in report.summary] == ["DeepSeek is a Chinese AI lab founded in 2023."]
    assert report.open_questions == ["Who else founded it?"]
    assert sleeps == []                             # nothing failed, nothing to retry
    assert messages[-2] == "writing the summary"
    assert messages[-1].startswith("number check: ")


def test_summary_may_only_cite_sources_used_by_key_points() -> None:
    # Source 2 is cited by a key point; 99 does not exist. A sentence with no valid source is dropped.
    report, *_ = build(Q1, Q2, overview(("Founded in 2023.", [2, 99]), ("Made up.", [99])))
    assert [(p.text, p.source_ids) for p in report.summary] == [("Founded in 2023.", [2])]
    assert any("dropped point" in p for p in report.problems)


def test_failed_section_is_retried_once_after_a_wait() -> None:
    report, llm, sleeps, messages = build(LLMError("busy"), Q2, Q1, overview(("Founded 2023.", [1])))
    assert sleeps == [30]
    assert [p.text for p in report.sections[0].key_points][0].startswith("DeepSeek was founded")
    assert report.sections[0].problems == []
    assert "1 section(s) failed; retrying in 30 s" in messages


def test_section_failing_twice_says_so_in_the_report() -> None:
    report, *_ = build(LLMError("busy"), Q2, LLMError("still busy"), overview(("R1 in 2025.", [1])))
    markdown = render_markdown(report)
    assert "*This section could not be written: the AI model was unavailable.*" in markdown


def test_failed_summary_is_retried_once_after_a_wait() -> None:
    report, llm, sleeps, messages = build(Q1, Q2, LLMError("busy"), overview(("Founded 2023.", [1])))
    assert sleeps == [30]
    assert [p.text for p in report.summary] == ["Founded 2023."]
    assert report.problems == []
    assert "summary failed; retrying in 30 s" in messages


def test_failed_summary_still_gives_a_report() -> None:
    report, *_ = build(Q1, Q2, LLMError("busy"), LLMError("still busy"))
    assert report.summary == []
    assert "summary failed: still busy" in report.problems
    assert "*No summary could be written for this report.*" in render_markdown(report)


def test_overview_prompt_marks_uncertain_points_and_contradictions() -> None:
    report, *_ = build(Q1, Q2, overview(("x", [1])))
    prompt = build_overview_prompt(report.topic, report.sections, 5, 5)
    assert "- DeepSeek was founded in 2023 by Liang Wenfeng. [1][2]" in prompt
    assert "R1 cost $5.6M to train. (uncertain: only low-reliability sources) [4]" in prompt
    assert "Sources disagree on R1 training cost: $5.6M [4] vs $294K [1]" in prompt
    assert "Question 3: Nothing found?\n  (no key points found)" in prompt


# --- Markdown ---------------------------------------------------------------------------

def test_markdown_has_all_parts_in_order() -> None:
    report, *_ = build(Q1, Q2, overview(("DeepSeek is funded by High-Flyer.", [3]),
                                        open_questions=["What did R1 really cost?"]))
    md = render_markdown(report)
    parts = ["# DeepSeek", "## Summary", "## 1. Who founded DeepSeek?",
             "## 2. What models did it release?", "## 3. Nothing found?",
             "## Open questions", "## Sources"]
    positions = [md.index(part) for part in parts]
    assert positions == sorted(positions)
    assert "*The research found no usable sources for this question.*" in md


def test_sources_are_renumbered_in_order_of_first_citation() -> None:
    report, *_ = build(Q1, Q2, overview(("DeepSeek is funded by High-Flyer.", [3])))
    # first cited: 3 (summary), then 1, 2 (q1), then 4 (q2)
    assert report_numbering(report) == {3: 1, 1: 2, 2: 3, 4: 4}
    md = render_markdown(report)
    assert "DeepSeek is funded by High-Flyer. [[1]](#source-1)" in md
    assert "- DeepSeek was founded in 2023 by Liang Wenfeng. [[2]](#source-2)[[3]](#source-3)" in md
    sources = md[md.index("## Sources"):]
    assert sources.splitlines()[2].startswith('1. <a id="source-1"></a>[Title c.com](<https://c.com>) — c.com')
    assert '4. <a id="source-4"></a>[Title d.com](<https://d.com>)' in sources


def test_uncited_sources_are_not_listed() -> None:
    q1 = points(("Founded in 2023.", [1]))           # sources 2 and 3 are never cited
    report, *_ = build(q1, points(("R1 in 2025.", [1])), overview(("Founded 2023.", [1])))
    md = render_markdown(report)
    assert "<https://b.com>" not in md and "<https://c.com>" not in md
    assert "1 sources" in md


def test_weak_points_and_contradictions_are_marked() -> None:
    report, *_ = build(Q1, Q2, overview(("x", [1])))
    md = render_markdown(report)
    assert "R1 cost $5.6M to train. [[4]](#source-4) *(uncertain: only low-reliability sources)*" in md
    assert "> ⚠️ **Sources disagree: R1 training cost**" in md
    assert "> - $5.6M [[4]](#source-4) *(uncertain: only low-reliability sources)*" in md
    assert "> - $294K [[1]](#source-1)" in md         # the summary cites run source 1 first


def test_source_line_shows_type_reliability_and_dates() -> None:
    source = Source(id=7, url="https://arxiv.org/pdf/1.pdf", title="  The  R1 paper ", kind="pdf",
                    published_date="2025-01-22", fetched_at="2026-12-17T10:00:00+00:00",
                    questions=[1], notes_count=3, source_type="academic", reliability="high")
    assert source_line(source) == ("[The R1 paper](<https://arxiv.org/pdf/1.pdf>) — arxiv.org "
                                   "(academic, reliability high, PDF, published 2025-01-22, read 2026-12-17)")


def test_source_line_escapes_brackets_and_shows_a_clean_website() -> None:
    source = Source(id=1, url="https://git@github.com/x/y", title="[Draft] Notes", kind="html",
                    published_date=None, fetched_at="", questions=[1], notes_count=1)
    assert source_line(source).startswith("[\\[Draft\\] Notes](<https://git@github.com/x/y>) — github.com ")
    source.url = "https://www.reuters.com/a"
    assert " — reuters.com (" in source_line(source)


def test_render_works_on_a_hand_made_report() -> None:
    report = Report(topic="T", researched_at="2026-12-17T10:00:00+00:00",
                    summary=[KeyPoint("S.", [5])],
                    sections=[QuestionSynthesis(question="Q?", key_points=[KeyPoint("P.", [5])])],
                    open_questions=[], sources=[Source(5, "https://x.com", "X", "html", None, "", [1], 1)])
    md = render_markdown(report)
    assert "researched 2026-12-17 · 1 sources" in md
    assert "## Open questions" not in md               # left out when empty
    assert md.endswith('1. <a id="source-1"></a>[X](<https://x.com>) — x.com (not rated)\n')


def test_long_titles_are_shortened_at_a_word() -> None:
    assert shorten("short title", 100) == "short title"
    assert shorten("GitHub - deepseek tracker: news, releases and rumours", 30) == "GitHub - deepseek tracker..."


def test_every_citation_link_has_a_matching_source_anchor() -> None:
    # A citation that points nowhere would be a broken link in the report.
    import re
    report, *_ = build(Q1, Q2, overview(("DeepSeek is funded by High-Flyer.", [3, 1])))
    md = render_markdown(report)
    links = set(re.findall(r"\]\(#(source-\d+)\)", md))
    anchors = re.findall(r'<a id="(source-\d+)"></a>', md)
    assert links == set(anchors)                   # every link has a target, every source is cited
    assert len(anchors) == len(set(anchors)) == 4  # no anchor twice


# --- Saving (D-039) ---------------------------------------------------------------------

def test_report_is_saved_with_the_run_files_name(tmp_path) -> None:
    from research_agent.report.writer import save_report
    path = save_report("# Report\n", "DeepSeek", folder=tmp_path / "reports",
                       name="20261217-180909_tell-me-everything-about-deepseek")
    assert path == tmp_path / "reports" / "20261217-180909_tell-me-everything-about-deepseek.md"
    assert path.read_text(encoding="utf-8") == "# Report\n"


def test_report_without_a_name_gets_time_and_topic(tmp_path) -> None:
    import re
    from research_agent.report.writer import save_report
    path = save_report("x", "What's new in Python 3.14?", folder=tmp_path)
    assert re.fullmatch(r"\d{8}-\d{6}_what-s-new-in-python-3-14\.md", path.name)


def test_existing_report_is_never_overwritten(tmp_path) -> None:
    from research_agent.report.writer import save_report
    first = save_report("first", "T", folder=tmp_path, name="run")
    second = save_report("second", "T", folder=tmp_path, name="run")
    third = save_report("third", "T", folder=tmp_path, name="run")
    assert [p.name for p in (first, second, third)] == ["run.md", "run-2.md", "run-3.md"]
    assert first.read_text(encoding="utf-8") == "first"


def test_report_keeps_every_character(tmp_path) -> None:
    from research_agent.report.writer import save_report
    text = "⚠️ Sources disagree · 深度求索 · “quotes” — ok\n"
    assert save_report(text, "T", folder=tmp_path, name="u").read_text(encoding="utf-8") == text


def test_no_retry_waits_when_the_quota_is_used_up() -> None:
    # C-016: the quota resets in hours, so waiting 30 s can't help.
    llm = FakeLLM(Q1, LLMError("quota used up"), LLMError("quota used up"))
    llm.quota_gone = True
    sleeps, messages = [], []
    report = write_report(make_run(), llm=llm, progress=messages.append, retry_wait=30, sleep=sleeps.append,
                          at_once=1)
    assert sleeps == []
    assert len(llm.calls) == 3                       # q1, q2, summary - no retries
    assert "1 section(s) failed; not retrying: Gemini's free quota is used up" in messages
    assert "summary failed; not retrying: Gemini's free quota is used up" in messages
    assert report.summary == []


# --- The number check in the report (D-040) ------------------------------------------------

def test_report_marks_facts_whose_numbers_are_not_in_their_sources() -> None:
    # The notes of source 1 say "founded in 2023"; nobody says 2022 or 270.
    q1 = points(("DeepSeek was founded in 2023 by Liang Wenfeng.", [1]),
                ("It was founded in 2022 with 270 staff.", [1, 3]))
    report, *_ = build(q1, points(("R1 was released in January 2025.", [1])),
                       overview(("Founded in 2023.", [1])))
    md = render_markdown(report)
    assert "- DeepSeek was founded in 2023 by Liang Wenfeng. [[1]](#source-1)\n" in md
    assert "*(check: 270, 2022 not found in the cited sources)*" in md
    assert (report.facts_with_numbers, report.facts_unverified) == (4, 1)
    assert "*Number check: 4 facts contain numbers; 1 have a number" in md


def test_number_check_uses_only_the_cited_sources() -> None:
    # "2025" is in source 1's notes (question 2) but this fact cites only source 3.
    report, *_ = build(points(("High-Flyer funded it in 2025.", [3])), points(("R1 in 2025.", [1])),
                       overview(("x", [1])))
    assert report.sections[0].key_points[0].unverified == ["2025"]
    assert report.sections[1].key_points[0].unverified == []


def test_contradiction_versions_and_summary_are_checked_too() -> None:
    report, *_ = build(Q1, Q2, overview(("R1 cost $9.9M to train.", [4])))
    assert report.summary[0].unverified == ["9.9"]
    claims = report.sections[1].contradictions[0].claims
    assert [c.unverified for c in claims] == [[], ["294"]]   # source 1 never says $294K


# --- Escaping web and AI text (C-021) -----------------------------------------------------

def test_escape_markdown_shows_special_characters_as_written() -> None:
    assert escape_markdown("an __annotate__ attribute") == r"an \_\_annotate\_\_ attribute"
    assert escape_markdown("2 * 3 < 7 [x] `t` ~x~ a\\b") == r"2 \* 3 \< 7 \[x\] \`t\` \~x\~ a\\b"
    # Ordinary punctuation stays readable in the file.
    assert escape_markdown("High-Flyer's $5.6M (2025): 97.3%!") == "High-Flyer's $5.6M (2025): 97.3%!"


def test_report_text_is_escaped_but_its_own_formatting_is_not() -> None:
    q1 = points(("Functions get an __annotate__ attribute.", [1]), ("<script>x</script> is text.", [2]))
    q2 = points(("R1 is *fast*.", [1]), contradictions=[contradiction("cost_estimate", ("$5.6M", [4]), ("$294K", [1]))])
    report, *_ = build(q1, q2, overview(("Uses __init__.py files.", [1]), open_questions=["Is `x` real?"]))
    md = render_markdown(report)
    assert r"- Functions get an \_\_annotate\_\_ attribute. [[1]](#source-" in md
    assert r"\<script\>x\</script\> is text." in md
    assert r"R1 is \*fast\*." in md
    assert r"Uses \_\_init\_\_.py files." in md
    assert r"**Sources disagree: cost\_estimate**" in md
    assert r"- Is \`x\` real?" in md
    assert '<a id="source-1"></a>' in md     # the agent's own HTML anchor is kept


def test_source_titles_are_escaped() -> None:
    from research_agent.agent.researcher import Source
    source = Source(id=1, url="https://a.com/x", title="The __init__ file [guide] <b>", fetched_at="",
                    kind="html", published_date="", questions=[], notes_count=1)
    line = source_line(source)
    assert line.startswith(r"[The \_\_init\_\_ file \[guide\] \<b\>](<https://a.com/x>)")


# --- Sections at the same time (D-088) -----------------------------------------------------

def test_sections_are_written_at_the_same_time_and_kept_in_order() -> None:
    import threading
    import time
    from research_agent.llm import LLMResponse

    class ByQuestionLLM:
        """Answers by which question the prompt is about; question 1 is the slowest."""
        def __init__(self) -> None:
            self.active = self.most_at_once = 0
            self.lock = threading.Lock()

        def out_of_quota(self) -> bool:
            return False

        def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
            with self.lock:
                self.active += 1
                self.most_at_once = max(self.most_at_once, self.active)
            first = "Who founded DeepSeek?" in prompt
            time.sleep(0.3 if first else 0.05)
            with self.lock:
                self.active -= 1
            if "summary" in str(kwargs.get("response_schema", "")).lower() or "Overview" in str(kwargs.get("response_schema", "")):
                reply = overview(("DeepSeek is a Chinese AI lab.", [1]))
            else:
                reply = Q1 if first else Q2
            return LLMResponse(text=json.dumps(reply), model="fake", prompt_tokens=1, reply_tokens=1,
                               seconds=0.1, attempts=1, failures=[])

    llm = ByQuestionLLM()
    report = write_report(make_run(), llm=llm, at_once=3, sleep=lambda s: None)
    assert llm.most_at_once >= 2                                   # sections overlapped
    assert report.sections[0].key_points[0].text.startswith("DeepSeek was founded")   # still first
    assert report.sections[1].key_points[0].text.startswith("R1 was released")
