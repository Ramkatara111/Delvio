"""Tests for user accounts (research_agent/accounts.py, 9d, D-094).

Every test uses its own users.db in a temporary folder (tests/conftest.py).
"""
import sqlite3

import pytest

from research_agent import config
from research_agent.accounts import AccountError, UserStore, hash_token


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def users(tmp_path, clock):
    return UserStore(tmp_path / "users.db", clock=clock)


def test_sign_up_then_log_in_and_out(users):
    user = users.sign_up("Ram_K", "correct horse battery")
    assert user.username == "ram_k"                          # names are kept in lower case
    token = users.log_in("  RAM_K ", "correct horse battery")
    assert users.user_for(token) == user
    users.log_out(token)
    assert users.user_for(token) is None


def test_the_password_is_never_stored(users, tmp_path):
    users.sign_up("ram", "correct horse battery")
    users.log_in("ram", "correct horse battery")
    raw = (tmp_path / "users.db").read_bytes()
    assert b"correct horse battery" not in raw
    with sqlite3.connect(tmp_path / "users.db") as db:
        stored_hash, salt = db.execute("SELECT password_hash, salt FROM users").fetchone()
    assert len(stored_hash) == 32 and len(salt) == 16


def test_same_password_gives_different_hashes(users, tmp_path):
    users.sign_up("ann", "same password 123")
    users.sign_up("bob", "same password 123")
    with sqlite3.connect(tmp_path / "users.db") as db:
        hashes = [row[0] for row in db.execute("SELECT password_hash FROM users")]
    assert hashes[0] != hashes[1]                             # a random salt per user


def test_session_tokens_are_stored_only_as_hashes(users, tmp_path):
    users.sign_up("ram", "correct horse battery")
    token = users.log_in("ram", "correct horse battery")
    with sqlite3.connect(tmp_path / "users.db") as db:
        stored = [row[0] for row in db.execute("SELECT token_hash FROM sessions")]
    assert stored == [hash_token(token)] and token not in stored


@pytest.mark.parametrize("name, password, problem", [
    ("ab", "long enough pw", "3 to 30 characters"),
    ("ram katara", "long enough pw", "3 to 30 characters"),      # no spaces
    ("<script>", "long enough pw", "3 to 30 characters"),
    ("ram", "short", "at least 8"),
    ("ram", "x" * 201, "at most 200"),
])
def test_unusable_names_and_passwords_are_refused(users, name, password, problem):
    with pytest.raises(AccountError, match=problem):
        users.sign_up(name, password)
    assert users.all_users() == []


def test_a_taken_name_is_refused_whatever_its_case(users):
    users.sign_up("ram", "correct horse battery")
    with pytest.raises(AccountError, match="taken"):
        users.sign_up("RAM", "another password 1")


def test_wrong_password_and_unknown_user_get_the_same_message(users):
    users.sign_up("ram", "correct horse battery")
    with pytest.raises(AccountError) as wrong_password:
        users.log_in("ram", "wrong password!!")
    with pytest.raises(AccountError) as unknown_user:
        users.log_in("nobody", "wrong password!!")
    assert str(wrong_password.value) == str(unknown_user.value) == "Wrong username or password."


def test_sessions_expire(users, clock):
    users.sign_up("ram", "correct horse battery")
    token = users.log_in("ram", "correct horse battery")
    clock.now += config.SESSION_DAYS * 86400 - 1
    assert users.user_for(token) is not None
    clock.now += 2
    assert users.user_for(token) is None


def test_made_up_and_empty_tokens_are_nobody(users):
    users.sign_up("ram", "correct horse battery")
    users.log_in("ram", "correct horse battery")
    for token in [None, "", "guess", "x" * 5000, "' OR 1=1 --"]:
        assert users.user_for(token) is None


def test_too_many_wrong_passwords_lock_the_name_for_a_while(users, clock):
    users.sign_up("ram", "correct horse battery")
    for _ in range(config.LOGIN_MAX_FAILURES):
        with pytest.raises(AccountError, match="Wrong"):
            users.log_in("ram", "a wrong guess!")
    with pytest.raises(AccountError, match="Too many"):
        users.log_in("ram", "correct horse battery")          # even the right password waits
    clock.now += config.LOGIN_LOCK_MINUTES * 60 + 1
    assert users.log_in("ram", "correct horse battery")


def test_the_owner_can_reset_a_password_which_logs_the_user_out(users):
    users.sign_up("ram", "forgotten password")
    token = users.log_in("ram", "forgotten password")
    users.set_password("ram", "a brand new password")
    assert users.user_for(token) is None                      # old sessions end
    with pytest.raises(AccountError):
        users.log_in("ram", "forgotten password")
    assert users.log_in("ram", "a brand new password")
    with pytest.raises(AccountError, match="No user"):
        users.set_password("nobody", "a brand new password")


def test_accounts_survive_a_restart(tmp_path, clock):
    UserStore(tmp_path / "users.db", clock=clock).sign_up("ram", "correct horse battery")
    again = UserStore(tmp_path / "users.db", clock=clock)
    assert again.log_in("ram", "correct horse battery")


# --- the owner's command: .\agent users ------------------------------------------

def run_users(*argv, passwords=()):
    from research_agent.cli import main
    said, typed = [], list(passwords)
    code = main(["users", *argv], say=said.append, ask_password=lambda prompt: typed.pop(0))
    return code, " ".join(said)


def test_users_command_lists_and_resets_without_showing_the_password():
    store = UserStore()                                  # the test's own users.db (conftest)
    store.sign_up("ram", "forgotten password")
    assert run_users() == (0, "1 account(s): ram")
    code, said = run_users("reset", "RAM", passwords=["new password 123", "new password 123"])
    assert code == 0 and "New password set for ram" in said and "new password 123" not in said
    assert store.log_in("ram", "new password 123")


def test_users_reset_refuses_mismatches_short_passwords_and_unknown_names():
    UserStore().sign_up("ram", "forgotten password")
    assert run_users("reset", "ram", passwords=["new password 1", "new password 2"])[0] == 1
    code, said = run_users("reset", "ram", passwords=["short", "short"])
    assert code == 1 and "at least 8" in said
    assert run_users("reset", "nobody")[0] == 1
    assert UserStore().log_in("ram", "forgotten password")        # nothing changed
