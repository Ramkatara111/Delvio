"""Tests for research_agent.logging_setup and the log records the agent writes."""
import json
import logging
from datetime import datetime
from pathlib import Path

import pytest

from research_agent.agent.planner import ResearchPlan, SubQuestion
from research_agent.agent.researcher import Researcher
from research_agent.llm import LLMClient, LLMResponse
from research_agent.logging_setup import (
    ROOT_LOGGER_NAME,
    SecretFilter,
    log_file_name,
    setup_logging,
)
from research_agent.tools.fetch import Page
from research_agent.tools.search import SearchResult


@pytest.fixture(autouse=True)
def restore_project_logger():
    """Logging settings are global: put the project logger back after each test."""
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    saved = (list(logger.handlers), logger.level, logger.propagate)
    yield
    for handler in list(logger.handlers):
        if handler not in saved[0]:
            logger.removeHandler(handler)
            handler.close()   # Windows keeps open files locked (C-001)
    logger.handlers[:] = saved[0]
    logger.setLevel(saved[1])
    logger.propagate = saved[2]


def read_log(path: Path) -> str:
    for handler in logging.getLogger(ROOT_LOGGER_NAME).handlers:
        handler.flush()
    return path.read_text(encoding="utf-8")


# --- Hiding secrets ------------------------------------------------------------------

def make_record(msg: str, args: tuple = ()) -> logging.LogRecord:
    return logging.LogRecord("research_agent.test", logging.ERROR, __file__, 1, msg, args, None)


def test_secret_filter_hides_keys_in_message_and_arguments() -> None:
    secret_filter = SecretFilter(["AIzaFAKEKEY12345", "tvly-FAKE-98765"])
    record = make_record("Gemini said: bad key %s (also %s)", ("AIzaFAKEKEY12345", "tvly-FAKE-98765"))
    assert secret_filter.filter(record) is True          # records are cleaned, never dropped
    assert record.getMessage() == "Gemini said: bad key *** (also ***)"


def test_secret_filter_hides_keys_in_error_tracebacks() -> None:
    secret_filter = SecretFilter(["AIzaFAKEKEY12345"])
    try:
        raise RuntimeError("request failed for key=AIzaFAKEKEY12345")
    except RuntimeError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "oops", (), __import__("sys").exc_info())
    secret_filter.filter(record)
    assert "AIzaFAKEKEY12345" not in record.exc_text
    assert "key=***" in record.exc_text


def test_secret_filter_ignores_empty_and_too_short_values() -> None:
    secret_filter = SecretFilter(["", "   ", "abc"])
    assert secret_filter.secrets == []
    record = make_record("abc is a normal word")
    secret_filter.filter(record)
    assert record.getMessage() == "abc is a normal word"


def test_log_file_never_contains_the_real_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFAKEKEY-for-test-only")
    path = setup_logging("key test", folder=tmp_path)
    logging.getLogger("research_agent.llm").error("API error: invalid key AIzaFAKEKEY-for-test-only")
    text = read_log(path)
    assert "AIzaFAKEKEY-for-test-only" not in text
    assert "invalid key ***" in text


# --- Log files -----------------------------------------------------------------------

def test_log_file_name_matches_run_file_style() -> None:
    when = datetime(2026, 12, 17, 10, 42, 5)
    assert log_file_name("Tell me everything about DeepSeek!", when) == \
        "20261217-104205_tell-me-everything-about-deepseek.log"


def test_setup_logging_writes_project_records_to_a_file(tmp_path: Path) -> None:
    path = setup_logging("DeepSeek", folder=tmp_path / "logs")    # folder is created
    assert path.parent == tmp_path / "logs"
    logging.getLogger("research_agent.agent.researcher").info("searched 'q1': 5 results")
    logging.getLogger("research_agent.tools.fetch").debug("fetched https://a.com: html")
    logging.getLogger("some_other_library").warning("not ours")
    text = read_log(path)
    assert "INFO    research_agent.agent.researcher: searched 'q1': 5 results" in text
    assert "DEBUG   research_agent.tools.fetch: fetched https://a.com: html" in text
    assert "not ours" not in text


def test_each_setup_starts_a_new_file(tmp_path: Path) -> None:
    first = setup_logging("first run", folder=tmp_path)
    logging.getLogger("research_agent").info("run one")
    second = setup_logging("second run", folder=tmp_path)
    logging.getLogger("research_agent").info("run two")
    assert first != second
    assert "run two" not in read_log(first)
    assert "run one" not in read_log(second)
    assert len(logging.getLogger(ROOT_LOGGER_NAME).handlers) == 1


# --- What the agent logs ---------------------------------------------------------------

class TinySearch:
    def search(self, query: str) -> list[SearchResult]:
        return [SearchResult(title="A", url="https://a.com", snippet="", score=0.9)]


class TinyFetcher:
    def fetch(self, url: str) -> Page:
        return Page(url=url, final_url=url, kind="html", title="A", text="text", published_date=None,
                    language="en", word_count=500, truncated=False)


class TinyLLM:
    def generate(self, prompt: str, **kwargs: object) -> LLMResponse:
        text = json.dumps({"source_type": "news", "reliability": "high", "reliability_reason": "Major outlet.",
                           "relevant": True, "notes": ["DeepSeek is based in Hangzhou."]})
        return LLMResponse(text=text, model="fake", prompt_tokens=1000, reply_tokens=50,
                           seconds=0.1, attempts=1, failures=[])


def test_researcher_logs_progress_skips_and_a_summary_with_tokens(tmp_path: Path) -> None:
    path = setup_logging("agent", folder=tmp_path)
    shown: list[str] = []
    researcher = Researcher(llm=TinyLLM(), search=TinySearch(), fetcher=TinyFetcher(),
                            max_rounds=1, progress=shown.append)
    plan = ResearchPlan(topic="DeepSeek", sub_questions=[SubQuestion(question="Where?", search_query="q")])
    researcher.research(plan)
    text = read_log(path)
    assert "   took 1 notes (news, reliability high): A" in shown     # progress still shown
    assert "INFO    research_agent.agent.researcher: took 1 notes (news, reliability high)" in text
    assert "rating reason for https://a.com: Major outlet." in text
    assert "question 1 done: 1 sources (1 trusted)" in text
    assert "research run finished: 1/12 searches, 1/45 LLM calls, 1000 tokens in, 50 tokens out" in text


def test_llm_client_logs_retries_and_tokens(tmp_path: Path) -> None:
    from google.genai import errors
    from types import SimpleNamespace

    class BusyThenOk:
        def __init__(self) -> None:
            self.models = self
            self.calls = 0

        def generate_content(self, **kwargs: object) -> object:
            self.calls += 1
            if self.calls == 1:
                raise errors.APIError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})
            usage = SimpleNamespace(prompt_token_count=12, candidates_token_count=3)
            return SimpleNamespace(text="hi", usage_metadata=usage)

    path = setup_logging("llm", folder=tmp_path)
    LLMClient(models=["model-a"], client=BusyThenOk(), sleep=lambda s: None).generate("hello")
    text = read_log(path)
    assert "WARNING research_agent.llm: LLM model-a try 1 failed: 503 UNAVAILABLE" in text
    assert "LLM call (text) ok: model=model-a tokens in=12 out=3" in text
