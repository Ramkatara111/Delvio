"""Tests for research_agent.agent.orchestrator (research or answer?, D-055)."""
import pytest

from research_agent.agent import orchestrator
from research_agent.agent.orchestrator import ANSWER, RESEARCH, decide
from research_agent.knowledge.store import SearchHit

SAVED_TOPICS = ("deepseek", "fasting", "python", "mrna", "electric", "immune")


class TopicKB:
    """Similarity 0.7 if the text mentions a saved topic, else 0.2 (like an off-topic question)."""

    def __init__(self) -> None:
        self.searched: list[str] = []

    def search(self, text: str, k: int = 3) -> list[SearchHit]:
        self.searched.append(text)
        sim = 0.7 if any(t in text.lower() for t in SAVED_TOPICS) else 0.2
        return [SearchHit(text="x", score=sim, type="note", url="u", title="", other_urls=[], metadata={},
                          similarity=sim)]


LABELLED = [
    # Asks for research in so many words.
    ("Tell me everything about DeepSeek", RESEARCH),
    ("tell me everything about quantum computing", RESEARCH),
    ("Research the history of chess", RESEARCH),
    ("please research solar power in Germany", RESEARCH),
    ("Can you investigate CRISPR gene editing", RESEARCH),
    ("Look into the James Webb telescope", RESEARCH),
    ("Find out everything about lithium batteries", RESEARCH),
    ("Write a report on electric cars in India", RESEARCH),
    ("Give me a detailed report about mRNA vaccines", RESEARCH),
    ("Make me a deep dive on Rust vs Go", RESEARCH),
    ("Everything about the Mars rovers", RESEARCH),
    ("Do a full research on coffee and health", RESEARCH),
    # Questions (answered from the saved research; Q&A offers research if it can't).
    ("Who founded DeepSeek?", ANSWER),
    ("How much did it cost to train?", ANSWER),
    ("and where is it based", ANSWER),
    ("What do B cells do", ANSWER),
    ("Is intermittent fasting healthy?", ANSWER),
    ("Which carmaker leads India's EV market", ANSWER),
    ("Tell me about DeepSeek V3", ANSWER),
    ("Explain the GIL in Python", ANSWER),
    ("compare V3 and R1", ANSWER),
    ("Why did Nvidia's stock fall", ANSWER),
    ("Does coffee help with weight loss?", ANSWER),
    ("What is quantum computing?", ANSWER),
    ("Also, what about the JIT compiler", ANSWER),
    ("Summarize the controversies", ANSWER),
    ("DeepSeek R1 training cost?", ANSWER),
    # Bare topics: answer if the saved research covers them, otherwise research.
    ("DeepSeek", ANSWER),
    ("intermittent fasting", ANSWER),
    ("electric cars in India", ANSWER),
    ("Python 3.14 free-threading", ANSWER),
    ("quantum computing", RESEARCH),
    ("Solar power in Germany", RESEARCH),
    ("the history of chess", RESEARCH),
    ("CRISPR", RESEARCH),
    ("Lithium-ion battery recycling", RESEARCH),
]


@pytest.mark.parametrize("text, expected", LABELLED)
def test_labelled_inputs(text: str, expected: str) -> None:
    assert decide(text, kb=TopicKB()).action == expected


def test_the_knowledge_base_is_only_searched_for_bare_topics() -> None:
    kb = TopicKB()
    decide("Research the history of chess", kb=kb)
    decide("Who founded DeepSeek?", kb=kb)
    decide("the history of chess", kb=kb)
    assert kb.searched == ["the history of chess"]


def test_routes_explain_themselves() -> None:
    kb = TopicKB()
    assert decide("Tell me everything about DeepSeek", kb=kb).reason == "asks for research ('tell me everything')"
    assert decide("Who founded DeepSeek?", kb=kb).reason == "a question: ends with '?'"
    route = decide("CRISPR", kb=kb)
    assert route.best_similarity == 0.2 and "doesn't cover (similarity 0.20)" in route.reason


def test_research_words_inside_a_question_are_not_research() -> None:
    assert decide("How did they research the vaccine?", kb=TopicKB()).action == ANSWER
    assert decide("What does the report say about V3?", kb=TopicKB()).action == ANSWER


# --- The research path: research, store, then write and save the report ---------------------------

class FakeOutcome:
    def __init__(self, tmp_path, sources: bool) -> None:
        self.run_file = tmp_path / "20261218-000000_coffee.json"
        self.result = type("Run", (), {"sources": ["s"] if sources else [], "findings": ["f1", "f2"]})()
        self.started = __import__("research_agent.usage", fromlist=["now_utc"]).now_utc()


def test_research_and_report_saves_a_report(tmp_path, monkeypatch) -> None:
    import research_agent.agent.pipeline as pipeline
    import research_agent.report.writer as writer
    monkeypatch.setattr(pipeline, "research_topic", lambda topic, **kw: FakeOutcome(tmp_path, sources=True))
    report = type("Report", (), {"topic": "coffee"})()
    monkeypatch.setattr(writer, "write_report", lambda run, progress=None: report)
    monkeypatch.setattr(writer, "render_markdown", lambda r: "# Coffee")
    saved = {}
    monkeypatch.setattr(writer, "save_report", lambda md, topic, name=None: saved.update(md=md, name=name) or tmp_path / "r.md")
    from research_agent.usage import GEMINI, SEARCH, UsageLedger
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    ledger.path.write_text('{"time": "2026-01-01T00:00:00+00:00", "kind": "gemini"}\n')   # an older run: not counted
    outcome = FakeOutcome(tmp_path, sources=True)          # the run starts now
    ledger.record(GEMINI, prompt_tokens=500, reply_tokens=50)   # in the run's first second: counted
    ledger.record(SEARCH, query="coffee")
    monkeypatch.setattr(pipeline, "research_topic", lambda topic, **kw: outcome)
    result = orchestrator.research_and_report("coffee", kb=object(), usage=ledger)
    assert result.report_file == tmp_path / "r.md" and result.report is report
    assert (result.cost.gemini_calls, result.cost.prompt_tokens, result.cost.searches) == (1, 500, 1)
    assert saved == {"md": "# Coffee", "name": "20261218-000000_coffee"}       # same name as the run


def test_no_sources_means_no_report(tmp_path, monkeypatch) -> None:
    import research_agent.agent.pipeline as pipeline
    monkeypatch.setattr(pipeline, "research_topic", lambda topic, **kw: FakeOutcome(tmp_path, sources=False))
    messages = []
    from research_agent.usage import UsageLedger
    result = orchestrator.research_and_report("coffee", kb=object(), progress=messages.append,
                                              usage=UsageLedger(tmp_path / "usage.jsonl"))
    assert result.report_file is None and "no report" in messages[-1]


def test_bare_topics_are_marked_as_new_subjects() -> None:
    kb = TopicKB()
    assert decide("DeepSeek", kb=kb).bare_topic and decide("CRISPR", kb=kb).bare_topic
    assert not decide("Who founded it?", kb=kb).bare_topic
    assert not decide("Research CRISPR", kb=kb).bare_topic
