"""Move the research saved before accounts into one account (9d, D-095).

Before accounts, all research lived in shared folders (data/runs, reports/,
data/pages, data/library.json) and one knowledge-base collection ("research").
`claim_research` copies all of it into one user's space:

1. check first: nothing to move, or a file in the account with the same name but
   different contents, stops it before anything is copied;
2. copy the files, and the knowledge-base items with their saved embeddings
   (no re-embedding: no quota, no download);
3. check the copy: every file byte for byte, every knowledge-base id present;
4. only then put the old files in a backup folder and rename the old collection,
   so nothing is lost if something turns out wrong later.

A copy interrupted half-way leaves the old research where it was; running it
again skips what was already copied.
"""
from __future__ import annotations

import filecmp
import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

BACKUP_COLLECTION = "research_backup_before_accounts"
BATCH = 500        # knowledge-base items read and written at a time


class ClaimError(RuntimeError):
    """The research can't be moved; nothing was changed."""


@dataclass
class Folders:
    """A set of research folders: the old shared ones, or one account's."""

    runs: Path
    reports: Path
    pages: Path
    library: Path       # library.json: shown names and pins (D-085)


@dataclass
class ClaimResult:
    runs: int = 0
    reports: int = 0
    pages: int = 0
    library: bool = False
    passages: int = 0
    skipped: int = 0                     # files already in the account, identical
    backup: Path | None = None
    moved: list[tuple[Path, Path]] = field(default_factory=list)   # (old place, its copy)


def files_to_claim(old: Folders, new: Folders) -> list[tuple[Path, Path]]:
    """Every old file with the place its copy goes: runs, reports, pages, then library.json."""
    pairs = [(path, new.runs / path.name) for path in sorted(old.runs.glob("*.json"))]
    pairs += [(path, new.reports / path.name) for path in sorted(old.reports.glob("*.md"))]
    pairs += [(path, new.pages / path.name) for path in sorted(old.pages.glob("*.json"))]
    if old.library.exists():
        pairs.append((old.library, new.library))
    return pairs


def check_before(pairs: list[tuple[Path, Path]], old_kb, backup: Path, backup_collection_exists: bool) -> None:
    """Raise ClaimError if the move can't be done safely; changes nothing."""
    if not pairs and old_kb.collection.count() == 0:
        raise ClaimError("there is no old research to move")
    clashes = [new.name for old, new in pairs if new.exists() and not filecmp.cmp(old, new, shallow=False)]
    if clashes:
        raise ClaimError(f"the account already has different files with the same names: {', '.join(clashes[:5])}")
    if backup.exists() and any(backup.iterdir()):
        raise ClaimError(f"the backup folder {backup} already has files: move or delete it first")
    if backup_collection_exists:
        raise ClaimError(f"an old backup collection {BACKUP_COLLECTION!r} already exists in the knowledge base")


def copy_files(pairs: list[tuple[Path, Path]], old: Folders, result: ClaimResult) -> None:
    """Copy each old file to its new place, and count them by kind."""
    for old_file, new_file in pairs:
        if new_file.exists():     # identical (checked before): copied by an earlier, interrupted try
            result.skipped += 1
        else:
            new_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old_file, new_file)
        if old_file == old.library:
            result.library = True
        elif old_file.parent == old.runs:
            result.runs += 1
        elif old_file.parent == old.reports:
            result.reports += 1
        else:
            result.pages += 1


def copy_knowledge(old_kb, new_kb) -> int:
    """Copy every item (text, labels and embedding) of the old collection; returns how many."""
    total = old_kb.collection.count()
    for offset in range(0, total, BATCH):
        got = old_kb.collection.get(limit=BATCH, offset=offset, include=["embeddings", "documents", "metadatas"])
        new_kb.collection.upsert(ids=got["ids"], embeddings=got["embeddings"],
                                 documents=got["documents"], metadatas=got["metadatas"])
    return total


def check_copy(pairs: list[tuple[Path, Path]], old_kb, new_kb) -> None:
    """Raise ClaimError unless every file and every knowledge-base item arrived."""
    bad = [new.name for old, new in pairs if not (new.exists() and filecmp.cmp(old, new, shallow=False))]
    if bad:
        raise ClaimError(f"these files did not copy correctly: {', '.join(bad[:5])}")
    old_ids = set(old_kb.collection.get(include=[])["ids"])
    new_ids = set(new_kb.collection.get(include=[])["ids"])
    missing = old_ids - new_ids
    if missing:
        raise ClaimError(f"{len(missing)} knowledge-base items did not copy")


def move_to_backup(pairs: list[tuple[Path, Path]], old: Folders, backup: Path) -> None:
    """Put the old files in the backup folder, keeping their folder names."""
    for old_file, _ in pairs:
        part = "library.json" if old_file == old.library else f"{old_file.parent.name}/{old_file.name}"
        target = backup / part
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(old_file, target)


def claim_research(old: Folders, new: Folders, old_kb, new_kb, backup: Path) -> ClaimResult:
    """Copy the old shared research into an account, check it, then back the old copy up.

    `old_kb` / `new_kb` are KnowledgeBase objects (the old "research" collection and
    the account's own); `backup` is the folder the old files are moved to at the end.
    Raises ClaimError (nothing changed) if it can't be done safely.
    """
    pairs = files_to_claim(old, new)
    client = old_kb.client
    names = {c.name for c in client.list_collections()}
    check_before(pairs, old_kb, backup, BACKUP_COLLECTION in names)

    result = ClaimResult(backup=backup, moved=pairs)
    copy_files(pairs, old, result)
    result.passages = copy_knowledge(old_kb, new_kb)
    check_copy(pairs, old_kb, new_kb)

    move_to_backup(pairs, old, backup)
    old_kb.collection.modify(name=BACKUP_COLLECTION)   # kept, not deleted: the backup of the old knowledge base
    logger.info("claimed %d runs, %d reports, %d pages, %d passages; old files in %s",
                result.runs, result.reports, result.pages, result.passages, backup)
    return result
