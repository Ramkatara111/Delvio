"""Moving the research saved before accounts into one account (9d, D-095).

Everything here is made-up research in each test's temporary folders (tests/conftest.py
points every data folder there) with a ChromaDB in the temporary folder: the real
research is never touched.
"""
import json

import chromadb
import pytest

from research_agent import claim as claim_module
from research_agent import config
from research_agent.accounts import UserStore
from research_agent.agent.page_store import save_page
from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import QuestionFindings, ResearchResult
from research_agent.agent.run_store import run_to_dict
from research_agent.api.spaces import collection_name, user_folder
from research_agent.claim import BACKUP_COLLECTION, ClaimError, Folders, claim_research
from research_agent.cli import claim_command, main
from research_agent.knowledge.chunking import count_words
from research_agent.knowledge.store import KnowledgeBase
from tests.test_delete import saved_page
from tests.test_store import FakeEmbedder
from tests.test_synthesis import page


class OldResearch:
    """The shared folders and knowledge base from before accounts, with made-up research."""

    def __init__(self, tmp_path):
        self.client = chromadb.PersistentClient(path=str(tmp_path / "knowledge"))
        self.old = Folders(config.RUNS_DIR, config.REPORTS_DIR, config.PAGES_DIR, config.LIBRARY_FILE)
        for folder in (self.old.runs, self.old.reports, self.old.pages):
            folder.mkdir(parents=True, exist_ok=True)
        self.kb = KnowledgeBase(client=self.client, embedder=FakeEmbedder(), pages_dir=self.old.pages,
                                chunk_length=count_words, collection_name=config.KNOWLEDGE_COLLECTION)
        self.users = UserStore()
        self.user = self.users.sign_up("ram", "test password 123")
        folder = user_folder(self.user)
        self.new = Folders(folder / "runs", folder / "reports", folder / "pages", folder / "library.json")

    def research(self, name, topic, url):
        result = ResearchResult(topic=topic, findings=[QuestionFindings(
            sub_question=SubQuestion(question=f"About {topic}?", search_query=topic),
            pages=[page(url, "high", f"{topic} are described here.")])])
        (self.old.runs / f"{name}.json").write_text(json.dumps(run_to_dict(result)), encoding="utf-8")
        (self.old.reports / f"{name}.md").write_text(f"# {topic}", encoding="utf-8")
        save_page(saved_page(url), self.old.pages)
        self.kb.add_run(result, run_name=name)

    def new_kb(self):
        return KnowledgeBase(client=self.client, embedder=FakeEmbedder(), pages_dir=self.new.pages,
                             chunk_length=count_words, collection_name=collection_name(self.user))

    def claim(self):
        return claim_research(self.old, self.new, self.kb, self.new_kb(), config.CLAIM_BACKUP_DIR)

    def old_files(self):
        return sorted(p.name for folder in (self.old.runs, self.old.reports, self.old.pages) for p in folder.iterdir())


@pytest.fixture
def setup(tmp_path):
    made = OldResearch(tmp_path)
    made.research("20261218-100000_frogs", "Frogs", "https://frogs.example")
    made.research("20261218-110000_toads", "Toads", "https://toads.example")
    config.LIBRARY_FILE.write_text(json.dumps({"20261218-100000_frogs": {"title": "My frogs", "pinned": True}}),
                                   encoding="utf-8")
    return made


def test_everything_is_copied_checked_and_the_old_copy_backed_up(setup):
    before = setup.old_files()
    items = setup.kb.collection.count()

    result = setup.claim()

    assert (result.runs, result.reports, result.pages, result.library) == (2, 2, 2, True)
    assert result.passages == items > 0
    new_files = sorted(p.name for f in (setup.new.runs, setup.new.reports, setup.new.pages) for p in f.iterdir())
    assert new_files == before
    assert json.loads(setup.new.library.read_text(encoding="utf-8"))["20261218-100000_frogs"]["pinned"] is True
    assert setup.new_kb().collection.count() == items                   # embeddings copied, nothing re-embedded
    assert setup.old_files() == [] and not config.LIBRARY_FILE.exists()  # old files moved away...
    backup = config.CLAIM_BACKUP_DIR
    assert sorted(p.name for p in (backup / "runs").iterdir()) == ["20261218-100000_frogs.json", "20261218-110000_toads.json"]
    assert (backup / "library.json").exists()                            # ...into the backup, not deleted
    names = {c.name for c in setup.client.list_collections()}
    assert BACKUP_COLLECTION in names and config.KNOWLEDGE_COLLECTION not in names
    assert setup.client.get_collection(BACKUP_COLLECTION).count() == items


def test_the_account_can_search_the_moved_research(setup):
    setup.claim()
    hits = setup.new_kb().search("Are frogs described?", k=4)
    assert hits and {"https://frogs.example", "https://toads.example"} >= set(h.url for h in hits)


def test_nothing_to_move_is_refused(tmp_path):
    made = OldResearch(tmp_path)
    with pytest.raises(ClaimError, match="no old research"):
        made.claim()


def test_a_different_file_with_the_same_name_stops_it_before_anything_changes(setup):
    setup.new.runs.mkdir(parents=True)
    (setup.new.runs / "20261218-100000_frogs.json").write_text("{}", encoding="utf-8")
    before = setup.old_files()
    with pytest.raises(ClaimError, match="different files"):
        setup.claim()
    assert setup.old_files() == before
    assert sorted(p.name for p in setup.new.runs.iterdir()) == ["20261218-100000_frogs.json"]
    assert setup.new_kb().collection.count() == 0


def test_running_it_again_after_an_interruption_skips_what_was_copied(setup):
    setup.new.runs.mkdir(parents=True)
    old_run = setup.old.runs / "20261218-100000_frogs.json"
    (setup.new.runs / old_run.name).write_bytes(old_run.read_bytes())    # copied by the first try
    result = setup.claim()
    assert result.skipped == 1 and result.runs == 2


def test_a_copy_that_lost_items_keeps_the_old_research_where_it_was(setup, monkeypatch):
    monkeypatch.setattr(claim_module, "copy_knowledge", lambda old_kb, new_kb: 0)   # "forgets" every item
    before = setup.old_files()
    with pytest.raises(ClaimError, match="did not copy"):
        setup.claim()
    assert setup.old_files() == before
    assert config.KNOWLEDGE_COLLECTION in {c.name for c in setup.client.list_collections()}
    assert not config.CLAIM_BACKUP_DIR.exists()


def test_a_used_backup_folder_is_refused(setup):
    config.CLAIM_BACKUP_DIR.mkdir(parents=True)
    (config.CLAIM_BACKUP_DIR / "something.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ClaimError, match="backup folder"):
        setup.claim()


# --- the command: .\agent users claim NAME ----------------------------------------------

def run_claim(setup, answer="y", server_running=False, name="ram"):
    said = []
    code = claim_command(name, yes=False, say=said.append, ask_user=lambda prompt: answer,
                         server_running=server_running, client=setup.client)
    return code, "\n".join(said)


def test_the_command_asks_then_moves(setup):
    code, said = run_claim(setup)
    assert code == 0 and "2 research run(s)" in said and "Moved into 'ram': 2 runs" in said
    assert '[command_line]\n    user = "ram"' in said


def test_the_command_moves_nothing_without_a_yes(setup):
    before = setup.old_files()
    code, said = run_claim(setup, answer="")
    assert code == 1 and "Nothing moved" in said and setup.old_files() == before


def test_the_command_refuses_while_the_server_runs_or_for_an_unknown_account(setup):
    before = setup.old_files()
    assert run_claim(setup, server_running=True)[0] == 1
    code, said = run_claim(setup, name="nobody")
    assert code == 1 and "No account called 'nobody'" in said
    assert setup.old_files() == before


# --- the command line working in an account (settings.toml [command_line] user) ----------

def test_the_command_line_lists_the_accounts_research(setup, monkeypatch):
    setup.claim()
    monkeypatch.setattr(config, "CLI_USER", "ram")
    said = []
    assert main(["list"], say=said.append) == 0
    text = "\n".join(said)
    assert "Account: ram" in text and "Frogs" in text and "Toads" in text
    assert config.RUNS_DIR == setup.new.runs and config.KNOWLEDGE_COLLECTION == collection_name(setup.user)


def test_an_unknown_account_in_settings_is_a_setup_problem(setup, monkeypatch):
    monkeypatch.setattr(config, "CLI_USER", "nobody")
    said = []
    assert main(["list"], say=said.append) == 2
    assert "Setup problem" in said[0] and "nobody" in said[0]
