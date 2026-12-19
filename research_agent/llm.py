"""The LLM client: the one place in the project that talks to Gemini.

Every part of the agent (planner, note-taker, report writer, Q&A) will call
`LLMClient.generate()` instead of using the Gemini library directly. That
gives us one place to handle the messy parts of using a free cloud API:

* Busy or rate-limited model  -> wait and retry, waiting longer each time.
* Model keeps failing / gone  -> switch to the fallback model.
* All models busy             -> cool down, then one more pass (C-013).
* Daily free quota used up    -> skip that model until the quota resets;
                                 if every model is out: LLMQuotaError.
* Bad API key or bad request  -> stop at once with a clear error
                                 (retrying would never fix these).
* Call hangs                  -> timeout, then treat it like "busy".
* Caller's time limit is up   -> LLMTimeLimitError (D-089: e.g. 60 s for one page's notes).

Every wait is announced to whoever is listening (9c): wrap work in
`with report_waits(listener):` and the listener gets an LLMWait, e.g.
"Gemini is busy, waiting… retrying in 20 s (try 2 of 3)", before the wait.

See CHALLENGES.md C-004, C-005 and C-013 for why this is needed.
"""
import logging
import math
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Callable

import httpx2  # the networking library google-genai uses underneath
from google import genai
from google.genai import errors, types

from research_agent import config
from research_agent.usage import GEMINI, UsageLedger

logger = logging.getLogger(__name__)

# HTTP status codes worth retrying, because they are usually temporary:
#   429 = too many requests (free-tier rate limit)
#   500 / 502 / 504 = server-side hiccup
#   503 = "model is experiencing high demand"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

# 404 = this model does not exist for our key. Retrying the same model is
# pointless, but another model may work, so we move on to the fallback.
SKIP_MODEL_STATUS_CODES = {404}

# Anything else (400 bad request / invalid key, 401, 403 permission denied)
# is a problem with our request or key: we stop immediately.


# Tries that can't even connect before we decide there is no internet.
CONNECT_TRIES = 2

# Why we wait before trying again, in the words the user sees (9c).
BUSY = "Gemini is busy"
RATE_LIMITED = "Gemini's per-minute limit was reached"
SERVER_PROBLEM = "Gemini had a problem"
NO_ANSWER = "No answer from Gemini"
ALL_BUSY = "All Gemini models are busy"
PACING = "Keeping under Gemini's free limit of 15 requests a minute"   # our own limiter (D-088)


@dataclass
class LLMWait:
    """One wait before Gemini is tried again: shown live, so the screen never looks frozen (9c)."""

    reason: str      # e.g. BUSY
    seconds: float   # how long we wait
    attempt: str     # which try comes next, e.g. "try 2 of 3" ("" when it isn't a retry)
    until: float     # when the next try starts (seconds since 1970, like time.time())
    next: str = "retrying"   # what happens after the wait: "retrying", or "next request" (pacing)

    @property
    def message(self) -> str:
        text = f"{self.reason}, waiting… {self.next} in {math.ceil(self.seconds)} s"
        return f"{text} ({self.attempt})" if self.attempt else text

    def to_dict(self) -> dict:
        return {"reason": self.reason, "seconds": self.seconds, "attempt": self.attempt,
                "until": self.until, "next": self.next, "message": self.message}


# Who is told about waits right now. A ContextVar is a variable with its own value in each
# thread, so two research jobs or questions running at once each tell their own listener.
_wait_listener: ContextVar[Callable[[LLMWait], None] | None] = ContextVar("llm_wait_listener", default=None)


@contextmanager
def report_waits(listener: Callable[[LLMWait], None]) -> Iterator[None]:
    """While inside this `with` block, every LLMClient wait (busy, rate limit, cool-down)
    is passed to `listener` first. Used by research progress, the CLI and the Ask tab."""
    token = _wait_listener.set(listener)
    try:
        yield
    finally:
        _wait_listener.reset(token)


def _reason_for(code: int | None) -> str:
    """The words for a failed try: an HTTP status from Gemini, or None for a network problem."""
    if code is None:
        return NO_ANSWER
    if code == 429:
        return RATE_LIMITED
    if code == 503:
        return BUSY
    return SERVER_PROBLEM


def refusal_message(error: errors.APIError) -> str:
    """A clear sentence for an error that retrying can't fix (e.g. a wrong API key)."""
    text = (error.message or "").strip().rstrip(".")
    if "API key not valid" in text or "API_KEY_INVALID" in text:
        return ("Gemini rejected the API key. Check GEMINI_API_KEY in .env "
                "(a free key comes from https://aistudio.google.com).")
    return (f"Gemini refused the request ({error.code} {error.status}): {text}. "
            "Retrying will not help; check the API key and the request.")


class LLMError(RuntimeError):
    """Raised when no model could produce an answer."""


class LLMConnectionError(LLMError):
    """Gemini's servers can't be reached at all: most likely no internet (Phase 8)."""


# Within a time limit, a try that would have less than this long isn't started.
MIN_TRY_SECONDS = 2.0


class LLMTimeLimitError(LLMError):
    """The caller's `time_limit` ran out before Gemini answered (D-089)."""


class LLMQuotaError(LLMError):
    """Raised when every model's free quota is used up (e.g. for the day).

    A subclass of LLMError, so code that handles LLMError still works; code
    that wants to stop early (the researcher) can catch this one specially.
    """


@dataclass
class LLMResponse:
    """The answer from the LLM plus useful facts about the call."""

    text: str
    model: str            # which model actually answered (main or fallback)
    prompt_tokens: int    # tokens we sent
    reply_tokens: int     # tokens the model wrote
    seconds: float        # total time, including any retries
    attempts: int         # total calls made, including failed ones
    failures: list[str]   # why earlier attempts failed (empty if first try worked)


class LLMClient:
    """Calls Gemini with retries and a fallback model.

    Example:
        llm = LLMClient()
        answer = llm.generate("What is RAG?", system="Answer in one sentence.")
        print(answer.text)
    """

    def __init__(
        self,
        models: list[str] | None = None,
        attempts_per_model: int = config.LLM_ATTEMPTS_PER_MODEL,
        retry_base_delay: float = config.LLM_RETRY_BASE_DELAY,
        timeout_seconds: float = config.LLM_TIMEOUT_SECONDS,
        passes: int = config.LLM_PASSES,
        cooldown_seconds: float = config.LLM_COOLDOWN_SECONDS,
        max_rate_limit_wait: float = config.LLM_MAX_RATE_LIMIT_WAIT_SECONDS,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        usage: UsageLedger | None = None,
        limiter=None,
    ) -> None:
        """Create the client.

        `client`, `sleep` and `clock` exist so tests can pass in a fake
        Gemini, a fake sleep and a fake clock (no real network calls, no
        real waiting). Normal code leaves them out.

        Every successful real call is recorded in the usage ledger (D-074);
        with a fake `client` nothing is recorded unless `usage` is given.
        Every real request also goes through the shared limiter (D-088: at most
        3 at once, 14 a minute); a fake `client` has none unless `limiter` is given.
        """
        self.models = models or [config.GEMINI_MODEL, config.GEMINI_FALLBACK_MODEL]
        self.attempts_per_model = attempts_per_model
        self.retry_base_delay = retry_base_delay
        self.timeout_seconds = timeout_seconds   # one try gives up after this long
        self.passes = passes
        self.cooldown_seconds = cooldown_seconds
        self.max_rate_limit_wait = max_rate_limit_wait
        self._sleep = sleep
        self._clock = clock
        # Models whose quota is used up, with the time (clock()) it resets.
        # Kept for the life of this client, so later calls skip them at once.
        self._out_of_quota_until: dict[str, float] = {}
        if usage is None and client is None:
            usage = UsageLedger()           # real Gemini: record what we spend
        self._usage = usage
        if limiter is None and client is None:
            from research_agent.limiter import GEMINI_LIMITER
            limiter = GEMINI_LIMITER        # real Gemini: share the program's limiter
        self._limiter = limiter
        if client is None:
            client = genai.Client(
                api_key=config.get_api_key("GEMINI_API_KEY"),
                # The library measures timeouts in milliseconds.
                http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
            )
        self._client = client

    def generate(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float | None = None,
        response_schema: type | None = None,
        time_limit: float | None = None,
        images: list[tuple[bytes, str]] | None = None,
    ) -> LLMResponse:
        """Send `prompt` to the LLM and return its answer.

        Args:
            prompt: the question or task for the model.
            system: optional "system instruction" - standing rules for the
                model, e.g. "You are a careful research assistant."
            temperature: optional randomness, 0 = focused/repeatable,
                higher = more creative. None uses the model's default.
            response_schema: optional pydantic model class. If given, the
                model must reply with JSON in exactly that shape
                ("structured output"); parse it with
                `MyModel.model_validate_json(answer.text)`.
            time_limit: optional seconds for the whole call, all tries and
                waits included (D-089). No new try starts after it, each try's
                timeout and each wait are cut to the time left. A thread can't
                be stopped from outside, so the call itself watches the time.
            images: optional pictures for the model to look at, as (bytes,
                MIME type) pairs, e.g. (photo, "image/png") (9f, D-093). They
                are sent with the prompt and never logged or saved here.

        Raises:
            LLMTimeLimitError: if `time_limit` ran out first.
            LLMError: if every model failed, or the error cannot be fixed by
                retrying (e.g. invalid API key).
        """
        generation_config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if response_schema else None,
            response_schema=response_schema,
        )
        # A picture goes first, then the question about it (Google's advice for image prompts).
        contents: Any = prompt
        if images:
            contents = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in images] + [prompt]
        start = time.time()
        attempts = 0
        failures: list[str] = []  # short notes on each failure, for the error message
        connect_failures = 0      # tries that could not even connect (no internet?)
        purpose = response_schema.__name__ if response_schema else "text"
        deadline = None if time_limit is None else self._clock() + time_limit

        def time_up() -> LLMTimeLimitError:
            logger.warning("LLM call (%s) gave up: no answer within its %.0fs time limit (%s)",
                           purpose, time_limit, "; ".join(failures) or "no failure yet")
            return LLMTimeLimitError(f"No answer from Gemini within {time_limit:.0f} s.")

        def wait(seconds: float, reason: str, attempt: str) -> None:
            # Never wait past the deadline: if the next try couldn't start in time, stop now.
            if deadline is not None and self._clock() + seconds >= deadline:
                raise time_up()
            self._wait(seconds, reason, attempt)

        def try_config() -> types.GenerateContentConfig:
            # Within a time limit, one try may only wait for the time that is left.
            if deadline is None:
                return generation_config
            left = deadline - self._clock()
            if left <= MIN_TRY_SECONDS:
                raise time_up()
            timeout = min(self.timeout_seconds, left)
            return generation_config.model_copy(
                update={"http_options": types.HttpOptions(timeout=int(timeout * 1000))})

        for pass_number in range(1, self.passes + 1):
            models = self._available_models()
            if not models:
                raise self._quota_error(purpose)
            if pass_number > 1:
                # Every model failed with temporary errors: the free tier is
                # busy. Busy spells are usually short (C-013), so cool down
                # and go through the models once more.
                logger.warning(
                    "LLM call (%s): all models busy, waiting %.0fs before pass %d",
                    purpose, self.cooldown_seconds, pass_number,
                )
                wait(self.cooldown_seconds, ALL_BUSY, f"round {pass_number} of {self.passes}")

            for model in models:
                # Which try comes next, in words: "try 2 of 3" (", fallback model" after switching).
                def next_try(attempt: int, model: str = model) -> str:
                    fallback = ", fallback model" if model != self.models[0] else ""
                    return f"try {attempt + 1} of {self.attempts_per_model}{fallback}"

                for attempt in range(1, self.attempts_per_model + 1):
                    attempts += 1
                    reason = BUSY
                    config_for_try = try_config()      # raises LLMTimeLimitError if time is up
                    try:
                        with self._slot():          # waits if 3 are running or 14 started this minute
                            response = self._client.models.generate_content(
                                model=model, contents=contents, config=config_for_try
                            )
                    except errors.APIError as error:
                        failures.append(f"{model} try {attempt}: {error.code} {error.status}")
                        self._record_failed_try(model, purpose, f"{error.code} {error.status}")
                        logger.warning("LLM %s try %d failed: %s %s", model, attempt, error.code, error.status)
                        if error.code in SKIP_MODEL_STATUS_CODES:
                            break  # this model is unavailable: go to the next model
                        if error.code not in RETRYABLE_STATUS_CODES:
                            raise LLMError(refusal_message(error)) from error
                        reason = _reason_for(error.code)
                        if error.code == 429:
                            retry_wait = retry_delay_seconds(error)
                            # Which limit was hit (per day? per minute? tokens?) - C-016.
                            logger.warning(
                                "LLM %s quota details: %s; retry delay: %s", model,
                                quota_details(error),
                                "not given" if retry_wait is None else describe_duration(retry_wait),
                            )
                            if retry_wait is not None and retry_wait > self.max_rate_limit_wait:
                                # e.g. "retry in 18h": the daily free quota is used
                                # up. Skip this model now and in later calls.
                                self._mark_out_of_quota(model, retry_wait)
                                break
                            if retry_wait is not None and attempt < self.attempts_per_model:
                                # A short limit (per minute): wait as told, then retry.
                                wait(retry_wait, RATE_LIMITED, next_try(attempt))
                                continue
                    except httpx2.TransportError as error:
                        # Network problems, including our timeout. Usually temporary.
                        failures.append(f"{model} try {attempt}: network {type(error).__name__}")
                        logger.warning("LLM %s try %d failed: network %s", model, attempt, type(error).__name__)
                        reason = _reason_for(None)
                        if not isinstance(error, httpx2.ConnectError):
                            # It reached Google (e.g. a timeout), so Google counts it (C-032).
                            self._record_failed_try(model, purpose, f"network {type(error).__name__}")
                        if isinstance(error, httpx2.ConnectError):
                            # Not even a connection. Every model lives on the same
                            # servers, so after a second try stop, instead of
                            # retrying for minutes (Phase 8).
                            connect_failures += 1
                            if connect_failures >= CONNECT_TRIES:
                                raise LLMConnectionError(
                                    "Can't reach Gemini: there is no connection to Google's servers. "
                                    "Check your internet connection, then try again."
                                ) from error
                    else:
                        answer = self._to_response(response, model, start, attempts, failures)
                        logger.debug(
                            "LLM call (%s) ok: model=%s tokens in=%s out=%s time=%.1fs attempts=%d",
                            purpose, model, answer.prompt_tokens, answer.reply_tokens,
                            answer.seconds, answer.attempts,
                        )
                        if self._usage:
                            self._usage.record(GEMINI, model=model, purpose=purpose,
                                               prompt_tokens=answer.prompt_tokens, reply_tokens=answer.reply_tokens)
                        return answer

                    # Wait before retrying the same model, longer each time
                    # ("exponential backoff"): 2 s, 4 s, 8 s ...
                    if attempt < self.attempts_per_model:
                        wait(self.retry_base_delay * 2 ** (attempt - 1), reason, next_try(attempt))

        if not self._available_models():
            raise self._quota_error(purpose)
        logger.error("LLM call (%s) failed on every model: %s", purpose, "; ".join(failures))
        raise LLMError(
            "All models failed. Attempts: " + "; ".join(failures)
            + ". The free tier may be busy or rate-limited; try again in a minute."
        )

    def _record_failed_try(self, model: str, purpose: str, failure: str) -> None:
        """A failed request still counts towards Google's daily limit (C-032): note it in the ledger."""
        if self._usage:
            self._usage.record(GEMINI, model=model, purpose=purpose, failed=failure)

    def _wait(self, seconds: float, reason: str, attempt: str) -> None:
        """Wait before trying again, after telling the listener (if any) why and for how long."""
        self._announce(LLMWait(reason, seconds, attempt, until=self._clock() + seconds))
        self._sleep(seconds)

    def _announce(self, info: LLMWait) -> None:
        """Log a wait and tell the listener (if any) about it."""
        logger.info("LLM waiting %.1fs: %s", info.seconds, info.message)   # timing.py reads this from logs
        listener = _wait_listener.get()
        if listener is not None:
            listener(info)

    def _slot(self):
        """A place in the shared limiter (D-088); a per-minute wait is announced like the others."""
        if self._limiter is None:
            return nullcontext()
        return self._limiter.slot(on_wait=lambda seconds: self._announce(LLMWait(
            PACING, seconds, "", until=self._clock() + seconds, next="next request")))

    # --- Quota bookkeeping ---------------------------------------------------------

    def out_of_quota(self) -> bool:
        """True if every model's free quota is known to be used up right now.

        Callers use it to skip retries that cannot work (C-016).
        """
        return not self._available_models()

    def _available_models(self) -> list[str]:
        """The models whose quota is not known to be used up right now."""
        now = self._clock()
        return [m for m in self.models if self._out_of_quota_until.get(m, 0.0) <= now]

    def _mark_out_of_quota(self, model: str, wait_seconds: float) -> None:
        self._out_of_quota_until[model] = self._clock() + wait_seconds
        logger.warning(
            "LLM %s: free quota used up, skipping it for %s", model, describe_duration(wait_seconds)
        )

    def _quota_error(self, purpose: str) -> LLMQuotaError:
        now = self._clock()
        resets = ", ".join(
            f"{model} in {describe_duration(until - now)}"
            for model, until in self._out_of_quota_until.items()
        )
        logger.error("LLM call (%s): every model is out of free quota (%s)", purpose, resets)
        return LLMQuotaError(
            f"The free Gemini quota is used up for every model (resets: {resets}). "
            "Try again later."
        )

    @staticmethod
    def _to_response(
        response: Any, model: str, start: float, attempts: int, failures: list[str]
    ) -> LLMResponse:
        """Turn the library's response object into our simple LLMResponse."""
        usage = response.usage_metadata
        return LLMResponse(
            text=response.text or "",
            model=model,
            prompt_tokens=(usage.prompt_token_count or 0) if usage else 0,
            reply_tokens=(usage.candidates_token_count or 0) if usage else 0,
            seconds=time.time() - start,
            attempts=attempts,
            failures=failures,
        )


def retry_delay_seconds(error: errors.APIError) -> float | None:
    """How long a 429 error tells us to wait, in seconds (None if it doesn't say).

    Gemini puts it in the error details as RetryInfo, e.g. {"retryDelay": "67031s"}.
    """
    details = error.details if isinstance(error.details, dict) else {}
    for item in details.get("error", {}).get("details", []) or []:
        if isinstance(item, dict) and "RetryInfo" in str(item.get("@type", "")):
            match = re.fullmatch(r"\s*([0-9.]+)s\s*", str(item.get("retryDelay", "")))
            if match:
                return float(match.group(1))
    return None


def quota_details(error: errors.APIError) -> str:
    """Which quota a 429 says was exceeded, from its QuotaFailure details.

    e.g. "GenerateRequestsPerDayPerProjectPerModel-FreeTier (limit 20, model
    gemini-3.8-flash)". Several violations are joined with "; ". Returns
    "none given" if the error has no such details.
    """
    details = error.details if isinstance(error.details, dict) else {}
    found = []
    for item in details.get("error", {}).get("details", []) or []:
        if not (isinstance(item, dict) and "QuotaFailure" in str(item.get("@type", ""))):
            continue
        for violation in item.get("violations", []) or []:
            name = violation.get("quotaId") or violation.get("quotaMetric") or "unknown quota"
            extra = []
            if violation.get("quotaValue"):
                extra.append(f"limit {violation['quotaValue']}")
            model = (violation.get("quotaDimensions") or {}).get("model")
            if model:
                extra.append(f"model {model}")
            found.append(f"{name} ({', '.join(extra)})" if extra else name)
    return "; ".join(found) or "none given"


def describe_duration(seconds: float) -> str:
    """e.g. 67031 -> '18h 37m', 45 -> '45s'."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"
