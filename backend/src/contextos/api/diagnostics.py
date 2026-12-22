"""Settings → Diagnostics: is everything healthy, and a report to copy (F0.12).

Nothing here carries file contents, chat text or API keys: error messages
and paths go through errors.redact, and the report says the same things the
page shows.
"""

from __future__ import annotations

import platform
import threading
import time
from collections import deque
from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from contextos import __version__, backup, errors, events, frontend, logs
from contextos.config import get_settings
from contextos.db import database_path, get_engine, get_session
from contextos.llm import get_llm
from contextos.models import ErrorRecord
from contextos.monitor import timings

router = APIRouter(tags=["diagnostics"])

# Asked once at start: the first call can take a quarter of a second on Windows.
PLATFORM = platform.platform(terse=True)

ERRORS_SHOWN = 50


def _start_of_today() -> datetime:
    """Midnight on this laptop, as a UTC time (timings are kept in UTC)."""
    local_midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0,
                                                         microsecond=0)
    return local_midnight.astimezone(UTC)


def _ai(settings) -> dict:
    llm = get_llm()
    provider, model = settings.llm_in_use
    return {
        "provider": provider,
        "model": model,
        "problem": settings.llm_problem,
        "models": llm.status() if llm else [],
        "quota": llm.quota if llm else {},
        "last_answer": llm.last_answer if llm else None,
    }


def _database(request: Request, settings) -> dict:
    check = getattr(request.app.state, "db_check", None) or {"ok": True, "detail": "not checked"}
    path = database_path(get_engine())
    size = None
    if path and path.is_file():
        # Recent changes sit in the write-ahead log until SQLite folds them in.
        wal = path.with_name(path.name + "-wal")
        size = path.stat().st_size + (wal.stat().st_size if wal.is_file() else 0)
    return {"ok": check["ok"], "detail": errors.redact(str(check["detail"])),
            "size_bytes": size, "backups": backup.list_backups(settings.backup_dir)}


def _errors(session: Session) -> list[dict]:
    rows = session.exec(select(ErrorRecord).order_by(ErrorRecord.id.desc())
                        .limit(ERRORS_SHOWN)).all()
    return [{"at": r.at.isoformat(timespec="seconds"), "error_id": r.error_id,
             "source": r.source, "where": r.where, "kind": r.kind, "message": r.message}
            for r in rows]


def _when(iso: str | datetime | None) -> str:
    if iso is None:
        return "-"
    at = datetime.fromisoformat(iso) if isinstance(iso, str) else iso
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return at.astimezone().strftime("%Y-%m-%d %H:%M")


def report(info: dict) -> str:
    """The page as plain text, for pasting into a bug report."""
    ai, db, req = info["ai"], info["database"], info["requests"]
    lines = [
        f"ContextOS diagnostics, {_when(datetime.now(UTC))}",
        f"Version {info['version']}, build {info['build'] or 'none (dev server)'}",
        f"System {info['system']}, Python {info['python']}, port {info['port']}",
        f"Up since {_when(info['started_at'])}",
        "",
        f"AI: {ai['provider']}" + (f" ({ai['model']})" if ai["model"] else "")
        + (f". {ai['problem']}" if ai["problem"] else ""),
    ]
    for m in ai["models"]:
        wait = f", {m['seconds_left']} s left" if m["seconds_left"] else ""
        lines.append(f"  {m['model']}: {m['state']}{wait}")
    for model, q in ai["quota"].items():
        lines.append(f"  {model}: {q['requests_left']} requests left today")
    if ai["last_answer"]:
        lines.append(f"  last answer from {ai['last_answer']['model']} at "
                     f"{_when(ai['last_answer']['at'])}")
    size = _size(db["size_bytes"])
    lines += [
        "",
        f"Database: {'ok' if db['ok'] else 'FAILED CHECK: ' + db['detail']}, {size}, "
        f"{len(db['backups'])} backups" + (f" (newest {db['backups'][0]['name']})"
                                           if db["backups"] else ""),
        f"Event log: {info['events']['count']} events",
        "",
        f"Requests: {req['count']} timed, p50 {_ms(req['p50_ms'])}, p95 {_ms(req['p95_ms'])}",
        "Slowest today:",
    ]
    lines += [f"  {_when(t['at'])}  {t['method']} {t['route']}  {t['status']}  {_ms(t['ms'])}"
              for t in req["slowest_today"]] or ["  none"]
    lines.append("")
    lines.append(f"Errors (latest {min(len(info['errors']), 20)}):")
    lines += [f"  {_when(e['at'])}  {e['error_id']}  {e['source']}  {e['where']}  "
              f"{e['kind']}: {e['message']}" for e in info["errors"][:20]] or ["  none"]
    return "\n".join(lines) + "\n"


def _size(n: int | None) -> str:
    if n is None:
        return "?"
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


def _ms(value: float | None) -> str:
    return "-" if value is None else f"{value:.0f} ms"


@router.get("/diagnostics")
def diagnostics(request: Request, session: Session = Depends(get_session)) -> dict:
    settings = get_settings()
    started = getattr(request.app.state, "started_at", None)
    info = {
        "version": __version__,
        "build": frontend.build_id(),
        "system": PLATFORM,
        "python": platform.python_version(),
        "port": settings.port,
        "started_at": started.isoformat(timespec="seconds") if started else None,
        "ai": _ai(settings),
        "database": _database(request, settings),
        "events": {"count": events.count(session),
                   "oldest": (o.isoformat(timespec="seconds")
                              if (o := events.oldest(session)) else None)},
        "requests": {**timings.summary(),
                     "slowest_today": [
                         {**asdict(t), "at": t.at.isoformat(timespec="seconds")}
                         for t in timings.slowest(_start_of_today(), 10)]},
        "errors": _errors(session),
        "log_file": errors.redact(str(logs.log_path(settings.data_dir))),
    }
    info["report"] = report(info)
    return info


@router.post("/diagnostics/check-ai")
def check_ai() -> dict:
    """Ask the AI for one word, skipping the cache. Spends one request of quota."""
    llm = get_llm()
    if llm is None:
        why = get_settings().llm_problem or "LLM_PROVIDER in backend/.env is none."
        return {"ok": False, "ms": None, "message": f"The AI is off: Kubo uses rules only. {why}"}
    start = time.perf_counter()
    try:
        llm.ping()
    except Exception as e:
        kind = getattr(e, "kind", None)
        why = {"busy": "it is busy right now", "quota": "the free quota is used up",
               "offline": "it can't be reached (is the internet on?)"}.get(kind, str(e))
        return {"ok": False, "ms": round((time.perf_counter() - start) * 1000),
                "message": errors.redact(f"The AI didn't answer: {why}.")}
    ms = round((time.perf_counter() - start) * 1000)
    model = (llm.last_answer or {}).get("model", llm.model)
    return {"ok": True, "ms": ms, "message": f"{model} answered in {ms} ms."}


class AppError(BaseModel):
    """An error the app hit in the browser, reported so it lands in the log too."""

    error_id: str = Field(pattern=r"^[0-9a-f]{6}$")
    where: str = Field(max_length=300)
    kind: str = Field(default="Error", max_length=120)
    message: str = Field(default="", max_length=2000)
    stack: str = Field(default="", max_length=8000)


_reports: deque[float] = deque(maxlen=30)
_reports_lock = threading.Lock()


@router.post("/errors", status_code=204)
def app_error(body: AppError) -> None:
    """At most 30 a minute: a page stuck in a loop must not flood the log."""
    now = time.monotonic()
    with _reports_lock:
        if len(_reports) == _reports.maxlen and now - _reports[0] < 60:
            return
        _reports.append(now)
    errors.report_from_app(body.error_id, where=body.where, kind=body.kind,
                           message=body.message, stack=body.stack)
