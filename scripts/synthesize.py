"""Combine a saved research run's notes into cited key points and print them.

    .\\.venv\\Scripts\\python.exe -m scripts.synthesize data\\runs\\<file>.json

Uses no Tavily searches: it works from a run saved by `scripts.research`
(D-030). It makes 1 Gemini call per sub-question. A detailed log goes to
logs/ (D-032). This is a learning script for Phase 3; the full report
writer comes later in this phase.
"""
import argparse
import sys
import time

from research_agent.agent.researcher import ResearchResult
from research_agent.agent.run_store import RunFileError, load_run
from research_agent.logging_setup import setup_logging
from research_agent.report.synthesis import RunSynthesis, synthesize_run


def print_synthesis(run: ResearchResult, synthesis: RunSynthesis) -> None:
    """Print each sub-question's key points with [n] citations, then the sources used."""
    print("\n" + "=" * 70)
    print(f"Topic: {synthesis.topic}")
    cited: set[int] = set()
    for section in synthesis.sections:
        print(f"\n## {section.question}")
        if not section.key_points:
            print("   (no key points)")
        for point in section.key_points:
            marks = "".join(f"[{sid}]" for sid in point.source_ids)
            weak = "  (weak: only low-reliability sources)" if point.weak else ""
            print(f"   - {point.text} {marks}{weak}")
            cited.update(point.source_ids)
        for contradiction in section.contradictions:
            print(f"   ⚠ Sources disagree: {contradiction.subject}")
            for claim in contradiction.claims:
                marks = "".join(f"[{sid}]" for sid in claim.source_ids)
                weak = "  (weak)" if claim.weak else ""
                print(f"       • {claim.text} {marks}{weak}")
                cited.update(claim.source_ids)
            if contradiction.explanation:
                print(f"       reason given in the notes (not checked): {contradiction.explanation}")
        for problem in section.problems:
            print(f"   ! {problem}")

    print("\n## Sources cited")
    for source in run.sources:
        if source.id in cited:
            print(f"[{source.id}] {source.title}  ({source.source_type}, {source.reliability})")
            print(f"    {source.url}")
    unused = [s.id for s in run.sources if s.id not in cited]
    if unused:
        print(f"\n(not cited in any key point: {unused})")


def main() -> int:
    """Load a saved run, synthesise it and print the result."""
    parser = argparse.ArgumentParser(description="Combine a saved run's notes into key points.")
    parser.add_argument("run_file", help="a run saved in data/runs/")
    args = parser.parse_args()
    try:
        run = load_run(args.run_file)
    except RunFileError as error:
        print(f"Cannot read the run: {error}")
        return 1

    log_file = setup_logging(f"synthesis {run.topic}")
    print(f"Log file: {log_file}")
    start = time.time()
    synthesis = synthesize_run(run, progress=print)
    print_synthesis(run, synthesis)
    points = sum(len(s.key_points) for s in synthesis.sections)
    contradictions = sum(len(s.contradictions) for s in synthesis.sections)
    notes = sum(len(f.notes) for f in run.findings)
    print(f"\n{points} key points and {contradictions} contradictions from {notes} notes "
          f"in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
