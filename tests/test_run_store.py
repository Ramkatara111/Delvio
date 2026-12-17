"""Tests for research_agent.agent.run_store (saving and loading research runs)."""
import json
from datetime import datetime
from pathlib import Path

import pytest

from research_agent.agent.planner import SubQuestion
from research_agent.agent.researcher import PageNotes, QuestionFindings, ResearchResult
from research_agent.agent.run_store import (
    RunFileError,
    load_run,
    run_file_name,
    run_to_dict,
    save_run,
)


def sample_result() -> ResearchResult:
    page = PageNotes(
        url="https://en.wikipedia.org/wiki/DeepSeek", title="DeepSeek", kind="html",
        published_date=None, notes=["DeepSeek was founded in July 2023 by Liang Wenfeng."],
        fetched_at="2026-12-17T10:00:00+00:00", source_type="reference", reliability="medium",
        reliability_reason="Encyclopedia with citations.",
    )
    findings = QuestionFindings(
        sub_question=SubQuestion(question="Who founded DeepSeek?", search_query="DeepSeek founder"),
        pages=[page], queries=["DeepSeek founder"], skipped=["not relevant: https://x.com"],
        stop_reason="enough information",
    )
    empty = QuestionFindings(sub_question=SubQuestion(question="Q2?", search_query="q2"))
    return ResearchResult(topic="DeepSeek 深度求索", findings=[findings, empty],
                          searches_used=2, llm_calls_used=3, created_at="2026-12-17T10:00:05+00:00")


def test_save_then_load_gives_the_same_run(tmp_path: Path) -> None:
    original = sample_result()
    path = save_run(original, folder=tmp_path / "runs")   # folder is created
    assert path.parent == tmp_path / "runs"
    loaded = load_run(path)
    assert loaded == original                             # every field survives
    assert loaded.sources[0].id == 1


def test_saved_file_is_readable_json_with_a_source_list(tmp_path: Path) -> None:
    path = save_run(sample_result(), folder=tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == 2
    assert "深度求索" in path.read_text(encoding="utf-8")  # non-English text kept as is
    assert data["sources"] == [{"id": 1, "url": "https://en.wikipedia.org/wiki/DeepSeek",
                                "title": "DeepSeek", "source_type": "reference",
                                "reliability": "medium", "questions": [1]}]


def test_file_name_is_readable_and_windows_safe() -> None:
    when = datetime(2026, 12, 17, 10, 42, 5)
    assert run_file_name("Tell me everything about DeepSeek!", when) == \
        "20261217-104205_tell-me-everything-about-deepseek.json"
    assert run_file_name("???", when) == "20261217-104205_research.json"
    long_name = run_file_name("a " * 100, when)
    assert len(long_name) < 80 and ":" not in long_name


def test_missing_file_gives_clear_error(tmp_path: Path) -> None:
    with pytest.raises(RunFileError, match="not found"):
        load_run(tmp_path / "nope.json")


def test_broken_json_gives_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(RunFileError, match="not valid JSON"):
        load_run(path)


def test_wrong_format_or_missing_field_gives_clear_error(tmp_path: Path) -> None:
    data = run_to_dict(sample_result())
    path = tmp_path / "run.json"
    path.write_text(json.dumps({**data, "format": 99}), encoding="utf-8")
    with pytest.raises(RunFileError, match="Unknown run file format"):
        load_run(path)
    del data["findings"][0]["queries"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RunFileError, match="missing or has a wrong field"):
        load_run(path)


def test_old_format_1_files_still_load(tmp_path: Path) -> None:
    data = run_to_dict(sample_result())
    data["format"] = 1
    for page in data["findings"][0]["pages"]:      # version 1 had no ratings
        for key in ("source_type", "reliability", "reliability_reason"):
            del page[key]
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    page = load_run(path).findings[0].pages[0]
    assert (page.source_type, page.reliability) == ("unknown", "unknown")
    assert page.notes == ["DeepSeek was founded in July 2023 by Liang Wenfeng."]
