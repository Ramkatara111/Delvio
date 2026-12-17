"""The LLM client: the one place in the project that talks to Gemini.

Every part of the agent (planner, note-taker, report writer, Q&A) will call
`LLMClient.generate()` instead of using the Gemini library directly. That
gives us one place to handle the messy parts of using a free cloud API:

* Busy or rate-limited model  -> wait and retry, waiting longer each time.
* Model keeps failing / gone  -> switch to the fallback model.
* Bad API key or bad request  -> stop at once with a clear error
                                 (retrying would never fix these).
* Call hangs                  -> timeout, then treat it like "busy".

See CHALLENGES.md C-004 for why this is needed.
"""
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx2  # the networking library google-genai uses underneath
from google import genai
from google.genai import errors, types

from research_agent import config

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


class LLMError(RuntimeError):
    """Raised when no model could produce an answer."""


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
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Create the client.

        `client` and `sleep` exist so tests can pass in a fake Gemini and a
        fake sleep (no real network calls, no real waiting). Normal code
        leaves them out.
        """
        self.models = models or [config.GEMINI_MODEL, config.GEMINI_FALLBACK_MODEL]
        self.attempts_per_model = attempts_per_model
        self.retry_base_delay = retry_base_delay
        self._sleep = sleep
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

        Raises:
            LLMError: if every model failed, or the error cannot be fixed by
                retrying (e.g. invalid API key).
        """
        generation_config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if response_schema else None,
            response_schema=response_schema,
        )
        start = time.time()
        attempts = 0
        failures: list[str] = []  # short notes on each failure, for the error message
        purpose = response_schema.__name__ if response_schema else "text"

        for model in self.models:
            for attempt in range(1, self.attempts_per_model + 1):
                attempts += 1
                try:
                    response = self._client.models.generate_content(
                        model=model, contents=prompt, config=generation_config
                    )
                except errors.APIError as error:
                    failures.append(f"{model} try {attempt}: {error.code} {error.status}")
                    logger.warning("LLM %s try %d failed: %s %s", model, attempt, error.code, error.status)
                    if error.code in SKIP_MODEL_STATUS_CODES:
                        break  # this model is unavailable: go to the next model
                    if error.code not in RETRYABLE_STATUS_CODES:
                        raise LLMError(
                            f"Gemini refused the request ({error.code} {error.status}): "
                            f"{error.message}. Retrying will not help; check the API key "
                            "and the request."
                        ) from error
                except httpx2.TransportError as error:
                    # Network problems, including our timeout. Usually temporary.
                    failures.append(f"{model} try {attempt}: network {type(error).__name__}")
                    logger.warning("LLM %s try %d failed: network %s", model, attempt, type(error).__name__)
                else:
                    answer = self._to_response(response, model, start, attempts, failures)
                    logger.debug(
                        "LLM call (%s) ok: model=%s tokens in=%s out=%s time=%.1fs attempts=%d",
                        purpose, model, answer.prompt_tokens, answer.reply_tokens,
                        answer.seconds, answer.attempts,
                    )
                    return answer

                # Wait before retrying the same model, longer each time
                # ("exponential backoff"): 2 s, 4 s, 8 s ...
                if attempt < self.attempts_per_model:
                    self._sleep(self.retry_base_delay * 2 ** (attempt - 1))

        logger.error("LLM call (%s) failed on every model: %s", purpose, "; ".join(failures))
        raise LLMError(
            "All models failed. Attempts: " + "; ".join(failures)
            + ". The free tier may be busy or rate-limited; try again in a minute."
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
