"""The provider interface every LLM backend implements.

Subclasses only implement `_request` (one HTTP call to one model). This base
class owns everything a free tier needs around that call:

- a rate limiter per model, so each stays under its requests-per-minute quota;
- a chain of fallback models: free tiers are per model, and Google's models
  take turns being overloaded, so a busy model is skipped at once for the next;
- retries with backoff only on the last model in the chain;
- an on-disk cache, so re-scanning a file never spends quota twice;
- JSON mode validated against a Pydantic model, with one repair retry;
- inside a chat turn (agent/trace.py), where somebody is waiting: each request
  is recorded for the event log, Stop is honoured before a request starts, a few
  quick messages need not wait for their even spacing, a model with a backup gets
  only a few seconds to answer, and no request outlives the turn.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError

from contextos.agent import trace
from contextos.llm.cache import LLMCache
from contextos.llm.ratelimit import RateLimiter

T = TypeVar("T", bound=BaseModel)

STEADY = 0.2  # the temperature for sorting files and reading names: the same answer each time


class LLMError(Exception):
    """A request failed in a way retrying will not fix (bad key, bad request...)."""


class TransientLLMError(LLMError):
    """The model is busy or rate-limited - worth retrying, or trying the fallback.
    `network` is True when the request never got an answer (no internet, say)."""

    def __init__(self, message: str, retry_after: float | None = None, *,
                 network: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.network = network


class ModelUnavailable(LLMError):
    """This model cannot answer for a long while - retired (404) or out of quota (a
    free tier's daily limit). Go to the fallback, and leave this model alone until
    `retry_after` seconds have passed."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


# A 429 asking us to wait longer than this is a used-up quota, not a burst limit.
QUOTA_WAIT_SECONDS = 30.0

# In a chat turn, how long a model may take while another could be asked instead: an
# overloaded Gemini model can hang for a minute, longer than the whole turn. The fast
# models answer in 1 to 4 seconds.
CHAT_PATIENCE_SECONDS = 8.0
# In a chat turn, how many requests may go ahead of the even spacing.
CHAT_AHEAD = 3
# A model that stays busy is left alone for longer each time, up to this.
MAX_COOLDOWN_SECONDS = 15 * 60.0


UnavailableKind = Literal["busy", "quota", "offline", "slow"]


class LLMUnavailable(LLMError):
    """No model could answer. `kind` says why, so the user can be told the truth:
    "busy" (try again in a minute), "quota" (used up for today), "offline" (no
    model could be reached at all) or "slow" (the chat turn ran out of time)."""

    def __init__(self, message: str, kind: UnavailableKind = "busy"):
        super().__init__(message)
        self.kind = kind


def model_chain(model: str, fallbacks: str | Sequence[str] | None) -> list[str]:
    """[main, *fallbacks] without blanks or repeats. Fallbacks may be "a,b,c"."""
    if isinstance(fallbacks, str):
        fallbacks = fallbacks.split(",")
    chain: list[str] = []
    for m in [model, *(fallbacks or [])]:
        m = m.strip()
        if m and m not in chain:
            chain.append(m)
    return chain


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json_text(text: str) -> object:
    """Parse model output as JSON, tolerating ```json fences around it."""
    return json.loads(_FENCE.sub("", text.strip()))


class LLMProvider:
    name = "base"

    def __init__(
        self,
        model: str,
        fallbacks: str | Sequence[str] | None = None,
        *,
        requests_per_minute: int = 0,
        cache: LLMCache | None = None,
        max_retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        cooldown_seconds: float = 60.0,
    ):
        self.models = model_chain(model, fallbacks)
        self.model = self.models[0]
        self.requests_per_minute = requests_per_minute
        self.cache = cache
        self.max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self.cooldown_seconds = cooldown_seconds
        self._limiters: dict[str, RateLimiter] = {}
        # model -> (clock time before which it is not worth asking, why). Saves
        # paying for a busy or exhausted model on every request.
        self._cooldown: dict[str, tuple[float, str]] = {}
        self._busy_in_a_row: dict[str, int] = {}
        # For Diagnostics: requests left per model when the provider says (Groq
        # does, Gemini doesn't), and the last model that answered.
        self.quota: dict[str, dict] = {}
        self.last_answer: dict | None = None

    def _limiter(self, model: str) -> RateLimiter:
        if model not in self._limiters:
            self._limiters[model] = RateLimiter(self.requests_per_minute, sleep=self._sleep)
        return self._limiters[model]

    # -- subclass hook -----------------------------------------------------

    def _request(self, model: str, system: str, prompt: str, json_mode: bool, *,
                 temperature: float, timeout: float | None) -> str:
        """Send one request to one model and return the text of the reply. `timeout` is
        how many seconds it may take (None: the provider's own LLM_TIMEOUT_SECONDS).

        Raise TransientLLMError for busy/rate-limit/network errors and LLMError
        for anything else.
        """
        raise NotImplementedError

    # -- public API --------------------------------------------------------

    def complete(self, prompt: str, *, system: str = "", json_mode: bool = False,
                 temperature: float = STEADY) -> str:
        key = None
        if self.cache is not None:
            key = self.cache.key(self.name, self.model, system, prompt, json_mode)
            cached = self.cache.get(key)
            if cached is not None:
                trace.note_cached()
                return cached

        text = self._with_fallback(system, prompt, json_mode, temperature)

        if self.cache is not None and key is not None:
            self.cache.put(key, text)
        return text

    def complete_json(self, prompt: str, schema: type[T], *, system: str = "",
                      temperature: float = STEADY) -> T:
        """Ask for JSON matching `schema`. One repair attempt if the reply is invalid."""
        instructions = (
            f"{system}\n\nRespond with a single JSON object only, no prose. "
            f"It must validate against this JSON Schema:\n"
            f"{json.dumps(schema.model_json_schema())}"
        ).strip()

        text = self.complete(prompt, system=instructions, json_mode=True,
                             temperature=temperature)
        try:
            return schema.model_validate(parse_json_text(text))
        except (ValueError, ValidationError) as first_error:
            if self.cache is not None:
                self.cache.drop(self.cache.key(self.name, self.model, instructions, prompt, True))
            repair = (
                f"{prompt}\n\nYour previous reply was not valid:\n{text[:2000]}\n"
                f"Error: {str(first_error)[:500]}\nReply again with corrected JSON only."
            )
            text = self.complete(repair, system=instructions, json_mode=True,
                                 temperature=temperature)
            try:
                return schema.model_validate(parse_json_text(text))
            except (ValueError, ValidationError) as e:
                raise LLMError(f"model did not return valid JSON: {e}") from e

    # -- retry / fallback ----------------------------------------------------

    def ping(self) -> str:
        """Ask for a one-word answer, skipping the cache: is the AI answering right now?"""
        return self._with_fallback("", "Reply with the single word OK.", False)

    def status(self) -> list[dict]:
        """Each model in the chain, and whether it is worth asking right now."""
        now = self._clock()
        out = []
        for model in self.models:
            until, why = self._cooldown.get(model, (0.0, ""))
            if until > now:
                state = "out of quota" if why == "quota" else "busy"
                out.append({"model": model, "state": state, "seconds_left": round(until - now)})
            else:
                out.append({"model": model, "state": "ready", "seconds_left": None})
        return out

    def _rest(self, model: str) -> None:
        """Leave a busy model alone: a minute, then two, four... Every try at one that
        stays overloaded makes somebody wait for nothing."""
        times = self._busy_in_a_row[model] = self._busy_in_a_row.get(model, 0) + 1
        seconds = min(self.cooldown_seconds * 2 ** (times - 1),
                      max(MAX_COOLDOWN_SECONDS, self.cooldown_seconds))
        self._cooldown[model] = (self._clock() + seconds, "busy")

    def _with_fallback(self, system: str, prompt: str, json_mode: bool,
                       temperature: float = STEADY) -> str:
        now = self._clock()
        cooling = {m: why for m, (until, why) in self._cooldown.items() if until > now}
        ready = [m for m in self.models if m not in cooling]
        if not ready:
            # Busy models may have recovered - better to try them than to give up.
            ready = [m for m in self.models if cooling.get(m) == "busy"]
        if not ready:
            raise LLMUnavailable(f"{', '.join(self.models)} are out of quota for now",
                                 kind="quota")
        last: LLMError | None = None
        busy = False
        offline = True  # until some model answers anything at all
        for i, model in enumerate(ready):
            is_last = i == len(ready) - 1
            try:
                # A busy model is skipped at once while others remain: the next one is
                # more likely to answer than a retry is. Only the last one is retried.
                return self._with_retries(model, system, prompt, json_mode, temperature,
                                          retries=self.max_retries if is_last else 0,
                                          has_backup=not is_last)
            except ModelUnavailable as e:
                last = e
                offline = False
                wait = e.retry_after if e.retry_after is not None else 24 * 3600
                self._cooldown[model] = (self._clock() + min(wait, 24 * 3600), "quota")
            except TransientLLMError as e:
                last = e
                busy = True
                offline = offline and e.network
                if not is_last:
                    self._rest(model)
        kind: UnavailableKind = "offline" if offline else "busy" if busy else "quota"
        raise LLMUnavailable(f"no model could answer ({', '.join(ready)}): {last}",
                             kind=kind) from last

    @staticmethod
    def _patience(turn: trace.Turn | None, has_backup: bool) -> float | None:
        """How many seconds a request may take; None is the provider's own timeout."""
        if turn is None:
            return None  # nobody is waiting: a scan
        left = turn.seconds_left()
        limits = [s for s in (left, CHAT_PATIENCE_SECONDS if has_backup else None)
                  if s is not None]
        return max(1.0, min(limits)) if limits else None

    def _with_retries(self, model: str, system: str, prompt: str, json_mode: bool,
                      temperature: float, retries: int, has_backup: bool) -> str:
        turn = trace.current()
        for attempt in range(retries + 1):
            if turn is not None:
                turn.check()  # Stop was pressed while we waited: start nothing new
                if turn.out_of_time():
                    raise LLMUnavailable("the chat turn ran out of time", kind="slow")
            self._limiter(model).acquire(ahead=CHAT_AHEAD if turn is not None else 0)
            start = time.perf_counter()
            try:
                text = self._request(model, system, prompt, json_mode, temperature=temperature,
                                     timeout=self._patience(turn, has_backup))
            except TransientLLMError as e:
                trace.note_ai_request(model, ok=False, ms=_ms(start),
                                      error="offline" if e.network else "busy")
                if attempt == retries:
                    raise
                backoff = 2.0 * (2**attempt)  # 2s, 4s, 8s...
                wait = min(e.retry_after or backoff, 30.0)
                left = turn.seconds_left() if turn is not None else None
                if left is not None and wait >= left:
                    raise  # waiting would outlast the turn
                self._sleep(wait)
                continue
            except LLMError as e:
                trace.note_ai_request(model, ok=False, ms=_ms(start), error=type(e).__name__)
                raise
            trace.note_ai_request(model, ok=True, ms=_ms(start))
            self._busy_in_a_row.pop(model, None)
            self.last_answer = {"model": model, "at": datetime.now(UTC).isoformat(
                timespec="seconds")}
            return text
        raise AssertionError("unreachable")


def _ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000
