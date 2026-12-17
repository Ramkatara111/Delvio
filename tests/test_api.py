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
