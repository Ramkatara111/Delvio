r"""Add research runs to the knowledge base, or show what it holds (D-044).

    .\.venv\Scripts\python.exe -m scripts.knowledge add data\runs\<file>.json [more files]
    .\.venv\Scripts\python.exe -m scripts.knowledge add --all
    .\.venv\Scripts\python.exe -m scripts.knowledge stats
    .\.venv\Scripts\python.exe -m scripts.knowledge fetch-pages --all     (download pages runs lack; no quota)
    .\.venv\Scripts\python.exe -m scripts.knowledge search "Who founded DeepSeek?" [-k 8] [--notes | --chunks]

Runs locally (embedding model + ChromaDB in data/knowledge/): no API quota.
"""
import argparse
import sys
import time
from pathlib import Path

from research_agent import config
from research_agent.agent.run_store import RunFileError, load_run
from research_agent.logging_setup import setup_logging


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage the knowledge base.")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="add saved research runs")
    add.add_argument("run_files", nargs="*", help="run files (data/runs/*.json)")
    add.add_argument("--all", action="store_true", help="add every run in data/runs/")
    commands.add_parser("stats", help="show how many notes and chunks are stored")
    fetch = commands.add_parser("fetch-pages", help="download the pages of saved runs that have no saved text")
    fetch.add_argument("run_files", nargs="*", help="run files (data/runs/*.json)")
    fetch.add_argument("--all", action="store_true", help="every run in data/runs/")
    search = commands.add_parser("search", help="find the stored chunks and notes closest to a question")
    search.add_argument("question")
    search.add_argument("-k", type=int, default=config.RETRIEVAL_TOP_K, help="how many results")
    only = search.add_mutually_exclusive_group()
    only.add_argument("--notes", action="store_true", help="only notes")
    only.add_argument("--chunks", action="store_true", help="only chunks")
    search.add_argument("--no-grouping", action="store_true", help="don't group near-duplicates (D-047)")
    args = parser.parse_args()

    if args.command == "fetch-pages":
        return fetch_pages(args)

    from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)

    if args.command == "stats":
        kb = KnowledgeBase()
        print(f"Knowledge base: {config.KNOWLEDGE_DIR}")
        print(f"Stored: {kb.counts()}  (total {kb.count()})")
        return 0

    if args.command == "search":
        kb = KnowledgeBase()
        where = {"type": "note"} if args.notes else {"type": "chunk"} if args.chunks else None
        hits = kb.search(args.question, k=args.k, where=where, group_duplicates=not args.no_grouping)
        if not hits:
            print("Nothing found (is the knowledge base empty? see 'stats').")
        for number, hit in enumerate(hits, start=1):
            print(f"{number}. [{hit.score:.2f}] {hit.type}, {hit.metadata.get('reliability', '')} — {hit.title[:70]}")
            print(f"   {hit.text}")
            print(f"   {' | '.join(hit.urls)}")
            for same in hit.similar:
                print(f"   + same fact [{same.score:.2f}]: {same.text[:110]}")
                print(f"     {' | '.join(same.urls)}")
        return 0

    files = sorted(config.RUNS_DIR.glob("*.json")) if args.all else [Path(f) for f in args.run_files]
    if not files:
        print("No run files given (use --all or list files).")
        return 1
    log_file = setup_logging("knowledge-add")
    print(f"Log file: {log_file}")
    kb = KnowledgeBase()
    for path in files:
        try:
            run = load_run(path)
        except RunFileError as error:
            print(f"! skipped {path.name}: {error}")
            continue
        start = time.time()
        added = kb.add_run(run, run_name=path.stem)
        print(f"{path.name}: {added.notes} notes, {added.chunks} chunks from {added.pages_with_text} page(s); "
              f"{len(added.pages_without_text)} page(s) without saved text; {added.copies} exact "
              f"copies stored once ({time.time() - start:.1f}s)")
    print(f"Stored now: {kb.counts()}  (total {kb.count()})")
    return 0


def fetch_pages(args: argparse.Namespace) -> int:
    """Download the missing page texts of saved runs (D-049)."""
    from research_agent.agent.page_store import fetch_missing_pages

    files = sorted(config.RUNS_DIR.glob("*.json")) if args.all else [Path(f) for f in args.run_files]
    if not files:
        print("No run files given (use --all or list files).")
        return 1
    log_file = setup_logging("fetch-pages")
    print(f"Log file: {log_file}")
    urls: list[str] = []
    for path in files:
        try:
            urls += [url for url in load_run(path).source_urls if url not in urls]
        except RunFileError as error:
            print(f"! skipped {path.name}: {error}")
    start = time.time()
    summary = fetch_missing_pages(urls, progress=print)
    print(f"\n{len(summary.saved)} page(s) saved, {len(summary.already)} already saved, "
          f"{len(summary.failed)} failed ({time.time() - start:.0f}s)")
    for url, reason in summary.failed.items():
        print(f"  failed: {url}\n          {reason}")
    print("Next: python -m scripts.knowledge add --all  (adds their chunks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
