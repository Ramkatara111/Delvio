"""Tests for research_agent.usage: what the agent spends, and the quota check (D-074)."""
from datetime import datetime, timedelta, timezone

import pytest

from research_agent import config
from research_agent.llm import LLMClient
from research_agent.tools.search import WebSearch
from research_agent.usage import (
    GEMINI, SEARCH, NotEnoughQuota, Usage, UsageLedger, check_quota, quota_problem, research_estimate,
)


def entry(ledger: UsageLedger, kind: str, when: datetime, **details) -> None:
    """Write an entry with a chosen time (record() always uses now)."""
    ledger.record(kind, **details)
    lines = ledger.path.read_text(encoding="utf-8").splitlines()
    import json
    last = json.loads(lines[-1]); last["time"] = when.isoformat()
    ledger.path.write_text("\n".join(lines[:-1] + [json.dumps(last)]) + "\n", encoding="utf-8")


def test_entries_are_summed_by_kind(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    ledger.record(GEMINI, model="m", prompt_tokens=1000, reply_tokens=200)
    ledger.record(GEMINI, model="m", prompt_tokens=500, reply_tokens=None)
    ledger.record(SEARCH, query="q")
    total = ledger.between(datetime.now(timezone.utc) - timedelta(minutes=1))
    assert total == Usage(gemini_calls=2, prompt_tokens=1500, reply_tokens=200, searches=1)
    assert total.describe() == "2 Gemini calls (1,500 tokens in, 200 out), 1 web searches"


def test_the_quota_day_starts_at_midnight_pacific(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    # 2026-12-18 07:30 UTC = 23:30 Pacific on the 17th; 08:30 UTC = 00:30 Pacific on the 18th.
    entry(ledger, GEMINI, datetime(2026, 12, 18, 7, 30, tzinfo=timezone.utc))
    entry(ledger, GEMINI, datetime(2026, 12, 18, 8, 30, tzinfo=timezone.utc))
    entry(ledger, SEARCH, datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc))
    now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
    assert ledger.quota_day(now).gemini_calls == 1          # only the call after midnight Pacific
    assert ledger.month(now).searches == 0 and ledger.month(now).gemini_calls == 2


def test_a_broken_line_is_skipped_and_a_missing_file_is_empty(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    assert ledger.entries() == []
    ledger.record(SEARCH, query="q")
    with ledger.path.open("a", encoding="utf-8") as file:
        file.write("not json\n")
    assert len(ledger.entries()) == 1


def test_research_estimate_follows_the_run_limits() -> None:
    full = research_estimate(5, 3)          # capped by RESEARCH_MAX_LLM_CALLS
    assert full.gemini_calls == 1 + config.RESEARCH_MAX_LLM_CALLS + 5 + 1
    assert full.searches == config.RESEARCH_MAX_SEARCHES
    small = research_estimate(2, 2)         # 2 questions x 3 rounds x (2 pages + 1 reflection)
    assert (small.gemini_calls, small.searches) == (1 + 18 + 2 + 1, 6)


def test_research_is_refused_when_the_quota_left_is_too_small(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    assert quota_problem(2, 2, ledger) == ""
    for _ in range(config.GEMINI_DAILY_LIMIT - 10):
        ledger.record(GEMINI)
    problem = quota_problem(2, 2, ledger)
    assert "Only about 10 of the 500 free Gemini requests are left today" in problem and "13:30 IST" in problem
    with pytest.raises(NotEnoughQuota):
        check_quota(2, 2, ledger)


def test_research_is_refused_when_the_monthly_searches_run_out(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    ledger.path.write_text("".join('{"time": "%s", "kind": "search"}\n' % datetime.now(timezone.utc).isoformat()
                                   for _ in range(config.TAVILY_MONTHLY_LIMIT - 3)), encoding="utf-8")
    assert "Only about 3 of the 1000 free web searches are left this month" in quota_problem(2, 2, ledger)


def test_real_calls_are_recorded_but_fakes_record_nothing(tmp_path) -> None:
    from tests.test_llm import FakeGemini, ok      # the fake Gemini of the LLM tests
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    LLMClient(client=FakeGemini([ok()]), sleep=lambda s: None).generate("q")
    assert ledger.entries() == []                             # fake client, no ledger given
    LLMClient(client=FakeGemini([ok()]), sleep=lambda s: None, usage=ledger).generate("q")
    assert [(e["kind"], e["prompt_tokens"], e["reply_tokens"]) for e in ledger.entries()] == [(GEMINI, 10, 5)]


def test_searches_are_recorded_when_a_ledger_is_given(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")

    class FakeTavily:
        def search(self, **kwargs):
            return {"results": [{"url": "https://a.com", "title": "A", "content": "x", "score": 0.9}]}

    WebSearch(client=FakeTavily(), usage=ledger).search("coffee")
    WebSearch(client=FakeTavily()).search("tea")                # no ledger: not recorded
    assert [(e["kind"], e["query"]) for e in ledger.entries()] == [(SEARCH, "coffee")]


def test_the_usage_command_prints_today_and_the_month(tmp_path) -> None:
    from research_agent.cli import usage_command
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    ledger.record(GEMINI, prompt_tokens=10, reply_tokens=5)
    ledger.record(SEARCH, query="q")
    lines = []
    assert usage_command(lines.append, ledger=ledger) == 0
    text = "\n".join(lines)
    assert "Used today: 1 of 500 free Gemini requests; this month: 1 of 1000 web searches." in text
    assert "at most 52 Gemini calls and 12 web searches" in text


# --- Failed tries count towards Google's daily limit (C-032) -------------------------------

def test_failed_tries_are_counted_apart_from_answered_calls(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    ledger.record(GEMINI, model="m", prompt_tokens=1000, reply_tokens=200)
    ledger.record(GEMINI, model="m", purpose="_LLMNotes", failed="503 UNAVAILABLE")
    ledger.record(GEMINI, model="m", purpose="_LLMNotes", failed="network ReadTimeout")
    total = ledger.between(datetime.now(timezone.utc) - timedelta(minutes=1))
    assert (total.gemini_calls, total.failed_tries, total.gemini_requests) == (1, 2, 3)
    assert total.prompt_tokens == 1000                      # failed tries have no tokens
    assert total.describe() == "1 Gemini calls + 2 failed tries (1,000 tokens in, 200 out), 0 web searches"


def test_failed_tries_use_up_the_daily_quota_too(tmp_path) -> None:
    ledger = UsageLedger(tmp_path / "usage.jsonl")
    for _ in range(config.GEMINI_DAILY_LIMIT - 5):      # 5 left; 1 question needs up to 9
        ledger.record(GEMINI, model="m", failed="503 UNAVAILABLE")
    problem = quota_problem(1, 1, ledger)
    assert problem.startswith("Only about 5 of the 500 free Gemini requests are left today")


def test_the_llm_client_records_each_failed_try_but_not_a_missing_connection(tmp_path) -> None:
    import httpx2
    from tests.test_llm import FakeClock, FakeGemini, api_error, ok

    ledger = UsageLedger(tmp_path / "usage.jsonl")
    gemini = FakeGemini([api_error(503, "UNAVAILABLE"), httpx2.ReadTimeout("slow"),
                         httpx2.ConnectError("no internet"), ok()])
    client = LLMClient(models=["main"], client=gemini, sleep=lambda s: None, clock=FakeClock(),
                       usage=ledger, attempts_per_model=4)
    client.generate("hi")
    failed = [e["failed"] for e in ledger.entries() if e.get("failed")]
    assert failed == ["503 UNAVAILABLE", "network ReadTimeout"]   # the ConnectError never reached Google
    assert ledger.between(datetime.now(timezone.utc) - timedelta(minutes=1)).gemini_requests == 3
