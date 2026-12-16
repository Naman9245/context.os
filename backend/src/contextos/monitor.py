"""How long every request takes, and what happens when one fails.

`RequestMonitor` is plain ASGI middleware, the outermost layer of the app:

- it gives each request a short id, written on every log line of that request
  and sent back in the X-Request-Id header;
- it times the request: one over SLOW_MS is logged as slow, and the latest
  few thousand timings stay in memory for the Diagnostics page;
- an exception nobody handled becomes `{detail, error_id}` with status 500,
  and the full trace goes to the log under that id. Expected errors (404,
  409, validation) were already answered further in and pass through as they are.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from contextos import errors, logs

log = logging.getLogger("contextos.requests")

SLOW_MS = 500.0
KEEP = 5000  # timings kept in memory


@dataclass(frozen=True)
class Timing:
    at: datetime  # UTC, when the request finished
    method: str
    route: str  # the route's pattern ("/api/tasks/{task_id}"), never the raw path
    status: int
    ms: float


def percentile(values: list[float], p: float) -> float | None:
    """The p-th percentile (0-100) by the nearest-rank method; None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


class Timings:
    """The latest request timings, shared by every request thread."""

    def __init__(self, keep: int = KEEP):
        self._items: deque[Timing] = deque(maxlen=keep)
        self._lock = threading.Lock()

    def add(self, timing: Timing) -> None:
        with self._lock:
            self._items.append(timing)

    def all(self) -> list[Timing]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def slowest(self, since: datetime, n: int = 10) -> list[Timing]:
        recent = [t for t in self.all() if t.at >= since]
        return sorted(recent, key=lambda t: t.ms, reverse=True)[:n]

    def summary(self) -> dict:
        ms = [t.ms for t in self.all()]
        return {"count": len(ms), "p50_ms": percentile(ms, 50), "p95_ms": percentile(ms, 95)}


timings = Timings()


def route_of(scope: Scope) -> str:
    """The pattern of the route that answered ("/api/tasks/{task_id}"), so ids and
    file names stay out of the timings."""
    raw = str(scope.get("path", ""))
    template = getattr(scope.get("route"), "path_format", None)
    if isinstance(template, str):
        # An included router's route knows only its own part ("/tasks/{task_id}"):
        # fill it in to find where it starts in the real path, and keep the prefix.
        try:
            concrete = template.format(**scope.get("path_params", {}))
        except (KeyError, IndexError, ValueError):
            return template
        if concrete and raw.endswith(concrete):
            return raw[: len(raw) - len(concrete)] + template
        return template
    if raw.startswith("/assets/"):
        return "/assets"
    return "(no route)"


class RequestMonitor:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # the extension's WebSocket, lifespan
            await self.app(scope, receive, send)
            return

        rid = logs.new_request_id()
        token = logs.request_id.set(rid)
        start = time.perf_counter()
        status = 500
        started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                MutableHeaders(scope=message).append("X-Request-Id", rid)
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            eid = errors.report(exc, where=f"{scope.get('method', '?')} {route_of(scope)}")
            if started:  # too late for a friendly answer; the trace is logged
                raise
            status = 500
            response = JSONResponse({"detail": errors.friendly(eid), "error_id": eid},
                                    status_code=500, headers={"X-Request-Id": rid})
            await response(scope, receive, send)
        finally:
            ms = (time.perf_counter() - start) * 1000
            method, route = scope.get("method", "?"), route_of(scope)
            timings.add(Timing(datetime.now(UTC), method, route, status, round(ms, 1)))
            if ms > SLOW_MS:
                log.warning("slow request: %s %s took %.0f ms (status %d)", method, route, ms,
                            status)
            logs.request_id.reset(token)
