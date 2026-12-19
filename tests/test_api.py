"""Tests for the web server (research_agent/api, D-059) with a fake research runner - no quota used."""
import threading

from fastapi.testclient import TestClient

from research_agent import config
from research_agent.api.app import create_app
from research_agent.api.jobs import DONE, FAILED, RUNNING, JobManager
from research_agent.progress import start_stage


def fake_runner(topic, questions, pages, progress):
    start_stage(progress, "plan", message=f"Planning: {topic}")
    start_stage(progress, "research", steps=questions, message=f"Researching {questions} sub-questions")
    for i in range(1, questions + 1):
        progress(f"[{i}/{questions}] question {i}")
        progress("   searched 'x': 3 results")
    return {"topic": topic, "sources": 4, "summary": ["A fact."]}


def failing_runner(topic, questions, pages, progress):
    raise RuntimeError("Gemini quota used up")


def client_with(runner, run_in_thread=False):
    jobs = JobManager(runner, run_in_thread=run_in_thread)
    return log_in(TestClient(create_app(jobs))), jobs


def test_health() -> None:
    client, _ = client_with(fake_runner)
    assert client.get("/api/health").json() == {"status": "ok", "max_questions": config.PLAN_MAX_QUESTIONS,
                                                "max_pages": config.RESEARCH_PAGES_PER_QUESTION}


def test_start_research_returns_the_job_with_its_progress_and_result() -> None:
    client, _ = client_with(fake_runner)
    response = client.post("/api/research", json={"topic": "  solar   power ", "questions": 2, "pages": 1})
    assert response.status_code == 202
    job = response.json()
    assert job["topic"] == "solar power" and job["status"] == DONE
    assert job["result"] == {"topic": "solar power", "sources": 4, "summary": ["A fact."]}
    kinds = [(e["kind"], e["stage"], e["step"]) for e in job["events"]]
    assert kinds[:3] == [("stage", "plan", 0), ("stage", "research", 0), ("step", "research", 1)]
    assert job["event_count"] == 6


def test_get_job_and_only_new_events() -> None:
    client, _ = client_with(fake_runner)
    job_id = client.post("/api/research", json={"topic": "solar power", "questions": 2}).json()["id"]
    job = client.get(f"/api/research/{job_id}?since=4").json()
    assert job["event_count"] == 6 and [e["message"] for e in job["events"]] == ["question 2", "searched 'x': 3 results"]
    assert client.get("/api/research/nope").status_code == 404


def test_list_jobs_without_their_events() -> None:
    client, _ = client_with(fake_runner)
    client.post("/api/research", json={"topic": "solar power", "questions": 1})
    client.post("/api/research", json={"topic": "wind power", "questions": 1})
    jobs = client.get("/api/research").json()
    assert [j["topic"] for j in jobs] == ["wind power", "solar power"] and jobs[0]["events"] == []


def test_bad_requests_are_refused() -> None:
    client, _ = client_with(fake_runner)
    assert client.post("/api/research", json={"topic": "ab"}).status_code == 422          # too short
    assert client.post("/api/research", json={"topic": "solar", "questions": 99}).status_code == 422
    assert client.post("/api/research", json={}).status_code == 422


def test_a_failed_job_reports_the_error() -> None:
    client, _ = client_with(failing_runner)
    job = client.post("/api/research", json={"topic": "solar power"}).json()
    assert job["status"] == FAILED and job["error"] == "RuntimeError: Gemini quota used up" and job["finished"]
    assert client.get("/api/health").status_code == 200          # the server keeps running


def test_only_one_job_at_a_time() -> None:
    release = threading.Event()

    def slow_runner(topic, questions, pages, progress):
        release.wait(5)
        return {"topic": topic}

    client, jobs = client_with(slow_runner, run_in_thread=True)
    first = client.post("/api/research", json={"topic": "solar power"}).json()
    busy = client.post("/api/research", json={"topic": "wind power"})
    assert busy.status_code == 409 and "solar power" in busy.json()["detail"]
    assert jobs.get(first["id"]).status == RUNNING
    release.set()
    for _ in range(100):
        if jobs.get(first["id"]).status == DONE:
            break
        threading.Event().wait(0.02)
    assert jobs.get(first["id"]).status == DONE
    assert client.post("/api/research", json={"topic": "wind power"}).status_code == 202


# --- Live progress as Server-Sent Events (D-060) -------------------------------------------------

import json  # noqa: E402

from research_agent.api.jobs import Job, sse  # noqa: E402


def parse_sse(text: str) -> list[dict]:
    """Split an event stream into messages: {"id", "event", "data"}."""
    messages = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        messages.append({"id": int(fields["id"]), "event": fields["event"], "data": json.loads(fields["data"])})
    return messages


def test_sse_message_format() -> None:
    assert sse({"a": "ü"}, event="progress", event_id=3) == 'id: 3\nevent: progress\ndata: {"a": "ü"}\n\n'


def test_stream_of_a_finished_job_sends_every_event_then_end() -> None:
    client, _ = client_with(fake_runner)
    job_id = client.post("/api/research", json={"topic": "solar power", "questions": 2}).json()["id"]
    response = client.get(f"/api/research/{job_id}/events")
    assert response.headers["content-type"].startswith("text/event-stream")
    messages = parse_sse(response.text)
    assert [m["event"] for m in messages] == ["progress"] * 6 + ["end"]
    assert [m["id"] for m in messages] == [1, 2, 3, 4, 5, 6, 6]
    assert messages[2]["data"]["message"] == "question 1"
    end = messages[-1]["data"]
    assert end["status"] == DONE and end["result"]["sources"] == 4 and end["events"] == []


def test_reconnecting_sends_only_what_was_missed() -> None:
    client, _ = client_with(fake_runner)
    job_id = client.post("/api/research", json={"topic": "solar power", "questions": 2}).json()["id"]
    messages = parse_sse(client.get(f"/api/research/{job_id}/events", headers={"Last-Event-ID": "4"}).text)
    assert [m["id"] for m in messages] == [5, 6, 6]
    assert parse_sse(client.get(f"/api/research/{job_id}/events?since=6").text)[0]["event"] == "end"
    assert client.get("/api/research/nope/events").status_code == 404


def test_stream_follows_a_running_job() -> None:
    """Events that appear while the stream is open arrive in order, then the end."""
    job = Job(id="j1", topic="solar power", questions=2, pages=1, status=RUNNING)
    jobs = JobManager(fake_runner)
    steps = iter(range(10))

    def sleep(seconds):                  # each "wait" the job makes progress
        step = next(steps)
        if step < 3:
            job.events.append(type("E", (), {"to_dict": lambda self, s=step: {"message": f"event {s}"}})())
        else:
            job.status = DONE

    messages = parse_sse("".join(jobs.stream(job, poll_seconds=0.5, sleep=sleep)))
    assert [m["data"].get("message") for m in messages[:3]] == ["event 0", "event 1", "event 2"]
    assert messages[-1]["event"] == "end" and messages[-1]["data"]["status"] == DONE


def test_stream_gives_up_after_max_seconds() -> None:
    job = Job(id="j1", topic="solar power", questions=2, pages=1, status=RUNNING)
    messages = parse_sse("".join(JobManager(fake_runner).stream(job, poll_seconds=1, max_seconds=3, sleep=lambda s: None)))
    assert [m["event"] for m in messages] == ["end"] and messages[0]["data"]["status"] == RUNNING


# --- Asking questions (D-061) ------------------------------------------------------------------------

from research_agent.api.chat import ChatStore  # noqa: E402
from tests.test_answer import HITS, FakeKB, FakeLLM, hit, reply  # noqa: E402


def ask_client(*replies, hits=HITS, max_conversations=50):
    llm = FakeLLM(*replies)
    chats = ChatStore(lambda: FakeKB(hits), llm=llm, max_conversations=max_conversations)
    return log_in(TestClient(create_app(JobManager(fake_runner, run_in_thread=False), chats=chats))), llm, chats


def test_ask_answers_with_citations_and_sources() -> None:
    client, _, _ = ask_client(reply(("DeepSeek was founded in July 2023 by Liang Wenfeng.", [1])))
    answer = client.post("/api/ask", json={"question": "Who founded DeepSeek?"}).json()
    assert answer["answered"] and answer["conversation_id"] and answer["turn"] == 1
    assert answer["sentences"] == [{"text": "DeepSeek was founded in July 2023 by Liang Wenfeng.",
                                    "source_ids": [1], "unverified": []}]
    assert answer["sources"][0]["url"] == "https://a.com" and answer["sources"][0]["reliability"] == "high"
    assert answer["route"]["action"] == "answer" and answer["offer"] is None
    assert len(answer["passages"]) == 4                       # what Gemini was shown, for transparency


def test_follow_ups_use_the_same_conversation() -> None:
    client, llm, _ = ask_client(
        reply(("DeepSeek V3 cost $5.6M to train.", [4])),
        {"standalone_question": "Where is DeepSeek based?"},
        reply(("DeepSeek is based in Hangzhou, China.", [2])))
    first = client.post("/api/ask", json={"question": "How much did DeepSeek V3 cost?"}).json()
    second = client.post("/api/ask", json={"question": "and where is it based?",
                                           "conversation_id": first["conversation_id"]}).json()
    assert second["conversation_id"] == first["conversation_id"] and second["turn"] == 2
    assert second["asked"] == "and where is it based?" and second["question"] == "Where is DeepSeek based?"
    assert len(llm.calls) == 3                                # answer, rewrite, answer


def test_an_unknown_conversation_starts_a_new_one_and_old_ones_are_forgotten() -> None:
    client, _, chats = ask_client(*[reply(("A fact.", [1]))] * 3, max_conversations=2)
    ids = [client.post("/api/ask", json={"question": f"Who founded DeepSeek {i}?",
                                         "conversation_id": "nope"}).json()["conversation_id"] for i in range(3)]
    assert len(set(ids)) == 3 and list(chats.conversations) == ids[1:]


def test_nothing_relevant_offers_a_small_research_without_starting_it() -> None:
    client, llm, _ = ask_client(hits=[hit("Unrelated text.", "https://x.com", similarity=0.2)])
    answer = client.post("/api/ask", json={"question": "What is the capital of Australia?"}).json()
    assert not answer["answered"] and answer["reason"] == "nothing_relevant" and llm.calls == []
    assert answer["offer"]["kind"] == "missing_answer" and answer["offer"]["questions"] == 3
    assert client.get("/api/research").json() == []         # nothing was researched


def test_a_new_topic_is_offered_as_full_research() -> None:
    client, _, _ = ask_client(reply(("A fact.", [1])))
    answer = client.post("/api/ask", json={"question": "Research solar power in Germany"}).json()
    assert answer["route"]["action"] == "research"
    assert answer["offer"]["kind"] == "new_topic" and answer["offer"]["topic"] == "Research solar power in Germany"
    assert answer["answered"]                                 # still answered from the saved research


def test_a_failed_answer_says_so_and_offers_nothing() -> None:
    from research_agent.llm import LLMError
    client, _, _ = ask_client(LLMError("Gemini is busy"))
    answer = client.post("/api/ask", json={"question": "Who founded DeepSeek?"}).json()
    assert answer["reason"] == "failed" and answer["offer"] is None


def test_ask_refuses_bad_input() -> None:
    client, _, _ = ask_client()
    assert client.post("/api/ask", json={"question": "x"}).status_code == 422
    assert client.post("/api/ask", json={}).status_code == 422


# --- Past research and reports (D-062) -------------------------------------------------------------

from research_agent.api.library import safe_file  # noqa: E402
from tests.test_history import make_runs  # noqa: E402


def library_client(tmp_path):
    runs, reports = make_runs(tmp_path)
    (tmp_path / "secret.md").write_text("outside the folder", encoding="utf-8")
    app = create_app(JobManager(fake_runner, run_in_thread=False), runs_dir=runs, reports_dir=reports)
    return log_in(TestClient(app))


def test_topics_are_listed_newest_first(tmp_path) -> None:
    topics = library_client(tmp_path).get("/api/topics").json()
    from tests.test_run_store import sample_result
    assert [t["topic"] for t in topics] == ["Coffee and health", sample_result().topic]
    older = topics[1]
    assert older["name"] == "20261217-100000_what-is-deepseek-v3" and older["when"] == "2026-12-17T10:00"
    assert older["reports"] == ["20261217-100000_what-is-deepseek-v3", "20261217-100000_what-is-deepseek-v3-2"]
    assert older["latest_report"] == "20261217-100000_what-is-deepseek-v3-2" and topics[0]["latest_report"] is None


def test_one_topic_has_sub_questions_and_numbered_sources(tmp_path) -> None:
    details = library_client(tmp_path).get("/api/topics/20261217-100000_what-is-deepseek-v3").json()
    assert details["sub_questions"] and details["sub_questions"][0]["question"]
    assert [s["id"] for s in details["source_list"]] == list(range(1, len(details["source_list"]) + 1))
    assert {"url", "title", "reliability", "fetched_at"} <= set(details["source_list"][0])


def test_a_report_is_returned_with_its_research(tmp_path) -> None:
    report = library_client(tmp_path).get("/api/reports/20261217-100000_what-is-deepseek-v3-2").json()
    assert report == {"name": "20261217-100000_what-is-deepseek-v3-2",
                      "run_name": "20261217-100000_what-is-deepseek-v3",
                      "markdown": "# report 20261217-100000_what-is-deepseek-v3-2.md"}


def test_missing_and_unsafe_names_are_refused(tmp_path) -> None:
    client = library_client(tmp_path)
    for path in ["/api/reports/nope", "/api/topics/nope", "/api/topics/20261218-100000_broken",
                 "/api/reports/..%2Fsecret", "/api/reports/%2E%2E%5Csecret", "/api/topics/..%2F..%2F.env"]:
        assert client.get(path).status_code == 404, path


def test_safe_file_only_allows_plain_names_inside_the_folder(tmp_path) -> None:
    (tmp_path / "ok.md").write_text("x", encoding="utf-8")
    assert safe_file(tmp_path, "ok", ".md") == tmp_path / "ok.md"
    for name in ["../ok", "..", "C:\\ok", "/ok", "ok/../ok", ".hidden", "", "a" * 200]:
        assert safe_file(tmp_path, name, ".md") is None, name


# --- CORS: which web pages may call the server (D-063) ---------------------------------------------

REACT = "http://localhost:5173"


def test_the_react_app_may_call_the_server() -> None:
    client, _ = client_with(fake_runner)
    response = client.get("/api/health", headers={"Origin": REACT})
    assert response.headers["access-control-allow-origin"] == REACT


def test_the_browser_check_before_a_post_is_answered() -> None:
    """Before a JSON POST, browsers send an OPTIONS 'preflight' asking for permission."""
    client, _ = client_with(fake_runner)
    response = client.options("/api/research", headers={
        "Origin": REACT, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == REACT
    assert "POST" in response.headers["access-control-allow-methods"]


def test_other_websites_are_not_allowed() -> None:
    client, _ = client_with(fake_runner)
    response = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers      # the browser hides the answer
    preflight = client.options("/api/research", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 400
    put = client.options("/api/research", headers={"Origin": REACT, "Access-Control-Request-Method": "PUT"})
    assert put.status_code == 400                                       # only GET, POST and DELETE (9b)
    evil_delete = client.options("/api/topics/x", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "DELETE"})
    assert evil_delete.status_code == 400                               # other websites may never delete
    delete = client.options("/api/topics/x", headers={"Origin": REACT, "Access-Control-Request-Method": "DELETE"})
    assert delete.status_code == 200


def test_allowed_origins_can_be_changed() -> None:
    app = create_app(JobManager(fake_runner, run_in_thread=False), allowed_origins=["http://localhost:3000"])
    client = log_in(TestClient(app))
    assert client.get("/api/health", headers={"Origin": "http://localhost:3000"}).headers[
        "access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin": REACT}).headers


# --- Live waits while answering (9c) -----------------------------------------------------------------

import json  # noqa: E402
from tests.login import log_in


class BusyOnceLLM(FakeLLM):
    """A fake Gemini that is busy once (a real LLMClient wait) before each answer."""

    def generate(self, *args, **kwargs):
        from tests.test_llm import api_error, ok
        from tests.test_waits import busy_client

        client, _ = busy_client([api_error(503, "UNAVAILABLE"), ok()])
        client.generate("first try")
        return super().generate(*args, **kwargs)


def stream_lines(client, **body) -> list[dict]:
    response = client.post("/api/ask", json={**body, "stream": True})
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines()]


def test_a_streamed_answer_sends_each_wait_then_the_reply() -> None:
    chats = ChatStore(lambda: FakeKB(HITS), llm=BusyOnceLLM(reply(("DeepSeek was founded in 2023.", [1]))))
    client = log_in(TestClient(create_app(JobManager(fake_runner, run_in_thread=False), chats=chats)))
    lines = stream_lines(client, question="Who founded DeepSeek?")
    assert [line["type"] for line in lines] == ["wait", "reply"]
    assert lines[0]["message"] == "Gemini is busy, waiting… retrying in 2 s (try 2 of 3)"
    assert lines[0]["seconds"] == 2.0 and lines[0]["attempt"] == "try 2 of 3"
    assert lines[1]["reply"]["sentences"][0]["text"] == "DeepSeek was founded in 2023."
    assert lines[1]["reply"]["conversation_id"]


def test_without_stream_the_reply_is_plain_json_as_before() -> None:
    chats = ChatStore(lambda: FakeKB(HITS), llm=BusyOnceLLM(reply(("DeepSeek was founded in 2023.", [1]))))
    client = log_in(TestClient(create_app(JobManager(fake_runner, run_in_thread=False), chats=chats)))
    answer = client.post("/api/ask", json={"question": "Who founded DeepSeek?"}).json()
    assert answer["answered"] and answer["sentences"][0]["source_ids"] == [1]


def test_a_streamed_setup_problem_ends_with_an_error_line() -> None:
    def broken_kb():
        raise config.MissingAPIKeyError("GEMINI_API_KEY is not set.")

    client = log_in(TestClient(create_app(JobManager(fake_runner, run_in_thread=False), chats=ChatStore(broken_kb, llm=FakeLLM()))))
    lines = stream_lines(client, question="Who founded DeepSeek?")
    assert lines == [{"type": "error", "status": 503, "detail": "GEMINI_API_KEY is not set."}]
