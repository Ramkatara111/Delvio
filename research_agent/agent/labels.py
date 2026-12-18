"""Shown names and pins of saved research (D-085).

A small JSON file, data/library.json, like a sticky note next to the filing
cabinet: it only says how to SHOW a research. The run file, reports and
knowledge base keep the run name as their label and are never renamed.

    {"20261218-134911_how-do-heat-pumps-work": {"title": "Heat pumps (for Ram)", "pinned": true}}

No entry means "the original title, not pinned". The file is written to a
temporary file first and then swapped in, so a crash can't leave half a file.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from research_agent import config

logger = logging.getLogger(__name__)


class LabelError(ValueError):
    """A name that can't be used, or a library file that can't be read."""


class LabelFileError(LabelError):
    """data/library.json exists but can't be read: the user must fix or remove it."""


@dataclass
class Label:
    """How one research is shown: its new title (None = the original) and whether it is pinned."""
    title: str | None = None
    pinned: bool = False


def clean_title(title: str) -> str:
    """The title with spaces tidied; raises LabelError if empty or too long."""
    title = " ".join(title.split())           # no leading, trailing or doubled spaces, no line breaks
    if not title:
        raise LabelError("The name can't be empty.")
    if len(title) > config.TITLE_MAX_CHARS:
        raise LabelError(f"The name is too long (at most {config.TITLE_MAX_CHARS} characters).")
    return title


class LabelStore:
    """Reads and writes data/library.json. Tests pass a file in a temporary folder."""

    def __init__(self, path: Path | None = None):
        self.path = path or config.LIBRARY_FILE

    def all(self) -> dict[str, Label]:
        """Every saved name and pin, by run name. Raises LabelError if the file is broken
        (never silently treated as empty: the next save would wipe every name)."""
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {run: Label(title=entry.get("title"), pinned=bool(entry.get("pinned", False)))
                    for run, entry in data.items()}
        except (OSError, ValueError, AttributeError) as error:
            raise LabelFileError(f"{self.path.name} can't be read ({error}). Fix or remove it.") from error

    def get(self, run_name: str) -> Label:
        """How one research is shown (the defaults if it has no entry)."""
        return self.all().get(run_name, Label())

    def rename(self, run_name: str, title: str, original: str) -> Label:
        """Show `run_name` as `title`. Giving it its original title again removes the new name."""
        labels = self.all()
        label = labels.get(run_name, Label())
        title = clean_title(title)
        label.title = None if title == " ".join(original.split()) else title
        labels[run_name] = label
        self._save(labels)
        return label

    def set_pinned(self, run_name: str, pinned: bool) -> Label:
        """Pin or unpin one research."""
        labels = self.all()
        label = labels.get(run_name, Label())
        label.pinned = pinned
        labels[run_name] = label
        self._save(labels)
        return label

    def forget(self, run_name: str) -> bool:
        """Remove a deleted research's name and pin; True if it had any."""
        labels = self.all()
        if run_name not in labels:
            return False
        del labels[run_name]
        self._save(labels)
        return True

    def _save(self, labels: dict[str, Label]) -> None:
        """Write every entry that still says something, safely (temporary file, then swap)."""
        data = {}
        for run, label in sorted(labels.items()):
            entry = {}
            if label.title:
                entry["title"] = label.title
            if label.pinned:
                entry["pinned"] = True
            if entry:                          # "original title, not pinned" needs no entry
                data[run] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.path)       # one step: the old file or the new one, never half
        logger.info("library labels saved: %d entr%s", len(data), "y" if len(data) == 1 else "ies")
