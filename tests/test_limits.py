"""Daily limits per website user (9d, D-096): made-up users, a fake clock, no real data."""
import threading
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from research_agent import config
from research_agent.accounts import UserStore
from research_agent.api.app import create_app
from research_agent.api.jobs import JobManager
from research_agent.limits import QUESTION, RESEARCH, DailyLimits, LimitReached, quota_day
from research_agent.usage import QUOTA_DAY_ZONE
from tests.login import log_in

# 2026-12-20 10:00 Pacific time
MORNING = datetime(2026, 12, 20, 10, 0, tzinfo=QUOTA_DAY_ZONE).timestamp()


class Clock:
    def __init__(self, now: float = MORNING) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DAILY_RESEARCH_LIMIT", 2)
    monkeypatch.setattr(config, "DAILY_QUESTION_LIMIT", 3)
    monkeypatch.setattr(config, "UNLIMITED_USERS", ["owner"])
    users = UserStore(tmp_path / "users.db")
    clock = Clock()
    return users, DailyLimits(users.path, clock=clock), clock


def test_a_user_is_stopped_at_the_limit_with_a_clear_message(setup):
    users, limits, _ = setup
    alice = users.sign_up("alice", "test password 123")
    limits.use(alice, RESEARCH)
    limits.use(alice, RESEARCH)
    with pytest.raises(LimitReached) as refused:
        limits.use(alice, RESEARCH)
    assert "today's 2 research runs" in str(refused.value) and "midnight Pacific time (in about 14 hours)" in str(refused.value)
    assert limits.used(alice, RESEARCH) == 2                     # the refused one isn't counted


def test_research_and_questions_are_counted_apart_and_per_user(setup):
    users, limits, _ = setup
    alice, bob = users.sign_up("alice", "test password 123"), users.sign_up("bob", "test password 123")
    limits.use(alice, RESEARCH)
    limits.use(alice, RESEARCH)
    limits.use(alice, QUESTION)                                  # her questions are still open
    limits.use(bob, RESEARCH)                                    # bob has his own count
    assert limits.summary(alice)[RESEARCH] == {"used": 2, "limit": 2, "left": 0}
    assert limits.summary(alice)[QUESTION]["left"] == 2
    assert limits.summary(bob)[RESEARCH]["left"] == 1


def test_a_new_quota_day_starts_at_midnight_pacific(setup):
    users, limits, clock = setup
    alice = users.sign_up("alice", "test password 123")
    for _ in range(3):
        limits.use(alice, QUESTION)
    clock.now = datetime(2026, 12, 20, 23, 59, tzinfo=QUOTA_DAY_ZONE).timestamp()
    with pytest.raises(LimitReached):
        limits.use(alice, QUESTION)
    clock.now = datetime(2026, 12, 21, 0, 1, tzinfo=QUOTA_DAY_ZONE).timestamp()
    limits.use(alice, QUESTION)                                  # a fresh day
    assert quota_day(clock.now) == "2026-12-21" and limits.used(alice, QUESTION) == 1


def test_the_owner_has_no_limits(setup):
    users, limits, _ = setup
    owner = users.sign_up("Owner", "test password 123")
    for _ in range(10):
        limits.use(owner, RESEARCH)
    assert limits.summary(owner) is None


def test_giving_back_undoes_one_count(setup):
    users, limits, _ = setup
    alice = users.sign_up("alice", "test password 123")
    limits.use(alice, RESEARCH)
    limits.give_back(alice, RESEARCH)
    limits.give_back(alice, RESEARCH)                            # never below zero
    assert limits.used(alice, RESEARCH) == 0


def test_requests_at_the_same_moment_cannot_slip_past_the_limit(setup):
    users, limits, _ = setup
    alice = users.sign_up("alice", "test password 123")
    allowed = []

    def try_once():
        try:
            limits.use(alice, QUESTION)
            allowed.append(1)
        except LimitReached:
            pass

    threads = [threading.Thread(target=try_once) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(allowed) == 3 and limits.used(alice, QUESTION) == 3


# --- on the server ------------------------------------------------------------------------

def fake_runner(topic, questions, pages, progress):
    return {"topic": topic}


class NoAnswer:
    """A chat store that answers without a knowledge base or Gemini."""

    def ask(self, question, conversation_id=None, topic=None):
        return {"question": question, "answered": False, "conversation_id": "c1"}


@pytest.fixture
def site(setup):
    users, limits, clock = setup
    from research_agent.api.chat import ChatStore
    chats = ChatStore(lambda: None)
    chats.ask = NoAnswer().ask
    app = create_app(JobManager(fake_runner, run_in_thread=False), chats=chats, users=users, limits=limits)
    return app, users


def test_the_server_answers_429_at_the_limit(site):
    app, _ = site
    client = log_in(TestClient(app), "alice")
    for _ in range(3):
        assert client.post("/api/ask", json={"question": "What are frogs?"}).status_code == 200
    refused = client.post("/api/ask", json={"question": "What are frogs?"})
    assert refused.status_code == 429 and "today's 3 questions" in refused.json()["detail"]
    for _ in range(2):
        assert client.post("/api/research", json={"topic": "Frogs", "questions": 1, "pages": 1}).status_code == 202
    assert client.post("/api/research", json={"topic": "Frogs", "questions": 1, "pages": 1}).status_code == 429


def test_a_photo_question_counts_as_a_question(site):
    app, _ = site
    client = log_in(TestClient(app), "alice")
    for _ in range(3):
        client.post("/api/ask", json={"question": "What are frogs?"})
    tiny_png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
    assert client.post("/api/ask-image", json={"question": "What is it?", "image": tiny_png}).status_code == 429


def test_a_research_refused_as_busy_is_not_counted(setup):
    users, _, _ = setup
    release = threading.Event()
    manager = JobManager(lambda topic, questions, pages, progress: release.wait(5) and {"topic": topic})
    client = log_in(TestClient(create_app(manager, users=users, limits=DailyLimits(users.path, clock=Clock()))), "alice")
    assert client.post("/api/research", json={"topic": "Frogs", "questions": 1, "pages": 1}).status_code == 202
    assert client.post("/api/research", json={"topic": "Toads", "questions": 1, "pages": 1}).status_code == 409
    release.set()
    assert client.get("/api/limits").json()["limits"][RESEARCH]["used"] == 1


def test_the_website_can_read_what_is_left(site):
    app, _ = site
    client = log_in(TestClient(app), "alice")
    client.post("/api/ask", json={"question": "What are frogs?"})
    left = client.get("/api/limits").json()["limits"]
    assert left[QUESTION] == {"used": 1, "limit": 3, "left": 2} and left[RESEARCH]["left"] == 2
    assert left["resets_at"].startswith("2026-12-21T08:00")      # midnight Pacific, in UTC
    owner = log_in(TestClient(app), "owner")
    assert owner.get("/api/limits").json() == {"limits": None}
