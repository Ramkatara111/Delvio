"""Tests for research_agent.report.synthesis (combining notes into key points).

A fake LLM returns scripted JSON, so the tests run offline and use no quota.
The important part is the CODE's checks on the LLM's citations.
"""
import json

from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import PageNotes, QuestionFindings, ResearchResult
from research_agent.llm import LLMError, LLMResponse
from research_agent.report.synthesis import (
    SYNTHESIS_SYSTEM_INSTRUCTION,
    build_synthesis_prompt,
    synthesize_question,
    synthesize_run,
)


def page(url: str, reliability: str, *notes: str) -> PageNotes:
    return PageNotes(url=url, title=f"Title {url[-5:]}", kind="html", published_date=None,
                     notes=list(notes), source_type="news", reliability=reliability)


def make_run() -> ResearchResult:
    """Q1 uses a (high), b (low), c (medium); Q2 uses a again and d (low).
    Source numbers: a=1, b=2, c=3, d=4."""
    q1 = QuestionFindings(
        sub_question=SubQuestion(question="Who founded DeepSeek?", search_query="q1"),
        pages=[
            page("https://a.com", "high", "DeepSeek was founded in 2023 by Liang Wenfeng."),
            page("https://b.com", "low", "Liang Wenfeng founded DeepSeek in 2023.", "Kim Benzie co-founded it."),
            page("https://c.com", "medium", "DeepSeek is funded by the hedge fund High-Flyer."),
        ],
    )
    q2 = QuestionFindings(
        sub_question=SubQuestion(question="What models did it release?", search_query="q2"),
        pages=[
            page("https://a.com", "high", "DeepSeek released R1 in January 2025."),
            page("https://d.com", "low", "R1 was trained for $5.6M."),
        ],
    )
    empty = QuestionFindings(sub_question=SubQuestion(question="Nothing found?", search_query="q3"))
    return ResearchResult(topic="DeepSeek", findings=[q1, q2, empty])


class FakeLLM:
    """Returns the scripted replies in order (a dict becomes JSON; an Exception is raised)."""

    def __init__(self, *replies: object) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.quota_gone = False     # what out_of_quota() reports (like LLMClient)

    def out_of_quota(self) -> bool:
        return self.quota_gone

    def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
        self.calls.append({"prompt": prompt, **kwargs})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(text=text, model="fake", prompt_tokens=100, reply_tokens=20,
                           seconds=0.1, attempts=1, failures=[])


def points(*items: tuple[str, list[int]], contradictions: list | None = None) -> dict:
    return {"key_points": [{"text": text, "source_ids": ids} for text, ids in items],
            "contradictions": contradictions or []}


def contradiction(subject: str, *claims: tuple[str, list[int]], explanation: str = "") -> dict:
    return {"subject": subject, "explanation": explanation,
            "claims": [{"text": text, "source_ids": ids} for text, ids in claims]}


# --- The prompt --------------------------------------------------------------------

def test_prompt_numbers_every_note_with_its_source_id() -> None:
    run = make_run()
    by_url = {s.url: s for s in run.sources}
    prompt = build_synthesis_prompt("Who founded DeepSeek?", run.findings[0], by_url, max_points=10)
    assert "[1] Title a.com - news, reliability high" in prompt
    assert "[2] DeepSeek" not in prompt                     # sources listed by title, notes by text
    assert "[2] Liang Wenfeng founded DeepSeek in 2023." in prompt
    assert "[2] Kim Benzie co-founded it." in prompt
    assert "[3] DeepSeek is funded by the hedge fund High-Flyer." in prompt
    assert "at most 10 key points" in prompt


def test_second_question_uses_the_same_number_for_a_reused_page() -> None:
    run = make_run()
    by_url = {s.url: s for s in run.sources}
    prompt = build_synthesis_prompt("What models?", run.findings[1], by_url, max_points=5)
    assert "[1] DeepSeek released R1 in January 2025." in prompt
    assert "[4] R1 was trained for $5.6M." in prompt


# --- Checking the LLM's citations ----------------------------------------------------

def test_duplicate_facts_become_one_point_with_all_sources() -> None:
    llm = FakeLLM(points(("DeepSeek was founded in 2023 by Liang Wenfeng.", [1, 2]),
                         ("It is funded by the hedge fund High-Flyer.", [3])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert [(p.text, p.source_ids, p.weak) for p in result.key_points] == [
        ("DeepSeek was founded in 2023 by Liang Wenfeng.", [1, 2], False),
        ("It is funded by the hedge fund High-Flyer.", [3], False),
    ]
    assert result.problems == []
    call = llm.calls[0]
    assert call["system"] == SYNTHESIS_SYSTEM_INSTRUCTION
    assert call["response_schema"].__name__ == "_LLMSynthesis"


def test_citation_to_a_source_not_used_for_this_question_is_removed() -> None:
    # Source 4 (d.com) exists in the run, but only for question 2.
    llm = FakeLLM(points(("Founded in 2023.", [1, 4, 99])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert result.key_points[0].source_ids == [1]
    assert "removed citation(s) [4, 99]" in result.problems[0]


def test_point_without_any_valid_source_is_dropped() -> None:
    llm = FakeLLM(points(("Made-up fact from outside knowledge.", [7]),
                         ("No sources at all.", []),
                         ("Founded in 2023.", [1])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert [p.text for p in result.key_points] == ["Founded in 2023."]
    assert sum("dropped point" in p for p in result.problems) == 2


def test_point_backed_only_by_low_sources_is_marked_weak() -> None:
    llm = FakeLLM(points(("According to one source, Kim Benzie co-founded DeepSeek.", [2]),
                         ("Founded in 2023.", [1, 2])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert [p.weak for p in result.key_points] == [True, False]


def test_text_is_tidied_and_ids_sorted_without_repeats() -> None:
    llm = FakeLLM(points(("  Founded\n in   2023. ", [3, 1, 1]), ("   ", [1])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert len(result.key_points) == 1
    assert result.key_points[0].text == "Founded in 2023."
    assert result.key_points[0].source_ids == [1, 3]


def test_number_of_points_is_capped() -> None:
    llm = FakeLLM(points(*[(f"Fact {n}.", [1]) for n in range(8)]))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm, max_points=3)
    assert [p.text for p in result.key_points] == ["Fact 0.", "Fact 1.", "Fact 2."]


# --- Failures never stop the report --------------------------------------------------

def test_llm_failure_is_recorded_not_raised() -> None:
    result = synthesize_question(make_run().findings[0], make_run(), llm=FakeLLM(LLMError("busy")))
    assert result.key_points == []
    assert result.problems == ["synthesis failed: busy"]


def test_broken_json_is_recorded_not_raised() -> None:
    result = synthesize_question(make_run().findings[0], make_run(), llm=FakeLLM("not json"))
    assert result.key_points == []
    assert result.problems[0].startswith("synthesis failed:")


def test_question_without_notes_makes_no_llm_call() -> None:
    llm = FakeLLM()
    result = synthesize_question(make_run().findings[2], make_run(), llm=llm)
    assert result.problems == ["no notes to combine"]
    assert llm.calls == []


# --- A whole run ----------------------------------------------------------------------

def test_synthesize_run_one_call_per_question_with_notes() -> None:
    llm = FakeLLM(points(("Founded in 2023 by Liang Wenfeng.", [1, 2])),
                  LLMError("busy"))
    messages: list[str] = []
    result = synthesize_run(make_run(), llm=llm, progress=messages.append)
    assert result.topic == "DeepSeek"
    assert [s.question for s in result.sections] == [
        "Who founded DeepSeek?", "What models did it release?", "Nothing found?"]
    assert len(result.sections[0].key_points) == 1
    assert result.sections[1].problems == ["synthesis failed: busy"]
    assert result.sections[2].problems == ["no notes to combine"]
    assert len(llm.calls) == 2
    assert messages[0] == "[1/3] combining notes: Who founded DeepSeek?"


# --- Contradictions (D-036) ------------------------------------------------------------

def test_contradiction_between_sources_is_kept_with_each_versions_sources() -> None:
    llm = FakeLLM(points(("Founded in 2023 by Liang Wenfeng.", [1, 2]), contradictions=[
        contradiction("Co-founders", ("Liang Wenfeng is the sole founder.", [1, 3]),
                      ("Kim Benzie co-founded DeepSeek.", [2]),
                      explanation="Only one low-reliability profile names a co-founder."),
    ]))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    [found] = result.contradictions
    assert found.subject == "Co-founders"
    assert [(c.text, c.source_ids, c.weak) for c in found.claims] == [
        ("Liang Wenfeng is the sole founder.", [1, 3], False),
        ("Kim Benzie co-founded DeepSeek.", [2], True),        # only a low source says it
    ]
    assert found.explanation == "Only one low-reliability profile names a co-founder."
    assert result.problems == []


def test_no_contradictions_is_normal() -> None:
    result = synthesize_question(make_run().findings[0], make_run(),
                                 llm=FakeLLM(points(("Founded in 2023.", [1]))))
    assert result.contradictions == []


def test_contradiction_with_an_unsourced_version_is_dropped() -> None:
    # Source 4 is not used for question 1, so the second version has no valid source.
    llm = FakeLLM(points(("Founded in 2023.", [1]), contradictions=[
        contradiction("Founding year", ("2023", [1]), ("2022", [4]))]))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert result.contradictions == []
    assert any("dropped contradiction" in p for p in result.problems)


def test_one_source_cannot_contradict_itself() -> None:
    llm = FakeLLM(points(("Founded in 2023.", [1]), contradictions=[
        contradiction("Founding year", ("2023", [2]), ("2022", [2]))]))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert result.contradictions == []


def test_contradiction_needs_two_versions() -> None:
    llm = FakeLLM(points(("Founded in 2023.", [1]), contradictions=[
        contradiction("Founding year", ("2023", [1, 2]))]))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert result.contradictions == []


def test_prompt_rules_say_what_is_not_a_contradiction() -> None:
    assert "rounding or approximation" in SYNTHESIS_SYSTEM_INSTRUCTION
    assert "changed over time" in SYNTHESIS_SYSTEM_INSTRUCTION
    assert '"2015" vs "June 2015"' in SYNTHESIS_SYSTEM_INSTRUCTION
    assert "Never\ninvent one" in SYNTHESIS_SYSTEM_INSTRUCTION
    assert 'MUST be "" - never guess one' in SYNTHESIS_SYSTEM_INSTRUCTION


def test_source_count_in_a_key_point_matches_its_citations() -> None:
    llm = FakeLLM(points(("According to some sources, Kim Benzie co-founded DeepSeek.", [2]),
                         ("According to one source, it was founded in 2023.", [1, 2])))
    result = synthesize_question(make_run().findings[0], make_run(), llm=llm)
    assert [p.text for p in result.key_points] == [
        "According to one source, Kim Benzie co-founded DeepSeek.",
        "According to two sources, it was founded in 2023.",
    ]
