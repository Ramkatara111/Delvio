"""Each user's own data on the website (9d, D-094): a "space" per account.

A space is one user's filing cabinet:

    data/users/user-<id>/runs/        their research runs
    data/users/user-<id>/reports/     their reports
    data/users/user-<id>/pages/       the page texts their research read
    data/users/user-<id>/library.json their shown names and pins
    ChromaDB collection research_user_<id> (in data/knowledge/)   their knowledge base

plus their chat conversations and the function that researches into their folders.
Every endpoint finds the logged-in user's space and works only inside it, so one
user's request can't even see another user's files or passages.

The folder name comes from the user's number in users.db, never from anything the
browser sends.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from research_agent import config
from research_agent.accounts import User
from research_agent.agent.labels import LabelStore
from research_agent.api.chat import ChatStore


class LazyKnowledgeBase:
    """Opens a knowledge base on first use (loading it is slow) and then shares it."""

    def __init__(self, make: Callable[[], Any] | None = None) -> None:
        self._make = make
        self._kb = None
        self._lock = threading.Lock()

    def __call__(self):
        with self._lock:
            if self._kb is None:
                if self._make is None:
                    from research_agent.knowledge.store import KnowledgeBase
                    self._kb = KnowledgeBase()
                else:
                    self._kb = self._make()
            return self._kb


# Kept under its old name for code and tests that use it.
SharedKnowledgeBase = LazyKnowledgeBase


def make_research_runner(knowledge_base, runs_dir: Path | None = None, pages_dir: Path | None = None,
                         reports_dir: Path | None = None):
    """The real job runner: research + knowledge base + report (D-055) into the given
    folders (a user's own, D-094), summed up as JSON."""

    def run(topic: str, questions: int, pages: int, progress) -> dict:
        from research_agent.agent.orchestrator import research_and_report
        done = research_and_report(topic, questions=questions, pages=pages, progress=progress, kb=knowledge_base(),
                                   runs_dir=runs_dir, pages_dir=pages_dir, reports_dir=reports_dir)
        outcome, added = done.outcome, done.outcome.added
        return {
            "topic": outcome.result.topic,
            "run_name": outcome.run_file.stem,
            "sources": len(outcome.result.sources),
            "notes_added": added.notes if added else 0,
            "chunks_added": added.chunks if added else 0,
            "report_name": done.report_file.stem if done.report_file else None,
            "summary": [point.text for point in done.report.summary] if done.report else [],
            "cost": done.cost.describe() if done.cost else "",
        }

    return run


@dataclass
class Space:
    """One user's data: folders, names and pins, knowledge base, chats, research runner."""

    runs_dir: Path
    reports_dir: Path
    pages_dir: Path
    labels: LabelStore
    knowledge_base: Callable[[], Any]
    chats: ChatStore
    runner: Callable | None = None       # None: the JobManager's own runner (tests)


def collection_name(user: User) -> str:
    """The user's ChromaDB collection; from their number, never from browser input."""
    return f"research_user_{int(user.id)}"


def user_folder(user: User, root: Path | None = None) -> Path:
    """The user's folder, data/users/user-<id>/ (holds runs/, reports/, pages/, library.json)."""
    return Path(root or config.USERS_DATA_DIR) / f"user-{int(user.id)}"


class Spaces:
    """Finds (and on first use makes) the space of each user, and keeps it while the server runs."""

    def __init__(self, root: Path | None = None, make_knowledge_base: Callable[[User, Path], Any] | None = None,
                 llm=None, shared: Space | None = None) -> None:
        self.root = root                             # None: config.USERS_DATA_DIR, read when used
        self.make_knowledge_base = make_knowledge_base or _real_knowledge_base
        self.llm = llm                               # tests pass a fake Gemini for the chats
        self.shared = shared                         # tests only: one space for everybody (Spaces.single)
        self._spaces: dict[int, Space] = {}
        self._lock = threading.Lock()

    @classmethod
    def single(cls, space: Space) -> "Spaces":
        """FOR TESTS ONLY: every user gets the same space (older tests that pass folders)."""
        return cls(shared=space)

    def folder(self, user: User) -> Path:
        return user_folder(user, self.root)

    def get(self, user: User) -> Space:
        if self.shared is not None:
            return self.shared
        with self._lock:
            if user.id not in self._spaces:
                self._spaces[user.id] = self._make(user)
            return self._spaces[user.id]

    def _make(self, user: User) -> Space:
        root = self.folder(user)
        runs, reports, pages = root / "runs", root / "reports", root / "pages"
        for folder in (runs, reports, pages):
            folder.mkdir(parents=True, exist_ok=True)
        knowledge_base = LazyKnowledgeBase(lambda: self.make_knowledge_base(user, pages))
        return Space(
            runs_dir=runs, reports_dir=reports, pages_dir=pages,
            labels=LabelStore(root / "library.json"),
            knowledge_base=knowledge_base,
            chats=ChatStore(knowledge_base, llm=self.llm),
            runner=make_research_runner(knowledge_base, runs, pages, reports),
        )


def _real_knowledge_base(user: User, pages_dir: Path):
    from research_agent.knowledge.store import KnowledgeBase
    return KnowledgeBase(path=config.KNOWLEDGE_DIR, collection_name=collection_name(user), pages_dir=pages_dir)
