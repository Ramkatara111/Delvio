"""Save and load the full text of pages the agent read (D-041).

The knowledge base (Phase 4) stores chunks of each page's full text next to
the notes. Research runs only keep the notes (run_store.py), so the page
text is saved separately: one JSON file per page in data/pages/, named from
its URL. A page used by several runs is stored once (the latest download
wins), and run files stay small.

    from research_agent.agent.page_store import save_pages, load_page
    save_pages(researcher.pages_used(result))
    page = load_page("https://en.wikipedia.org/wiki/DeepSeek")   # Page or None
"""
import hashlib
import json
import logging
from dataclasses import asdict, fields
from pathlib import Path

from research_agent import config
from research_agent.tools.fetch import Page

logger = logging.getLogger(__name__)

PAGE_FORMAT_VERSION = 1


def page_file_name(url: str) -> str:
    """A safe, fixed-length file name for a URL, e.g. '3f2a9c0d1b7e4a56.json'.

    URLs contain characters Windows doesn't allow in file names (? : /), so
    the name is the start of the URL's SHA-1 "hash": a fingerprint of the
    text that is always the same for the same URL.
    """
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16] + ".json"


def save_page(page: Page, folder: Path = config.PAGES_DIR) -> Path:
    """Save one page (all its fields, including the full text). Returns the path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / page_file_name(page.final_url)
    data = {"format_version": PAGE_FORMAT_VERSION, **asdict(page)}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def save_pages(pages: list[Page], folder: Path = config.PAGES_DIR) -> int:
    """Save several pages; returns how many were saved."""
    for page in pages:
        save_page(page, folder)
    logger.info("saved %d page(s) to %s", len(pages), folder)
    return len(pages)


def load_page(url: str, folder: Path = config.PAGES_DIR) -> Page | None:
    """The saved page for `url` (its final address), or None if there is none."""
    path = folder / page_file_name(url)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    names = {f.name for f in fields(Page)}
    return Page(**{key: value for key, value in data.items() if key in names})
