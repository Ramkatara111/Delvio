"""Tests for research_agent.agent.planner.

Offline tests use a fake LLM that returns scripted JSON. The `live` test asks
the real Gemini (a little free quota) and runs only with `pytest -m live`.
"""
import json
from datetime import date

import pytest

from research_agent.agent.planner import (
    PlanError,
    ResearchPlan,
    SYSTEM_INSTRUCTION,
    _LLMPlan,
    make_plan,
)
from research_agent.llm import LLMResponse


class FakeLLM:
    """Pretends to be LLMClient: returns one scripted reply, records the call."""

    def __init__(self, reply_text: str) -> None:
        self.reply_text = reply_text
        self.calls: list[dict] = []

    def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
        self.calls.append({"prompt": prompt, **kwargs})
        return LLMResponse(
            text=self.reply_text, model="fake", prompt_tokens=0, reply_tokens=0,
            seconds=0.0, attempts=1, failures=[],
        )


def plan_json(*pairs: tuple[str, str]) -> str:
    """JSON in the shape the LLM is asked for."""
    return json.dumps({"sub_questions": [{"question": q, "search_query": s} for q, s in pairs]})


GOOD_REPLY = plan_json(
    ("What is DeepSeek and who founded it?", "DeepSeek company founder"),
    ("Which models has DeepSeek released?", "DeepSeek models V3 R1"),
    ("How was DeepSeek-R1 trained?", "DeepSeek R1 training reinforcement learning"),
)


def test_plan_is_built_from_llm_json() -> None:
    plan = make_plan("  DeepSeek  ", llm=FakeLLM(GOOD_REPLY))
    assert isinstance(plan, ResearchPlan)
    assert plan.topic == "DeepSeek"
    assert len(plan.sub_questions) == 3
    assert plan.sub_questions[1].search_query == "DeepSeek models V3 R1"


def test_llm_is_asked_for_structured_json_with_rules() -> None:
    fake = FakeLLM(GOOD_REPLY)
    make_plan("DeepSeek", llm=fake, max_questions=4, today=date(2026, 12, 17))
    call = fake.calls[0]
    assert call["response_schema"] is _LLMPlan
    assert call["system"] == SYSTEM_INSTRUCTION
    assert "Topic or question: DeepSeek" in call["prompt"]
    assert "at most 4 sub-questions" in call["prompt"]
    assert "2026-12-17" in call["prompt"]  # the LLM needs today's date for "recent"


def test_too_many_questions_are_cut_to_the_limit() -> None:
    reply = plan_json(*[(f"Question {i}?", f"query {i}") for i in range(8)])
    plan = make_plan("x", llm=FakeLLM(reply), max_questions=5)
    assert [sq.question for sq in plan.sub_questions] == [f"Question {i}?" for i in range(5)]


def test_duplicates_and_blank_questions_are_removed() -> None:
    reply = plan_json(
        ("What is DeepSeek?", "DeepSeek"),
        ("what is   DeepSeek?", "DeepSeek AI"),   # same question, different spacing/case
        ("   ", "empty question"),
        ("Who funds DeepSeek?", "DeepSeek funding High-Flyer"),
    )
    plan = make_plan("x", llm=FakeLLM(reply))
    assert [sq.question for sq in plan.sub_questions] == ["What is DeepSeek?", "Who funds DeepSeek?"]


def test_missing_search_query_falls_back_to_the_question() -> None:
    plan = make_plan("x", llm=FakeLLM(plan_json(("Who founded DeepSeek?", " "))))
    assert plan.sub_questions[0].search_query == "Who founded DeepSeek?"


def test_empty_topic_is_rejected_without_calling_the_llm() -> None:
    fake = FakeLLM(GOOD_REPLY)
    with pytest.raises(PlanError, match="empty"):
        make_plan("   ", llm=fake)
    assert fake.calls == []


@pytest.mark.parametrize("bad_reply", [
    "Sure! Here are some questions: ...",       # not JSON
    '{"questions": ["a", "b"]}',                 # wrong shape
    '{"sub_questions": [{"question": "a"}]}',    # missing field
])
def test_invalid_reply_gives_plan_error(bad_reply: str) -> None:
    with pytest.raises(PlanError, match="not valid JSON"):
        make_plan("x", llm=FakeLLM(bad_reply))


def test_reply_with_no_questions_gives_plan_error() -> None:
    with pytest.raises(PlanError, match="no usable"):
        make_plan("x", llm=FakeLLM(plan_json()))


@pytest.mark.live
def test_live_plan_for_deepseek() -> None:
    """Real Gemini call (uses a little free quota). Run: pytest -m live"""
    plan = make_plan("Tell me everything about DeepSeek")
    assert 3 <= len(plan.sub_questions) <= 5
    assert all(sq.question and sq.search_query for sq in plan.sub_questions)
    assert any("deepseek" in sq.search_query.lower() for sq in plan.sub_questions)
