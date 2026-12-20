"""Tests for research_agent.agent.pipeline (research a topic and keep everything, D-053)."""
import pytest

from research_agent.agent.pipeline import research_topic
from research_agent.agent.planner import PlanError, ResearchPlan, SubQuestion
from research_agent.agent.researcher import PageNotes, QuestionFindings, ResearchResult
from research_agent.agent.run_store import load_run
from research_agent.tools.fetch import Page


def fake_plan(topic: str, max_questions: int = 5) -> ResearchPlan:
    return ResearchPlan(topic=topic, sub_questions=[
        SubQuestion(question=f"{topic} question {i}", search_query=f"query {i}") for i in range(max_questions)])


class FakeResearcher:
    """Turns each sub-question into one page with one note; records the plan it got."""

    def __init__(self, with_notes: bool = True) -> None:
        self.with_notes = with_notes
        self.plan: ResearchPlan | None = None

    def research(self, plan: ResearchPlan) -> ResearchResult:
        self.plan = plan
        findings = [QuestionFindings(sub_question=q, pages=[
            PageNotes(url=f"https://site{i}.com", title=f"Site {i}", kind="html", published_date=None,
                      notes=[f"Fact {i}."])] if self.with_notes else []) for i, q in enumerate(plan.sub_questions)]
        return ResearchResult(topic=plan.topic, findings=findings, searches_used=len(findings))

    def pages_used(self, result: ResearchResult) -> list[Page]:
        return [Page(url=s.url, final_url=s.url, kind="html", title=s.title, text="Full text.",
                     published_date=None, language="en", word_count=2, truncated=False) for s in result.sources]


class FakeKB:
    def __init__(self) -> None:
        self.added: list[tuple[str, str]] = []

    def add_run(self, run: ResearchResult, run_name: str = "", progress=None) -> str:
        self.added.append((run.topic, run_name))
        return "added"


def test_research_is_planned_saved_and_stored(tmp_path) -> None:
    researcher, kb, messages = FakeResearcher(), FakeKB(), []
    outcome = research_topic("Is coffee healthy?", questions=2, progress=messages.append, kb=kb,
                             plan_maker=fake_plan, researcher=researcher,
                             runs_dir=tmp_path / "runs", pages_dir=tmp_path / "pages")
    assert len(researcher.plan.sub_questions) == 2
    assert load_run(outcome.run_file).topic == "Is coffee healthy?"
    assert outcome.pages_saved == 2 and len(list((tmp_path / "pages").iterdir())) == 2
    assert kb.added == [("Is coffee healthy?", outcome.run_file.stem)] and outcome.added == "added"
    assert messages[0] == "Planning: Is coffee healthy?"


def test_store_in_kb_can_be_switched_off(tmp_path) -> None:
    kb = FakeKB()
    outcome = research_topic("T", kb=kb, store_in_kb=False, plan_maker=fake_plan, researcher=FakeResearcher(),
                             runs_dir=tmp_path, pages_dir=tmp_path / "pages")
    assert kb.added == [] and outcome.added is None


def test_a_run_without_sources_is_saved_but_not_stored(tmp_path) -> None:
    kb = FakeKB()
    outcome = research_topic("T", kb=kb, plan_maker=fake_plan, researcher=FakeResearcher(with_notes=False),
                             runs_dir=tmp_path, pages_dir=tmp_path / "pages")
    assert outcome.run_file.exists() and kb.added == []


def test_planning_failure_saves_nothing(tmp_path) -> None:
    def failing_plan(topic: str, max_questions: int = 5) -> ResearchPlan:
        raise PlanError("no plan")
    with pytest.raises(PlanError):
        research_topic("T", kb=FakeKB(), plan_maker=failing_plan, researcher=FakeResearcher(),
                       runs_dir=tmp_path / "runs", pages_dir=tmp_path / "pages")
    assert not (tmp_path / "runs").exists()
