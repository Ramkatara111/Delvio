"""Tests for research_agent.agent.delete (deleting a saved research, D-084).

Every test builds made-up research in temporary folders, with an in-memory
knowledge base and a fake embedder: the user's real research is never touched.
"""
import json
from pathlib import Path

import pytest

from research_agent.agent.delete import DeleteError, delete_research
from research_agent.agent.history import find_research, list_research
from research_agent.agent.page_store import page_file_name, save_page
from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import QuestionFindings, ResearchResult
from research_agent.agent.run_store import run_to_dict
from research_agent.tools.fetch import Page
from tests.test_store import kb  # noqa: F401  (kb is a pytest fixture)
from tests.test_synthesis import page
from tests.login import log_in


def saved_page(url: str, asked_for: str | None = None) -> Page:
    """A page whose text is its own (pages with identical text are stored once, D-045)."""
    name = url.split("//")[1].strip("/")
    text = " ".join(f"Sentence {i} is only on the page {name}." for i in range(30))
    return Page(url=asked_for or url, final_url=url, kind="html", title=f"Page {name}", text=text,
                published_date=None, language="en", word_count=240, truncated=False,
                fetched_at="2026-12-18T10:00:00+00:00")


class Folders:
    """Temporary runs, reports and pages folders, plus the knowledge base."""

    def __init__(self, root: Path, kb) -> None:
        self.runs, self.reports, self.pages = root / "runs", root / "reports", kb.pages_dir
        self.runs.mkdir()
        self.reports.mkdir()
        self.kb = kb

    def research(self, name: str, topic: str, pages: dict[str, list[str]], report: bool = True) -> None:
        """Save a run called `name` reading `pages` (URL -> its notes), its page
        texts and a report, and add it to the knowledge base, as research does."""
        run = ResearchResult(topic=topic, findings=[QuestionFindings(
            sub_question=SubQuestion(question=f"About {topic}?", search_query=topic),
            pages=[page(url, "high", *notes) for url, notes in pages.items()],
        )])
        (self.runs / f"{name}.json").write_text(json.dumps(run_to_dict(run)), encoding="utf-8")
        for url in pages:
            save_page(saved_page(url), self.pages)
        if report:
            (self.reports / f"{name}.md").write_text(f"# {topic}", encoding="utf-8")
        self.kb.add_run(run, run_name=name)

    def delete(self, name: str):
        past = find_research(name.split("_")[1], list_research(self.runs, self.reports))
        assert past is not None and past.name == name
        return delete_research(past, kb=self.kb, runs_dir=self.runs, pages_dir=self.pages)

    def items(self, **where) -> list[dict]:
        """Stored items' labels, optionally only those matching one label."""
        got = self.kb.collection.get(where=where or None, include=["metadatas"])
        return got["metadatas"]

    def page_files(self) -> list[str]:
        return sorted(path.name for path in self.pages.glob("*.json"))


@pytest.fixture
def folders(tmp_path, kb) -> Folders:  # noqa: F811  (the kb fixture)
    return Folders(tmp_path, kb)


def test_deleting_removes_everything_of_that_research_only(folders) -> None:
    folders.research("20261218-100000_coffee", "Coffee", {"https://coffee.com": ["Coffee has caffeine."]})
    folders.research("20261218-110000_tea", "Tea", {"https://tea.com": ["Tea has less caffeine."]})
    tea_items = len(folders.items(run="20261218-110000_tea"))

    result = folders.delete("20261218-100000_coffee")

    assert result.topic == "Coffee" and result.run_file == "20261218-100000_coffee.json"
    assert result.knowledge.notes == 1 and result.knowledge.chunks > 0 and result.knowledge.kept == 0
    assert folders.items(run="20261218-100000_coffee") == []            # Ask can't find it any more
    assert len(folders.items()) == tea_items                             # the other research is untouched
    assert not (folders.pages / page_file_name("https://coffee.com")).exists()
    assert (folders.pages / page_file_name("https://tea.com")).exists()
    assert result.reports == ["20261218-100000_coffee.md"] and (folders.reports / "20261218-110000_tea.md").exists()
    assert [p.name for p in folders.runs.iterdir()] == ["20261218-110000_tea.json"]


@pytest.mark.parametrize("delete_first", [True, False])
def test_a_page_another_research_read_is_kept(folders, delete_first) -> None:
    # Both read shared.com; its passages are stored once, labelled with the LAST one to read it.
    folders.research("20261218-100000_solar", "Solar", {"https://shared.com": ["Solar note."], "https://solar.com": ["Only solar."]})
    folders.research("20261218-110000_wind", "Wind", {"https://shared.com": ["Wind note."], "https://wind.com": ["Only wind."]})
    shared_chunks = [meta for meta in folders.items(url="https://shared.com") if meta["type"] == "chunk"]
    assert shared_chunks                              # the page's passages, stored once
    gone, stays = ("20261218-100000_solar", "Wind") if delete_first else ("20261218-110000_wind", "Solar")

    result = folders.delete(gone)

    kept = [meta for meta in folders.items(url="https://shared.com") if meta["type"] == "chunk"]
    assert len(kept) == len(shared_chunks) and result.knowledge.kept == len(kept)   # every passage kept
    assert {meta["topic"] for meta in kept} == {stays}       # relabelled if they carried the deleted run's name
    assert result.knowledge.relabelled == (0 if delete_first else len(kept))
    assert (folders.pages / page_file_name("https://shared.com")).exists()
    assert result.pages_kept == 1 and result.pages_removed == 1
    assert [meta["topic"] for meta in folders.items(type="note")] == [stays, stays]


def test_an_exact_note_another_research_also_took_is_kept(folders) -> None:
    # Two pages give the same sentence: stored once, in the first research's item (D-045).
    folders.research("20261218-100000_mars", "Mars", {"https://mars.com": ["Mars has two moons."]}, report=False)
    folders.research("20261218-110000_moons", "Moons", {"https://moons.com": ["Mars has two moons."]}, report=False)
    assert len(folders.items(type="note")) == 1

    result = folders.delete("20261218-100000_mars")

    notes = folders.items(type="note")
    assert len(notes) == 1 and notes[0]["run"] == "20261218-110000_moons" and notes[0]["topic"] == "Moons"
    assert notes[0]["url"] == "https://moons.com" and notes[0]["other_urls"] == ""      # mars.com is gone
    assert notes[0]["title"] == "Title s.com"
    assert result.knowledge.notes == 0 and result.reports == []


def test_a_redirected_page_is_removed_under_both_addresses(folders) -> None:
    folders.research("20261218-100000_rust", "Rust", {"https://rust.dev/": ["Rust is fast."]}, report=False)
    # We asked for rust.dev and the site redirected to rust.dev/: saved under both (D-075).
    redirected = saved_page("https://rust.dev/", asked_for="https://rust.dev")
    save_page(redirected, folders.pages)
    save_page(redirected, folders.pages, url="https://rust.dev")
    assert len(folders.page_files()) == 2

    result = folders.delete("20261218-100000_rust")

    assert result.pages_removed == 2 and folders.page_files() == []


def test_an_unreadable_other_research_stops_the_delete_before_anything_is_removed(folders) -> None:
    folders.research("20261218-100000_bees", "Bees", {"https://bees.com": ["Bees make honey."]})
    (folders.runs / "20261218-090000_broken.json").write_text("{not json", encoding="utf-8")
    before = len(folders.items())
    past = next(p for p in list_research(folders.runs, folders.reports) if p.topic == "Bees")

    with pytest.raises(DeleteError, match="20261218-090000_broken.json"):
        delete_research(past, kb=folders.kb, runs_dir=folders.runs, pages_dir=folders.pages)

    assert len(folders.items()) == before and past.run_file.exists() and past.reports[0].exists()


def test_deleting_the_last_research_empties_the_knowledge_base(folders) -> None:
    folders.research("20261218-100000_owls", "Owls", {"https://owls.com": ["Owls hunt at night."]})
    folders.delete("20261218-100000_owls")
    assert folders.items() == [] and list(folders.runs.iterdir()) == [] and folders.page_files() == []


# --- The command: .\agent delete <number|words> ------------------------------------------

def run_delete(folders, choice: str, answer: str = "y", yes: bool = False, server_running: bool = False):
    said: list[str] = []
    asked: list[str] = []

    def ask_user(prompt: str) -> str:
        asked.append(prompt)
        return answer

    from research_agent.cli import delete_command
    code = delete_command(choice, yes, said.append, ask_user, kb=folders.kb, runs_dir=folders.runs,
                          reports_dir=folders.reports, pages_dir=folders.pages, server_running=server_running)
    return code, "\n".join(said), asked


def test_the_command_asks_first_and_deletes_on_yes(folders) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    code, said, asked = run_delete(folders, "frogs", answer="y")
    assert asked == ["Are you sure? This cannot be undone. [y/N] "]
    assert code == 0 and "Research 1: Frogs" in said and "Deleted 'Frogs': 1 notes" in said
    assert list(folders.runs.iterdir()) == [] and folders.items() == []


@pytest.mark.parametrize("answer", ["", "n", "no", "maybe"])
def test_the_command_deletes_nothing_unless_the_answer_is_yes(folders, answer) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    before = len(folders.items())
    code, said, _ = run_delete(folders, "1", answer=answer)
    assert code == 1 and said.endswith("Not deleted.")
    assert len(folders.items()) == before and len(list(folders.runs.iterdir())) == 1


def test_the_command_with_yes_does_not_ask(folders) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    code, _, asked = run_delete(folders, "1", yes=True)
    assert code == 0 and asked == []


def test_the_command_refuses_while_the_web_server_runs(folders) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    code, said, asked = run_delete(folders, "1", server_running=True)
    assert code == 1 and "web server is running" in said and asked == []
    assert len(list(folders.runs.iterdir())) == 1


def test_the_command_says_when_nothing_matches(folders) -> None:
    code, said, asked = run_delete(folders, "dragons")
    assert code == 1 and "No saved research matches 'dragons'" in said and asked == []


# --- The server: DELETE /api/topics/{name} ------------------------------------------------

def api_client(folders, runner=None, run_in_thread: bool = False):
    from fastapi.testclient import TestClient

    from research_agent.api.app import create_app
    from research_agent.api.jobs import JobManager

    jobs = JobManager(runner or (lambda topic, questions, pages, progress: {}), run_in_thread=run_in_thread)
    app = create_app(jobs, runs_dir=folders.runs, reports_dir=folders.reports, pages_dir=folders.pages,
                     knowledge_base=lambda: folders.kb)
    return log_in(TestClient(app)), jobs


def test_the_server_deletes_a_research(folders) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    folders.research("20261218-110000_toads", "Toads", {"https://toads.com": ["Toads are frogs too."]})
    client, _ = api_client(folders)

    response = client.delete("/api/topics/20261218-100000_frogs")

    assert response.status_code == 200
    body = response.json()
    assert body["topic"] == "Frogs" and body["notes_removed"] == 1 and body["passages_removed"] > 0
    assert body["reports"] == ["20261218-100000_frogs.md"] and body["pages_removed"] == 1
    assert [t["topic"] for t in client.get("/api/topics").json()] == ["Toads"]
    assert client.get("/api/topics/20261218-100000_frogs").status_code == 404


@pytest.mark.parametrize("name", ["..%2F.env", "..%5C.env", "C:%5Cx", "nope", "20261218-100000_frogs.json", "%20"])
def test_the_server_refuses_unsafe_or_unknown_names(folders, name) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    (folders.runs.parent / ".env").write_text("SECRET=1", encoding="utf-8")
    client, _ = api_client(folders)

    response = client.delete(f"/api/topics/{name}")

    assert response.status_code in (404, 405)
    assert (folders.runs.parent / ".env").exists() and len(list(folders.runs.iterdir())) == 1


def test_the_server_refuses_while_research_is_running(folders) -> None:
    import threading
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    release = threading.Event()

    def slow_runner(topic, questions, pages, progress):
        release.wait(5)
        return {}

    client, jobs = api_client(folders, runner=slow_runner, run_in_thread=True)
    client.post("/api/research", json={"topic": "newts", "questions": 1, "pages": 1})
    try:
        response = client.delete("/api/topics/20261218-100000_frogs")
    finally:
        release.set()
    assert response.status_code == 409 and "still running" in response.json()["detail"]
    assert len(list(folders.runs.iterdir())) == 1


def test_the_server_reports_an_unreadable_run_and_deletes_nothing(folders) -> None:
    folders.research("20261218-100000_frogs", "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    (folders.runs / "20261218-090000_broken.json").write_text("{not json", encoding="utf-8")
    client, _ = api_client(folders)

    response = client.delete("/api/topics/20261218-100000_frogs")

    assert response.status_code == 409 and "can't be read" in response.json()["detail"]
    assert (folders.runs / "20261218-100000_frogs.json").exists()
