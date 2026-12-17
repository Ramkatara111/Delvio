"""Write a Markdown report from a saved research run and print it.

    .\\.venv\\Scripts\\python.exe -m scripts.report data\\runs\\<file>.json

Uses no Tavily searches: it works from a run saved by `scripts.research`
(D-030). It makes about 1 Gemini call per sub-question plus 1 for the
summary. The report is printed (progress goes to stderr, so you can redirect
just the report: `... > report.md`). Saving reports to reports/ is the next
Phase 3 task. A detailed log goes to logs/ (D-032).
"""
import argparse
import sys

from research_agent.agent.run_store import RunFileError, load_run
from research_agent.logging_setup import setup_logging
from research_agent.report.writer import render_markdown, write_report


def progress(message: str) -> None:
    """Progress lines go to stderr, so stdout is only the report."""
    print(message, file=sys.stderr)


def main() -> int:
    """Load a saved run, write its report and print the Markdown."""
    parser = argparse.ArgumentParser(description="Write a Markdown report from a saved run.")
    parser.add_argument("run_file", help="a run saved in data/runs/")
    args = parser.parse_args()
    try:
        run = load_run(args.run_file)
    except RunFileError as error:
        progress(f"Cannot read the run: {error}")
        return 1

    progress(f"Log file: {setup_logging(f'report {run.topic}')}")
    report = write_report(run, progress=progress)
    for problem in report.problems:
        progress(f"! {problem}")
    sys.stdout.reconfigure(encoding="utf-8")   # the Windows console default can't print every character
    print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
