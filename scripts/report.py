"""Write a Markdown report from a saved research run and save it in reports/.

    .\\.venv\\Scripts\\python.exe -m scripts.report data\\runs\\<file>.json
    .\\.venv\\Scripts\\python.exe -m scripts.report data\\runs\\<file>.json --print

Uses no Tavily searches: it works from a run saved by `scripts.research`
(D-030). It makes about 1 Gemini call per sub-question plus 1 for the
summary. The report is saved as reports/<run file name>.md (D-039); with
--print it is also printed (progress goes to stderr, so stdout is only the
report). A detailed log goes to logs/ (D-032).
"""
import argparse
import sys
from pathlib import Path

from research_agent.agent.run_store import RunFileError, load_run
from research_agent.logging_setup import setup_logging
from research_agent.report.writer import render_markdown, save_report, write_report


def progress(message: str) -> None:
    """Progress lines go to stderr, so stdout is only the report."""
    print(message, file=sys.stderr)


def main() -> int:
    """Load a saved run, write its report and save it in reports/."""
    parser = argparse.ArgumentParser(description="Write a Markdown report from a saved run.")
    parser.add_argument("run_file", help="a run saved in data/runs/")
    parser.add_argument("--print", action="store_true", help="also print the report")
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
    markdown = render_markdown(report)
    # Same name as the run file, so the report and its run pair up.
    path = save_report(markdown, report.topic, name=Path(args.run_file).stem)
    progress(f"Report saved: {path}")
    if args.print:
        sys.stdout.reconfigure(encoding="utf-8")   # the Windows console default can't print every character
        print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
