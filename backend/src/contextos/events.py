"""The event log: what the student asked Kubo and how it went (F0.7).

One row per chat turn, with the stage timings from agent/trace.py and, later,
the student's thumbs up or down. Phase F5 learns from these rows.

Privacy: the rows hold what the student said, so they never leave the laptop
and never go to the log file. They are kept EVENT_LOG_DAYS days and at most
EVENT_LOG_MAX_ROWS rows; Settings shows them, exports them and deletes them.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, delete, func, select

from contextos.agent.tools import Reply
from contextos.agent.trace import Turn
from contextos.config import Settings, get_settings
from contextos.models import Event

log = logging.getLogger(__name__)

PRUNE_EVERY = 200  # rows added between trims
MAX_TEXT = 2000


def outcome_of(reply: Reply, turn: Turn) -> str:
    if turn.unclear:
        return "unclear"
    if turn.ai_failed or any(not a.get("ok", True) for a in reply.actions):
        return "failed"
    return "ok"


def record(turn: Turn, *, text: str, source: str, reply: Reply | None = None,
           reply_id: int | None = None, outcome: str | None = None,
           error_id: str | None = None, settings: Settings | None = None) -> Event | None:
    """Save one turn. Uses its own session, so a failed turn can still be recorded.
    Never raises: the event log must not break the chat."""
    settings = settings or get_settings()
    if not settings.event_log_enabled:
        return None
    try:
        from contextos.db import get_engine

        event = Event(
            source=source, text=text[:MAX_TEXT], route=turn.route,
            intent=",".join(turn.intents) or None,
            actions=[{"label": a.get("label"), "ok": bool(a.get("ok"))}
                     for a in reply.actions] if reply else None,
            outcome=outcome or (outcome_of(reply, turn) if reply else "ok"),
            total_ms=turn.elapsed_ms(), stages=turn.stages, ai_requests=turn.ai_requests,
            reply_id=reply_id, error_id=error_id,
        )
        # expire_on_commit=False: the trim below commits again, and the caller reads
        # the event (its id) after this session is closed.
        with Session(get_engine(), expire_on_commit=False) as session:
            session.add(event)
            session.commit()
            session.refresh(event)
            if event.id and event.id % PRUNE_EVERY == 0:
                prune(session, days=settings.event_log_days,
                      max_rows=settings.event_log_max_rows)
        return event
    except Exception as e:
        log.warning("couldn't save the event: %s", type(e).__name__)
        return None


def add_stages(event_id: int, stages: list[dict]) -> None:
    """Stages that end after the event was saved: the orb's voice, which finishes
    speaking after the reply is in the log. Never raises."""
    try:
        from contextos.db import get_engine

        with Session(get_engine()) as session:
            event = session.get(Event, event_id)
            if event is None:
                return
            event.stages = [*(event.stages or []), *stages]  # a new list, so it is saved
            session.add(event)
            session.commit()
    except Exception as e:
        log.warning("couldn't add to event %s: %s", event_id, type(e).__name__)


def prune(session: Session, *, days: int, max_rows: int, now: datetime | None = None) -> int:
    """Drop events older than `days` days, then all but the newest `max_rows`."""
    now = now or datetime.now(UTC)
    removed = 0
    if days > 0:
        removed += session.exec(delete(Event).where(
            Event.at < now - timedelta(days=days))).rowcount
    if max_rows > 0:
        newest_dropped = (select(Event.id).order_by(Event.id.desc())
                          .offset(max_rows).limit(1).scalar_subquery())
        removed += session.exec(delete(Event).where(
            Event.id <= newest_dropped)).rowcount
    session.commit()
    return removed


def count(session: Session) -> int:
    return session.exec(select(func.count()).select_from(Event)).one()


def oldest(session: Session) -> datetime | None:
    return session.exec(select(func.min(Event.at))).one()
