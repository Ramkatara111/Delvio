"""Deleting a website account (D-099): made-up users only, in the test folders conftest.py sets up."""
import chromadb
import pytest

from research_agent import config
from research_agent.accounts import UserStore
from research_agent.api.spaces import collection_name, user_folder
from research_agent.cli import delete_user_command
from research_agent.limits import QUESTION, DailyLimits


@pytest.fixture
def world():
    """Two accounts, each with a research file and knowledge-base items; frog has a session and a count."""
    users = UserStore()
    frog, toad = users.sign_up("frog", "test password 123"), users.sign_up("toad", "test password 123")
    client = chromadb.EphemeralClient()
    for user in (frog, toad):
        runs = user_folder(user) / "runs"
        runs.mkdir(parents=True)
        (runs / f"{user.username}.json").write_text("{}", encoding="utf-8")
        kb = client.get_or_create_collection(collection_name(user))
        kb.add(ids=[f"{user.username}-1"], documents=[f"{user.username} notes"], embeddings=[[0.1, 0.2, 0.3]])
    token = users.start_session(frog)
    DailyLimits(users.path).use(frog, QUESTION)
    return users, frog, toad, client, token


def run(name, client, answer="y", yes=False, server_running=False):
    said = []
    code = delete_user_command(name, yes, said.append, lambda prompt: answer,
                               server_running=server_running, client=client)
    return code, "\n".join(said)


def collections(client):
    return {c.name if hasattr(c, "name") else c for c in client.list_collections()}


def test_everything_of_the_account_goes_and_nothing_of_the_other(world):
    users, frog, toad, client, token = world
    code, said = run("frog", client)
    assert code == 0 and "1 research run(s)" in said and "1 knowledge-base item(s)" in said
    assert users.find("frog") is None and users.user_for(token) is None     # no login left
    assert not user_folder(frog).exists() and collection_name(frog) not in collections(client)
    assert users.find("toad") is not None                                    # the other account is untouched
    assert (user_folder(toad) / "runs" / "toad.json").exists()
    assert client.get_collection(collection_name(toad)).count() == 1
    import sqlite3
    with sqlite3.connect(users.path) as db:
        assert db.execute("SELECT COUNT(*) FROM daily_use WHERE user_id = ?", (frog.id,)).fetchone()[0] == 0


def test_a_new_account_never_gets_a_deleted_accounts_number(world):
    users, _, toad, client, _ = world
    run("toad", client)                         # the highest number: SQLite alone would hand it out again
    newt = users.sign_up("newt", "test password 123")
    assert newt.id > toad.id and user_folder(newt) != user_folder(toad)


def test_saying_no_keeps_everything(world):
    users, frog, _, client, _ = world
    code, said = run("frog", client, answer="n")
    assert code == 1 and "Not deleted" in said
    assert users.find("frog") is not None and user_folder(frog).exists()
    assert collection_name(frog) in collections(client)


def test_not_while_the_server_runs(world):
    users, frog, _, client, _ = world
    code, said = run("frog", client, yes=True, server_running=True)
    assert code == 1 and "Stop it first" in said and users.find("frog") is not None


def test_never_the_command_lines_own_account(world, monkeypatch):
    users, _, _, client, _ = world
    monkeypatch.setattr(config, "CLI_USER", "Frog")
    code, said = run("frog", client, yes=True)
    assert code == 1 and "command line's own account" in said and users.find("frog") is not None


def test_an_unknown_name_changes_nothing(world):
    users, _, _, client, _ = world
    code, said = run("salamander", client, yes=True)
    assert code == 1 and "No account called 'salamander'" in said
    assert {u.username for u in users.all_users()} == {"frog", "toad"}


def test_an_account_with_nothing_saved_can_be_deleted(world):
    users, _, _, client, _ = world
    empty = users.sign_up("empty", "test password 123")
    code, said = run("empty", client, yes=True)
    assert code == 0 and "0 research run(s)" in said and users.find("empty") is None
    assert empty.id                                       # never had a folder or a collection: no error
