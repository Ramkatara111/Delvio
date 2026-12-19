"""The whole browser journey through the web server, end to end (Phase 6b, "Tests for the API").

Real code everywhere except the outside world: the real job runner,
pipeline, run/page files, knowledge base (ChromaDB in memory), report
writer, history, chat and Q&A. Faked: planning, web research, Gemini and
the embedding model. No quota is used.

    start research -> follow its live progress -> it appears in the topic
    list -> open its sources and report -> ask a question that the new
    research answers, with a follow-up.
"""
import functools
import json

import chromadb
from fastapi.testclient import TestClient

import research_agent.agent.pipeline as pipeline
import research_agent.report.writer as writer
from research_agent.api.app import SharedKnowledgeBase, create_app, make_research_runner
from research_agent.api.chat import ChatStore
from research_agent.api.jobs import DONE, JobManager
from research_agent.knowledge.chunking import count_words
from research_agent.knowledge.store import KnowledgeBase
from tests.test_answer import FakeLLM as AnswerLLM
from tests.test_answer import reply
from tests.test_pipeline import FakeResearcher, fake_plan
from tests.test_store import FakeEmbedder
from tests.test_synthesis import FakeLLM as ReportLLM
from tests.test_synthesis import points
from tests.test_writer import overview
from tests.login import log_in


def journey_app(tmp_path, monkeypatch):
    runs, pages, reports = tmp_path / "runs", tmp_path / "pages", tmp_path / "reports"
    kb = KnowledgeBase(client=chromadb.EphemeralClient(), embedder=FakeEmbedder(), pages_dir=pages,
                       chunk_length=count_words, collection_name="journey")
    # The outside world, faked: a 2-question plan, one page per question ("Fact 0." from site0...).
    monkeypatch.setattr(pipeline, "research_topic", functools.partial(
        pipeline.research_topic, plan_maker=fake_plan, researcher=FakeResearcher(), runs_dir=runs, pages_dir=pages))
    report_llm = ReportLLM(points(("Coffee fact 0 is reported by site 0.", [1])),
                           points(("Coffee fact 1 is reported by site 1.", [2])),
                           overview(("Both sites report one fact each.", [1, 2])))
    monkeypatch.setattr(writer, "write_report", functools.partial(writer.write_report, llm=report_llm))
    monkeypatch.setattr(writer, "save_report", functools.partial(writer.save_report, folder=reports))
    answer_llm = AnswerLLM(reply(("Site 0 reports fact 0.", [1])),
                           {"standalone_question": "What does site 1 report about coffee?"},
                           reply(("Site 1 reports fact 1.", [1])))
    app = create_app(jobs=JobManager(make_research_runner(lambda: kb), run_in_thread=False),
                     chats=ChatStore(lambda: kb, llm=answer_llm), runs_dir=runs, reports_dir=reports)
    return log_in(TestClient(app)), kb


def test_research_then_read_then_ask(tmp_path, monkeypatch) -> None:
    client, kb = journey_app(tmp_path, monkeypatch)

    # 1. Start research: the job comes back with its result.
    job = client.post("/api/research", json={"topic": "Is coffee healthy?", "questions": 2, "pages": 1}).json()
    assert job["status"] == DONE, job["error"]
    result = job["result"]
    assert result["sources"] == 2 and result["notes_added"] == 2
    assert result["chunks_added"] == 1        # both fake pages say "Full text.": an exact copy is stored once (D-045)
    assert result["summary"] == ["Both sites report one fact each."] and result["report_name"] == result["run_name"]

    # 2. Its progress, as the browser's event stream sees it: every stage in order, then the end.
    stream = client.get(f"/api/research/{job['id']}/events").text
    messages = [json.loads(line[6:]) for line in stream.splitlines() if line.startswith("data: ")]
    stages = [m["stage"] for m in messages[:-1] if m["kind"] == "stage"]
    assert stages == ["plan", "research", "store", "report"]
    assert messages[-1]["status"] == DONE

    # 3. The new research is in the topic list, with its sources and report.
    topics = client.get("/api/topics").json()
    assert [t["topic"] for t in topics] == ["Is coffee healthy?"] and topics[0]["latest_report"] == result["report_name"]
    details = client.get(f"/api/topics/{result['run_name']}").json()
    assert [s["url"] for s in details["source_list"]] == ["https://site0.com", "https://site1.com"]
    markdown = client.get(f"/api/reports/{result['report_name']}").json()["markdown"]
    assert markdown.startswith("# Is coffee healthy?") and "Coffee fact 0 is reported by site 0." in markdown
    assert '<a id="source-1"></a>' in markdown

    # 4. Ask about it: answered from the knowledge base the research just filled, then a follow-up.
    first = client.post("/api/ask", json={"question": "What does site 0 report about coffee?"}).json()
    assert first["answered"] and first["sentences"][0]["text"] == "Site 0 reports fact 0."
    assert first["sources"][0]["url"].startswith("https://site")
    follow_up = client.post("/api/ask", json={"question": "and site 1?",
                                              "conversation_id": first["conversation_id"]}).json()
    assert follow_up["question"] == "What does site 1 report about coffee?" and follow_up["answered"]
    assert kb.counts() == {"note": 2, "chunk": 1}


def test_the_runner_reports_a_run_without_sources(monkeypatch, tmp_path) -> None:
    """No usable sources: no report, and the result says so instead of failing."""
    monkeypatch.setattr(pipeline, "research_topic", functools.partial(
        pipeline.research_topic, plan_maker=fake_plan, researcher=FakeResearcher(with_notes=False),
        runs_dir=tmp_path, pages_dir=tmp_path))
    run = make_research_runner(lambda: None)
    result = run("Is coffee healthy?", 2, 1, lambda message: None)
    assert result["sources"] == 0 and result["report_name"] is None and result["summary"] == []
    assert result["notes_added"] == 0


def test_the_knowledge_base_is_opened_once_and_shared(monkeypatch) -> None:
    import research_agent.knowledge.store as store
    opened = []
    monkeypatch.setattr(store, "KnowledgeBase", lambda: opened.append(1) or "the kb")
    shared = SharedKnowledgeBase()
    assert opened == []                                   # nothing is loaded until first use
    assert shared() == "the kb" and shared() == "the kb" and opened == [1]
