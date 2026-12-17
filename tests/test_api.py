"""Tests for the web server (research_agent/api, D-059) with a fake research runner - no quota used."""
import threading

from fastapi.testclient import TestClient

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
    return TestClient(create_app(jobs)), jobs


def test_health() -> None:
    client, _ = client_with(fake_runner)
    assert client.get("/api/health").json() == {"status": "ok"}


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
