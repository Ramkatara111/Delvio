"""User accounts (9d, D-094): usernames, password hashes and login sessions in SQLite.

Passwords are never stored: only an **scrypt** hash with a random salt per user.
scrypt is deliberately slow and memory-hungry, so guessing many passwords from a
stolen file would take very long. Logging in hashes the typed password again and
compares the two hashes.

A login gives a **session token**: a long random string the browser keeps in a
cookie and sends with every request. The database stores only a SHA-256 hash of
it, so a copy of the file can't be used to log in as anyone. Sessions expire
after `config.SESSION_DAYS`.

Usage:
    users = UserStore()                       # data/users.db
    user = users.sign_up("ram", "a long password")
    token = users.log_in("ram", "a long password")
    users.user_for(token)                     # -> User, or None if unknown/expired
    users.log_out(token)
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from research_agent import config

USERNAME_PATTERN = re.compile(r"^[a-z0-9_-]{3,30}$")
PASSWORD_MIN = 8
PASSWORD_MAX = 200          # scrypt is slow; a huge "password" could be used to tire the server

# scrypt settings: n = cost (2**14), r = block size, p = parallel. 16 MB of memory per hash,
# about 0.05-0.1 s on this laptop: slow for a guesser, quick enough for one login.
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash BLOB NOT NULL,
    salt BLOB NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    username TEXT NOT NULL,
    at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS retired_ids (
    id INTEGER PRIMARY KEY
);
"""


class AccountError(ValueError):
    """Something the person can fix: a taken name, a too-short password, wrong login."""


@dataclass(frozen=True)
class User:
    id: int
    username: str


def clean_username(name: str) -> str:
    """Usernames are compared in lower case, without spaces at the ends."""
    return name.strip().lower()


def username_problem(name: str) -> str | None:
    """Why this username can't be used, or None."""
    if not USERNAME_PATTERN.match(clean_username(name)):
        return "A username has 3 to 30 characters: letters, digits, - or _."
    return None


def password_problem(password: str) -> str | None:
    """Why this password can't be used, or None."""
    if len(password) < PASSWORD_MIN:
        return f"A password needs at least {PASSWORD_MIN} characters."
    if len(password) > PASSWORD_MAX:
        return f"A password can have at most {PASSWORD_MAX} characters."
    return None


def hash_password(password: str, salt: bytes) -> bytes:
    """The scrypt hash of `password` with `salt`."""
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT)


def hash_token(token: str) -> str:
    """Sessions are stored by the hash of their token, never the token itself."""
    return hashlib.sha256(token.encode("ascii")).hexdigest()


# One fixed salt and hash for unknown usernames: checking a password against it takes as
# long as a real check, so the time taken doesn't reveal which usernames exist.
_DUMMY_SALT = b"\x00" * 16
_DUMMY_HASH = hash_password("not a real password", _DUMMY_SALT)


class UserStore:
    """Accounts and sessions in a SQLite file (config.USERS_FILE by default)."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path or config.USERS_FILE)
        self.clock = clock                       # tests pass a fake clock to expire sessions
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        # A new connection per call: the server answers requests in several threads.
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    # --- accounts ---------------------------------------------------------

    def sign_up(self, username: str, password: str) -> User:
        """Create an account; raises AccountError if the name or password can't be used."""
        problem = username_problem(username) or password_problem(password)
        if problem:
            raise AccountError(problem)
        name = clean_username(username)
        salt = secrets.token_bytes(16)
        try:
            with closing(self._connect()) as db, db:
                # Never the number of a deleted account: folders and knowledge bases are named
                # after it (user-3, research_user_3), so a new user must not inherit one (D-099).
                new_id = db.execute("SELECT MAX(COALESCE((SELECT MAX(id) FROM users), 0), "
                                    "COALESCE((SELECT MAX(id) FROM retired_ids), 0)) + 1").fetchone()[0]
                db.execute(
                    "INSERT INTO users (id, username, password_hash, salt, created) VALUES (?, ?, ?, ?, ?)",
                    (new_id, name, hash_password(password, salt), salt, self.clock()))
        except sqlite3.IntegrityError:
            raise AccountError("That username is taken. Pick another one.") from None
        return User(new_id, name)

    def find(self, username: str) -> User | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT id, username FROM users WHERE username = ?",
                             (clean_username(username),)).fetchone()
        return User(*row) if row else None

    def all_users(self) -> list[User]:
        with closing(self._connect()) as db:
            return [User(*row) for row in db.execute("SELECT id, username FROM users ORDER BY username")]

    def set_password(self, username: str, password: str) -> None:
        """The owner's reset for a forgotten password; also logs that user out everywhere."""
        problem = password_problem(password)
        if problem:
            raise AccountError(problem)
        user = self.find(username)
        if user is None:
            raise AccountError(f"No user called {clean_username(username)!r}.")
        salt = secrets.token_bytes(16)
        with closing(self._connect()) as db, db:
            db.execute("UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
                       (hash_password(password, salt), salt, user.id))
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user.id,))

    def delete(self, username: str) -> None:
        """Remove the account, its sessions and its daily counts; its number is never used again.
        Its research is removed by the caller first (cli.py users delete)."""
        user = self.find(username)
        if user is None:
            raise AccountError(f"No user called {clean_username(username)!r}.")
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user.id,))
            db.execute("DELETE FROM login_failures WHERE username = ?", (user.username,))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'daily_use'").fetchone():
                db.execute("DELETE FROM daily_use WHERE user_id = ?", (user.id,))
            db.execute("INSERT OR IGNORE INTO retired_ids (id) VALUES (?)", (user.id,))
            db.execute("DELETE FROM users WHERE id = ?", (user.id,))

    # --- logging in -------------------------------------------------------

    def check_password(self, username: str, password: str) -> User:
        """The user if the password is right; raises AccountError (the same message either way) if not."""
        name = clean_username(username)
        wrong = AccountError("Wrong username or password.")
        if self._locked(name):
            raise AccountError(f"Too many wrong passwords. Try again in {config.LOGIN_LOCK_MINUTES} minutes.")
        if len(password) > PASSWORD_MAX:
            raise wrong
        with closing(self._connect()) as db:
            row = db.execute("SELECT id, username, password_hash, salt FROM users WHERE username = ?",
                             (name,)).fetchone()
        if row is None:
            hmac.compare_digest(hash_password(password, _DUMMY_SALT), _DUMMY_HASH)  # same time as a real check
            self._record_failure(name)
            raise wrong
        user_id, stored_name, stored_hash, salt = row
        # compare_digest takes the same time however many bytes match, so timing reveals nothing.
        if not hmac.compare_digest(hash_password(password, salt), stored_hash):
            self._record_failure(name)
            raise wrong
        self._clear_failures(name)
        return User(user_id, stored_name)

    def log_in(self, username: str, password: str) -> str:
        """Check the password and start a session; returns its token (for the cookie)."""
        user = self.check_password(username, password)
        return self.start_session(user)

    def start_session(self, user: User) -> str:
        token = secrets.token_urlsafe(32)        # 256 random bits: impossible to guess
        expires = self.clock() + config.SESSION_DAYS * 86400
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE expires < ?", (self.clock(),))   # tidy up old ones
            db.execute("INSERT INTO sessions (token_hash, user_id, expires) VALUES (?, ?, ?)",
                       (hash_token(token), user.id, expires))
        return token

    def user_for(self, token: str | None) -> User | None:
        """The logged-in user for a session token, or None if it's unknown or expired."""
        if not token or len(token) > 100:
            return None
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT users.id, users.username, sessions.expires FROM sessions "
                "JOIN users ON users.id = sessions.user_id WHERE sessions.token_hash = ?",
                (hash_token(token),)).fetchone()
        if row is None or row[2] < self.clock():
            return None
        return User(row[0], row[1])

    def log_out(self, token: str | None) -> None:
        if not token:
            return
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))

    # --- slowing down password guessing ------------------------------------

    def _locked(self, name: str) -> bool:
        since = self.clock() - config.LOGIN_LOCK_MINUTES * 60
        with closing(self._connect()) as db:
            (count,) = db.execute("SELECT COUNT(*) FROM login_failures WHERE username = ? AND at > ?",
                                  (name, since)).fetchone()
        return count >= config.LOGIN_MAX_FAILURES

    def _record_failure(self, name: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO login_failures (username, at) VALUES (?, ?)", (name[:40], self.clock()))
            db.execute("DELETE FROM login_failures WHERE at < ?", (self.clock() - 86400,))

    def _clear_failures(self, name: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM login_failures WHERE username = ?", (name,))
