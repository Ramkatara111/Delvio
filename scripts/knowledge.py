r"""Add research runs to the knowledge base, or show what it holds (D-044).

    .\.venv\Scripts\python.exe -m scripts.knowledge add data\runs\<file>.json [more files]
    .\.venv\Scripts\python.exe -m scripts.knowledge add --all
    .\.venv\Scripts\python.exe -m scripts.knowledge stats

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
    args = parser.parse_args()

    from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)

    if args.command == "stats":
        kb = KnowledgeBase()
        print(f"Knowledge base: {config.KNOWLEDGE_DIR}")
        print(f"Stored: {kb.counts()}  (total {kb.count()})")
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


if __name__ == "__main__":
    sys.exit(main())
