"""Tests for research_agent.agent.history and the list/show commands (D-058). No quota used."""
import json
from datetime import datetime

from research_agent import cli
from research_agent.agent.history import find_research, list_research, reports_for, run_time
from research_agent.agent.run_store import save_run
from tests.test_run_store import sample_result


def make_runs(tmp_path):
    """Two runs (names fixed by hand) plus reports for the older one; and one broken file."""
    runs, reports = tmp_path / "runs", tmp_path / "reports"
    runs.mkdir(); reports.mkdir()
    saved = save_run(sample_result(), runs)
    older = runs / "20261217-100000_what-is-deepseek-v3.json"
    newer = runs / "20261218-090000_coffee-and-health.json"
    older.write_text(saved.read_text(encoding="utf-8"), encoding="utf-8")
    data = json.loads(saved.read_text(encoding="utf-8")); data["topic"] = "Coffee and health"
    newer.write_text(json.dumps(data), encoding="utf-8")
    saved.unlink()
    (runs / "20261218-100000_broken.json").write_text("{not json", encoding="utf-8")
    for name in ["20261217-100000_what-is-deepseek-v3.md", "20261217-100000_what-is-deepseek-v3-2.md",
                 "20261217-100000_what-is-deepseek-v3-extra.md"]:     # the last is NOT one of its reports
        (reports / name).write_text(f"# report {name}", encoding="utf-8")
    return runs, reports


def test_runs_are_listed_newest_first_with_their_reports(tmp_path) -> None:
    runs, reports = make_runs(tmp_path)
    past = list_research(runs, reports)
    assert [(p.number, p.topic) for p in past] == [(1, "Coffee and health"), (2, sample_result().topic)]
    assert past[0].reports == [] and past[0].latest_report is None
    assert [r.name for r in past[1].reports] == ["20261217-100000_what-is-deepseek-v3.md",
                                                "20261217-100000_what-is-deepseek-v3-2.md"]
    assert past[1].latest_report.name.endswith("-2.md")
    assert past[1].when == datetime(2026, 12, 17, 10, 0, 0)
    assert past[1].sources == len(sample_result().sources)


def test_report_numbers_sort_as_numbers(tmp_path) -> None:
    for name in ["x.md", "x-10.md", "x-2.md"]:
        (tmp_path / name).write_text("r", encoding="utf-8")
    assert [p.name for p in reports_for("x", tmp_path)] == ["x.md", "x-2.md", "x-10.md"]


def test_run_time_needs_the_time_prefix() -> None:
    assert run_time("20261218-090000_coffee") == datetime(2026, 12, 18, 9, 0)
    assert run_time("coffee") is None


def test_find_by_number_or_topic_words(tmp_path) -> None:
    past = list_research(*make_runs(tmp_path))
    assert find_research("2", past).number == 2
    assert find_research("COFFEE health", past).number == 1
    assert find_research("9", past) is None and find_research("tea", past) is None


def test_list_command_prints_every_run(tmp_path) -> None:
    lines = []
    assert cli.list_command(lines.append, *make_runs(tmp_path)) == 0
    text = "\n".join(lines)
    assert "2 saved research run(s)" in text and "  1. Coffee and health" in text
    assert "no report" in text and "report: 20261217-100000_what-is-deepseek-v3-2.md (+1 older)" in text


def test_list_command_with_nothing_saved(tmp_path) -> None:
    lines = []
    cli.list_command(lines.append, tmp_path / "none", tmp_path / "none")
    assert lines[0].startswith("No saved research yet.")


def test_show_prints_the_newest_report(tmp_path) -> None:
    lines = []
    assert cli.show_command("2", False, lines.append, *make_runs(tmp_path)) == 0
    assert lines[0] == "# report 20261217-100000_what-is-deepseek-v3-2.md"


def test_show_without_a_report_explains_how_to_write_one(tmp_path) -> None:
    lines, folders = [], make_runs(tmp_path)
    assert cli.show_command("coffee", False, lines.append, *folders) == 1
    assert "has no report yet" in lines[0] and ".\\agent show 1 --write" in lines[0]
    lines.clear()
    assert cli.show_command("tea", False, lines.append, *folders) == 1
    assert "No saved research matches 'tea'" in lines[0]


def test_show_write_saves_a_new_report(tmp_path, monkeypatch) -> None:
    import research_agent.report.writer as writer
    runs, reports = make_runs(tmp_path)
    monkeypatch.setattr(writer, "write_report", lambda run, progress=None: type("R", (), {"topic": run.topic})())
    monkeypatch.setattr(writer, "render_markdown", lambda report: "# New report")
    lines = []
    assert cli.show_command("1", True, lines.append, runs, reports) == 0
    assert (reports / "20261218-090000_coffee-and-health.md").read_text(encoding="utf-8") == "# New report"
    assert "# New report" in lines
