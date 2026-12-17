"""Tests for research_agent.llm.

Most tests use a FAKE Gemini that we script to succeed or fail in specific
ways, so we can check the retry and fallback logic instantly, offline, and
without using any free quota.

The last test is marked `live`: it calls the real Gemini and is skipped
unless you run `pytest -m live`.
"""
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors

from research_agent.llm import (
    LLMClient,
    LLMError,
    LLMQuotaError,
    describe_duration,
    quota_details,
    retry_delay_seconds,
)


# --- Helpers to build a fake Gemini ------------------------------------------

def ok(text: str = "hello") -> SimpleNamespace:
    """A fake successful Gemini response."""
    usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=5)
    return SimpleNamespace(text=text, usage_metadata=usage)


def api_error(code: int, status: str) -> errors.APIError:
    """A fake Gemini API error with the given HTTP status code."""
    error_class = errors.ServerError if code >= 500 else errors.ClientError
    return error_class(code, {"error": {"code": code, "message": "fake", "status": status}})


class FakeGemini:
    """Pretends to be `genai.Client`. Returns/raises scripted results in order
    and remembers which model and settings each call used."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.models_called: list[str] = []
        self.configs: list = []
        self.models = self  # so `client.models.generate_content(...)` works

    def generate_content(self, model: str, contents: str, config: object) -> object:
        self.models_called.append(model)
        self.configs.append(config)
        result = self.script.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def quota_error(retry_seconds: float | None) -> errors.APIError:
    """A fake 429 shaped like the real one (C-013): QuotaFailure says which
    limit was hit, RetryInfo how long to wait."""
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{
        "description": "Generate content requests per day limit exceeded on Free Tier.",
        "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
        "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
        "quotaDimensions": {"model": "gemini-3.8-flash", "location": "global"},
        "quotaValue": "20"}]}]
    if retry_seconds is not None:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": f"{retry_seconds}s"})
    return errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED",
                                              "details": details}})


class FakeClock:
    """A clock we move by hand, to test 'skip until the quota resets'."""

    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


def make_client(script: list, passes: int = 1, clock: FakeClock | None = None
                ) -> tuple[LLMClient, FakeGemini, list[float]]:
    """Build an LLMClient wired to a FakeGemini and a fake sleep.

    passes=1 (one round over the models) keeps the older tests simple;
    the cool-down tests pass 2, like the real setting.
    """
    fake = FakeGemini(script)
    sleeps: list[float] = []  # records each wait instead of really waiting
    llm = LLMClient(
        models=["main-model", "fallback-model"],
        attempts_per_model=3,
        retry_base_delay=2.0,
        passes=passes,
        cooldown_seconds=20.0,
        max_rate_limit_wait=60.0,
        client=fake,
        sleep=sleeps.append,
        clock=clock or FakeClock(),
    )
    return llm, fake, sleeps


# --- Tests --------------------------------------------------------------------

def test_success_first_try() -> None:
    llm, fake, sleeps = make_client([ok("Paris")])
    answer = llm.generate("Capital of France?")
    assert answer.text == "Paris"
    assert answer.model == "main-model"
    assert (answer.prompt_tokens, answer.reply_tokens, answer.attempts) == (10, 5, 1)
    assert answer.failures == []
    assert sleeps == []


def test_busy_model_is_retried_with_growing_waits() -> None:
    llm, fake, sleeps = make_client([
        api_error(503, "UNAVAILABLE"),
        api_error(503, "UNAVAILABLE"),
        ok("finally"),
    ])
    answer = llm.generate("hi")
    assert answer.text == "finally"
    assert answer.model == "main-model"
    assert answer.attempts == 3
    assert sleeps == [2.0, 4.0]  # exponential backoff: 2 s, then 4 s


def test_rate_limit_429_is_retried() -> None:
    llm, fake, sleeps = make_client([api_error(429, "RESOURCE_EXHAUSTED"), ok()])
    assert llm.generate("hi").attempts == 2


def test_network_timeout_is_retried() -> None:
    llm, fake, sleeps = make_client([httpx2.ConnectTimeout("too slow"), ok()])
    assert llm.generate("hi").attempts == 2


def test_falls_back_after_main_model_keeps_failing() -> None:
    llm, fake, sleeps = make_client([
        api_error(503, "UNAVAILABLE"),
        api_error(503, "UNAVAILABLE"),
        api_error(503, "UNAVAILABLE"),
        ok("from fallback"),
    ])
    answer = llm.generate("hi")
    assert answer.model == "fallback-model"
    assert fake.models_called == ["main-model"] * 3 + ["fallback-model"]
    # The response explains what went wrong before it succeeded.
    assert answer.failures == [f"main-model try {n}: 503 UNAVAILABLE" for n in (1, 2, 3)]


def test_missing_model_404_skips_straight_to_fallback() -> None:
    llm, fake, sleeps = make_client([api_error(404, "NOT_FOUND"), ok()])
    answer = llm.generate("hi")
    assert answer.model == "fallback-model"
    assert sleeps == []  # no point waiting: the model will not come back


@pytest.mark.parametrize("code,status", [(400, "INVALID_ARGUMENT"), (403, "PERMISSION_DENIED")])
def test_bad_key_or_request_stops_immediately(code: int, status: str) -> None:
    llm, fake, sleeps = make_client([api_error(code, status), ok()])
    with pytest.raises(LLMError, match="Retrying will not help"):
        llm.generate("hi")
    assert fake.models_called == ["main-model"]  # tried once, no retries


def test_all_models_fail_gives_clear_error() -> None:
    llm, fake, sleeps = make_client([api_error(503, "UNAVAILABLE")] * 6)
    with pytest.raises(LLMError, match="All models failed") as error:
        llm.generate("hi")
    assert "main-model try 3" in str(error.value)
    assert "fallback-model try 3" in str(error.value)
    assert len(fake.models_called) == 6


# --- Busy periods and quotas (C-013) ---------------------------------------------

def test_second_pass_after_cooldown_rescues_a_busy_call() -> None:
    busy = api_error(503, "UNAVAILABLE")
    llm, fake, sleeps = make_client([busy] * 6 + [ok("finally")], passes=2)
    answer = llm.generate("hi")
    assert answer.text == "finally"
    assert answer.model == "main-model"      # pass 2 starts with the main model again
    assert answer.attempts == 7
    assert 20.0 in sleeps                    # the cool-down before pass 2


def test_busy_on_every_pass_still_gives_clear_error() -> None:
    llm, fake, sleeps = make_client([api_error(503, "UNAVAILABLE")] * 12, passes=2)
    with pytest.raises(LLMError, match="All models failed"):
        llm.generate("hi")
    assert len(fake.models_called) == 12
    assert sleeps.count(20.0) == 1


def test_daily_quota_used_up_skips_model_at_once_and_in_later_calls() -> None:
    # Real case: gemini-3.8-flash said "retry in 18h37m" (67031 s).
    busy = api_error(503, "UNAVAILABLE")
    llm, fake, sleeps = make_client([busy, busy, busy, quota_error(67031), ok("second pass")], passes=2)
    assert llm.generate("hi").text == "second pass"
    # fallback tried ONCE (not 3 times), then pass 2 used only the main model
    assert fake.models_called == ["main-model"] * 3 + ["fallback-model"] + ["main-model"]
    fake.script = [ok("next call")]
    fake.models_called.clear()
    llm.generate("again")
    assert fake.models_called == ["main-model"]


def test_short_rate_limit_waits_as_told_then_retries() -> None:
    llm, fake, sleeps = make_client([quota_error(30), ok()])
    assert llm.generate("hi").text == "hello"
    assert sleeps == [30.0]
    assert fake.models_called == ["main-model", "main-model"]


def test_rate_limit_without_retry_info_uses_normal_backoff() -> None:
    llm, fake, sleeps = make_client([quota_error(None), ok()])
    llm.generate("hi")
    assert sleeps == [2.0]


def test_every_model_out_of_quota_raises_quota_error_without_more_calls() -> None:
    llm, fake, _ = make_client([quota_error(67031), quota_error(3600)], passes=2)
    with pytest.raises(LLMQuotaError, match="used up for every model") as error:
        llm.generate("hi")
    assert "main-model in 18h 37m" in str(error.value)
    assert isinstance(error.value, LLMError)            # old `except LLMError` still works
    fake.models_called.clear()
    with pytest.raises(LLMQuotaError):
        llm.generate("again")
    assert fake.models_called == []                     # no wasted calls


def test_model_is_used_again_once_its_quota_resets() -> None:
    clock = FakeClock()
    llm, fake, _ = make_client([quota_error(3600), ok("from fallback")], clock=clock)
    assert llm.generate("hi").model == "fallback-model"
    clock.now += 3601                                   # an hour later
    fake.script = [ok("main is back")]
    assert llm.generate("hi").model == "main-model"


def test_retry_delay_is_read_from_error_details() -> None:
    assert retry_delay_seconds(quota_error(67031)) == 67031.0
    assert retry_delay_seconds(quota_error(37.5)) == 37.5
    assert retry_delay_seconds(quota_error(None)) is None
    assert retry_delay_seconds(api_error(503, "UNAVAILABLE")) is None


def test_quota_details_say_which_limit_was_hit() -> None:
    assert quota_details(quota_error(67031)) == (
        "GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 20, model gemini-3.8-flash)")
    assert quota_details(api_error(429, "RESOURCE_EXHAUSTED")) == "none given"


def test_quota_details_handle_several_violations_and_missing_fields() -> None:
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [
        {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "quotaValue": "10"},
        {"quotaMetric": "generativelanguage.googleapis.com/input_token_count"}]}]
    error = errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                                              "message": "x", "details": details}})
    assert quota_details(error) == ("GenerateRequestsPerMinutePerProjectPerModel-FreeTier (limit 10); "
                                    "generativelanguage.googleapis.com/input_token_count")


def test_429_is_logged_with_its_quota_details(caplog) -> None:
    llm, _, _ = make_client([quota_error(67031), ok()])
    with caplog.at_level("WARNING", logger="research_agent.llm"):
        llm.generate("hi")
    assert ("LLM main-model quota details: GenerateRequestsPerDayPerProjectPerModel-FreeTier "
            "(limit 20, model gemini-3.8-flash); retry delay: 18h 37m") in caplog.text


def test_out_of_quota_is_true_only_when_every_model_is_out() -> None:
    llm, fake, _ = make_client([quota_error(67031), ok()])
    assert llm.out_of_quota() is False
    llm.generate("hi")                        # main out, fallback answered
    assert llm.out_of_quota() is False
    fake.script = [quota_error(3600)]
    with pytest.raises(LLMQuotaError):
        llm.generate("again")
    assert llm.out_of_quota() is True


def test_describe_duration() -> None:
    assert describe_duration(67031) == "18h 37m"
    assert describe_duration(125) == "2m 5s"
    assert describe_duration(45) == "45s"


def test_plain_text_by_default() -> None:
    llm, fake, _ = make_client([ok()])
    llm.generate("hi", system="Be brief.", temperature=0.2)
    config = fake.configs[0]
    assert config.system_instruction == "Be brief."
    assert config.temperature == 0.2
    assert config.response_mime_type is None
    assert config.response_schema is None


def test_response_schema_asks_for_json() -> None:
    from pydantic import BaseModel

    class Answer(BaseModel):
        city: str

    llm, fake, _ = make_client([ok('{"city": "Paris"}')])
    answer = llm.generate("Capital of France?", response_schema=Answer)
    config = fake.configs[0]
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Answer
    assert Answer.model_validate_json(answer.text).city == "Paris"


@pytest.mark.live
def test_live_gemini_answers() -> None:
    """Real call to Gemini (uses a little free quota). Run: pytest -m live"""
    answer = LLMClient().generate(
        "Reply with exactly one word: ready", system="Follow instructions exactly."
    )
    assert "ready" in answer.text.lower()
    assert answer.reply_tokens > 0
