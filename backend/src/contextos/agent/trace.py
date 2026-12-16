"""What one chat turn did and how long each part took, for the event log.

A turn runs inside `with traced(turn_id) as turn:`. Code anywhere below adds
its stages with `with stage("rules"):` without passing anything around (the
turn lives in a ContextVar). Outside a turn `stage()` only yields, so the
organiser, which shares the LLM code, is not traced.

The same object carries the turn's limits:
- Stop: the app calls `cancel(turn_id)`; `turn.check()` raises TurnCancelled at
  the next safe point (before an AI request starts, before an action runs).
- Time: no new AI request starts after the turn's budget (CHAT_TURN_SECONDS).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


class TurnCancelled(BaseException):
    """The student pressed Stop. A BaseException, so `except Exception` in the
    code that handles AI failures cannot swallow it."""


@dataclass
class Turn:
    id: str | None = None
    budget_seconds: float | None = None
    started: float = field(default_factory=time.perf_counter)
    stages: list[dict] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)
    ai_requests: int = 0
    route: str = "rules"  # becomes "ai" once the AI is asked
    unclear: bool = False  # Kubo couldn't tell what was wanted
    ai_failed: bool = False  # the AI was asked and could not answer
    step: int | None = None  # which step of "do X and then Y" is running

    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 1)

    def seconds_left(self) -> float | None:
        if self.budget_seconds is None:
            return None
        return self.budget_seconds - (time.perf_counter() - self.started)

    def out_of_time(self) -> bool:
        left = self.seconds_left()
        return left is not None and left <= 0

    def check(self) -> None:
        """Raise TurnCancelled if the student pressed Stop."""
        if self.id is not None and is_cancelled(self.id):
            raise TurnCancelled(self.id)


_turn: ContextVar[Turn | None] = ContextVar("contextos_turn", default=None)


def current() -> Turn | None:
    return _turn.get()


@contextmanager
def traced(turn_id: str | None = None, *, budget_seconds: float | None = None) -> Iterator[Turn]:
    turn = Turn(id=turn_id, budget_seconds=budget_seconds)
    token = _turn.set(turn)
    try:
        yield turn
    finally:
        _turn.reset(token)
        if turn_id is not None:
            _forget(turn_id)


@contextmanager
def stage(name: str, **info: object) -> Iterator[dict]:
    """Time one stage of the current turn. `info` and anything the caller adds to
    the yielded dict are saved with it."""
    turn = _turn.get()
    record: dict = {"stage": name, **info}
    if turn is None:
        yield record
        return
    if turn.step is not None:
        record["step"] = turn.step
    start = time.perf_counter()
    turn.stages.append(record)  # in the order they start; "ms" is added when it ends
    try:
        yield record
    except TurnCancelled:
        record["stopped"] = True
        raise
    except Exception as e:
        record["ok"] = False
        record.setdefault("error", type(e).__name__)
        raise
    finally:
        record["ms"] = round((time.perf_counter() - start) * 1000, 1)


def note_intent(name: str | None) -> None:
    turn = _turn.get()
    if turn is not None and name and name not in turn.intents:
        turn.intents.append(name)


def note_ai_request(model: str, *, ok: bool, ms: float, error: str | None = None) -> None:
    """One request sent to an AI model (the LLM layer calls this for each attempt)."""
    turn = _turn.get()
    if turn is None:
        return
    turn.ai_requests += 1
    turn.route = "ai"
    entry: dict = {"model": model, "ok": ok, "ms": round(ms, 1)}
    if error:
        entry["error"] = error
    # It belongs to the AI stage still running (the one without "ms" yet).
    running = next((s for s in reversed(turn.stages) if s["stage"] == "ai" and "ms" not in s),
                   None)
    if running is not None:
        running.setdefault("attempts", []).append(entry)


def note_cached() -> None:
    """The AI's answer came from the disk cache: no request was spent."""
    turn = _turn.get()
    if turn is None:
        return
    turn.route = "ai"
    running = next((s for s in reversed(turn.stages) if s["stage"] == "ai" and "ms" not in s),
                   None)
    if running is not None:
        running["cached"] = True


def mark(**flags: bool) -> None:
    """Note how the turn went: unclear=True, ai_failed=True."""
    turn = _turn.get()
    if turn is not None:
        for key, value in flags.items():
            setattr(turn, key, value)


# -- Stop --------------------------------------------------------------------

_cancelled: dict[str, float] = {}
_lock = threading.Lock()
_FORGET_AFTER = 600.0  # a stop for a turn that never arrives is dropped after 10 min


def cancel(turn_id: str) -> None:
    """The student pressed Stop on this turn (it may not have reached us yet)."""
    now = time.monotonic()
    with _lock:
        for tid, at in list(_cancelled.items()):
            if now - at > _FORGET_AFTER:
                del _cancelled[tid]
        _cancelled[turn_id] = now


def is_cancelled(turn_id: str) -> bool:
    with _lock:
        return turn_id in _cancelled


def _forget(turn_id: str) -> None:
    with _lock:
        _cancelled.pop(turn_id, None)
