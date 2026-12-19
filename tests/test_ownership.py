"""Each user sees, asks about and deletes only their own research (9d, D-094).

Two made-up users, alice and bob, each with made-up research in their own space
(temporary folders, an in-memory knowledge base, fake Gemini). Every test tries to
reach the other user's research and must fail. No real research is touched.
"""
import itertools
import json

import chromadb
import pytest
from fastapi.testclient import TestClient

from research_agent.accounts import UserStore
from research_agent.agent.page_store import save_page
from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import QuestionFindings, ResearchResult
from research_agent.agent.run_store import run_to_dict
from research_agent.api.app import create_app
from research_agent.api.jobs import JobManager
from research_agent.api.spaces import Spaces, collection_name
from research_agent.knowledge.chunking import count_words
from research_agent.knowledge.store import KnowledgeBase
from tests.login import log_in
from tests.test_answer import FakeLLM, reply
from tests.test_delete import saved_page
from tests.test_store import FakeEmbedder
from tests.test_synthesis import page

_suffix = itertools.count()
CHROMA = chromadb.EphemeralClient()          # one ChromaDB, like data/knowledge/: users differ by collection


def fake_runner(topic, questions, pages, progress):
    return {"topic": topic}


class Site:
    """The website with two users who each have one research."""

    def __init__(self, tmp_path):
        run = next(_suffix)
        self.users = UserStore(tmp_path / "users.db")
        self.spaces = Spaces(
            root=tmp_path / "users",
            make_knowledge_base=lambda user, pages: KnowledgeBase(
                client=CHROMA, embedder=FakeEmbedder(), pages_dir=pages, chunk_length=count_words,
                collection_name=f"{collection_name(user)}_{run}"),
            llm=FakeLLM(*[reply(("The passage says so.", [1]))] * 10))
        self.jobs = JobManager(fake_runner, run_in_thread=False)
        app = create_app(self.jobs, users=self.users, spaces=self.spaces)
        self.alice = log_in(TestClient(app), "alice")
        self.bob = log_in(TestClient(app), "bob")
        self.anonymous = TestClient(app)
        self.research("alice", "20261219-100000_frogs", "Frogs", "https://frogs.example")
        self.research("bob", "20261219-110000_secret-plans", "Bob's secret plans", "https://bob-secret.example")

    def space(self, name):
        return self.spaces.get(self.users.find(name))

    def research(self, owner, name, topic, url):
        """Made-up research saved in `owner`'s space, as a real research would be."""
        space = self.space(owner)
        result = ResearchResult(topic=topic, findings=[QuestionFindings(
            sub_question=SubQuestion(question=f"About {topic}?", search_query=topic),
            pages=[page(url, "high", f"{topic} are described on this page.")])])
        (space.runs_dir / f"{name}.json").write_text(json.dumps(run_to_dict(result)), encoding="utf-8")
        (space.reports_dir / f"{name}.md").write_text(f"# {topic}\n\nPrivate report of {owner}.", encoding="utf-8")
        save_page(saved_page(url), space.pages_dir)
        space.knowledge_base().add_run(result, run_name=name)


@pytest.fixture
def site(tmp_path):
    return Site(tmp_path)


BOB_RUN = "20261219-110000_secret-plans"


def test_each_user_lists_only_their_own_research(site):
    assert [t["topic"] for t in site.alice.get("/api/topics").json()] == ["Frogs"]
    assert [t["topic"] for t in site.bob.get("/api/topics").json()] == ["Bob's secret plans"]


@pytest.mark.parametrize("method, path, body", [
    ("get", f"/api/topics/{BOB_RUN}", None),
    ("get", f"/api/reports/{BOB_RUN}", None),
    ("patch", f"/api/topics/{BOB_RUN}", {"title": "Mine now", "pinned": True}),
    ("delete", f"/api/topics/{BOB_RUN}", None),
])
def test_another_users_research_is_not_found(site, method, path, body):
    response = getattr(site.alice, method)(path, **({"json": body} if body else {}))
    assert response.status_code == 404                 # exactly like research that doesn't exist
    assert "secret" not in response.text.lower().replace(BOB_RUN, "")


def test_alice_cannot_delete_or_rename_bobs_research_it_stays_whole(site):
    site.alice.delete(f"/api/topics/{BOB_RUN}")
    site.alice.patch(f"/api/topics/{BOB_RUN}", json={"title": "Renamed by alice"})
    bob = site.space("bob")
    assert (bob.runs_dir / f"{BOB_RUN}.json").exists() and (bob.reports_dir / f"{BOB_RUN}.md").exists()
    assert bob.knowledge_base().collection.count() > 0
    assert site.bob.get("/api/topics").json()[0]["title"] == "Bob's secret plans"


def test_answers_come_only_from_the_users_own_knowledge_base(site):
    alice = site.alice.post("/api/ask", json={"question": "What are Bob's secret plans?"}).json()
    bob = site.bob.post("/api/ask", json={"question": "What are Bob's secret plans?"}).json()
    assert {s["url"] for s in bob["sources"]} == {"https://bob-secret.example"}
    assert "https://bob-secret.example" not in {s["url"] for s in alice["sources"]}
    assert alice["sources"] and {s["url"] for s in alice["sources"]} <= {"https://frogs.example"}


def test_a_stolen_conversation_id_starts_a_new_conversation(site):
    bobs = site.bob.post("/api/ask", json={"question": "What are Bob's secret plans?"}).json()
    alices = site.alice.post("/api/ask", json={"question": "and then?", "conversation_id": bobs["conversation_id"]}).json()
    assert alices["conversation_id"] != bobs["conversation_id"]
    assert alices["turn"] == 1                          # nothing of bob's conversation came along


def test_research_jobs_are_private(site):
    job = site.bob.post("/api/research", json={"topic": "Bob's next secret", "questions": 1, "pages": 1}).json()
    assert site.alice.get("/api/research").json() == []
    assert site.alice.get(f"/api/research/{job['id']}").status_code == 404
    assert site.alice.get(f"/api/research/{job['id']}/events").status_code == 404
    assert [j["id"] for j in site.bob.get("/api/research").json()] == [job["id"]]
    assert "owner" not in job                            # who owns a job is never sent out


def test_a_busy_server_does_not_reveal_another_users_topic(site):
    site.jobs.run_in_thread = True
    import threading
    release = threading.Event()
    site.jobs.runner = lambda topic, questions, pages, progress: release.wait(5) and {"topic": topic}
    site.bob.post("/api/research", json={"topic": "Bob's hidden topic", "questions": 1, "pages": 1})
    refused = site.alice.post("/api/research", json={"topic": "Frogs again", "questions": 1, "pages": 1})
    release.set()
    assert refused.status_code == 409
    assert "hidden" not in refused.text and "another research is running" in refused.json()["detail"]


def test_users_spaces_are_separate_folders_and_collections(site):
    alice, bob = site.space("alice"), site.space("bob")
    assert alice.runs_dir != bob.runs_dir and alice.pages_dir != bob.pages_dir
    assert alice.labels.path != bob.labels.path
    assert alice.knowledge_base().collection.name != bob.knowledge_base().collection.name


@pytest.mark.parametrize("method, path", [
    ("get", "/api/topics"), ("get", f"/api/topics/{BOB_RUN}"), ("get", f"/api/reports/{BOB_RUN}"),
    ("patch", f"/api/topics/{BOB_RUN}"), ("delete", f"/api/topics/{BOB_RUN}"),
    ("get", "/api/research"), ("post", "/api/research"), ("get", "/api/research/abc"),
    ("get", "/api/research/abc/events"), ("post", "/api/ask"), ("post", "/api/ask-image"),
])
def test_nothing_without_logging_in(site, method, path):
    response = getattr(site.anonymous, method)(path, **({"json": {}} if method in ("post", "patch") else {}))
    assert response.status_code in (401, 422)            # 422: refused even before the login check reads the body
    if response.status_code == 422:
        # A well-formed request must still be refused for not being logged in.
        assert method in ("post", "patch")


def test_well_formed_requests_without_login_are_401(site):
    for method, path, body in [
        ("post", "/api/research", {"topic": "Frogs", "questions": 1, "pages": 1}),
        ("post", "/api/ask", {"question": "What are frogs?"}),
        ("patch", f"/api/topics/{BOB_RUN}", {"pinned": True}),
    ]:
        assert getattr(site.anonymous, method)(path, json=body).status_code == 401
    assert site.anonymous.get("/api/health").status_code == 200   # the only open endpoint (no data in it)


def test_a_made_up_or_expired_cookie_gets_nothing(site):
    site.anonymous.cookies.set("research_agent_session", "made-up")
    assert site.anonymous.get("/api/topics").status_code == 401


def test_logging_out_ends_access(site):
    assert site.alice.post("/api/auth/logout").status_code == 204
    assert site.alice.get("/api/topics").status_code == 401
