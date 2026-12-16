"""The event log in Settings: see it, export it, delete it. It never leaves the laptop."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlmodel import Session, delete, select

from contextos import events
from contextos.config import get_settings
from contextos.db import get_engine, get_session
from contextos.models import Event

router = APIRouter(prefix="/events", tags=["events"])


class EventOut(BaseModel):
    id: int
    at: datetime
    source: str
    text: str
    route: str
    intent: str | None
    actions: list[dict] | None
    outcome: str
    total_ms: float
    stages: list[dict] | None
    ai_requests: int
    feedback: str | None
    correction: str | None
    error_id: str | None


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    oldest: datetime | None
    # How long they are kept, so Settings can say so.
    enabled: bool
    keep_days: int
    max_rows: int


@router.get("", response_model=EventPage)
def list_events(limit: int = Query(50, ge=1, le=500), before_id: int | None = None,
                session: Session = Depends(get_session)) -> EventPage:
    """The newest events first; `before_id` pages further back."""
    query = select(Event).order_by(Event.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(Event.id < before_id)
    settings = get_settings()
    return EventPage(
        items=[EventOut.model_validate(e, from_attributes=True) for e in session.exec(query)],
        total=events.count(session), oldest=events.oldest(session),
        enabled=settings.event_log_enabled, keep_days=settings.event_log_days,
        max_rows=settings.event_log_max_rows,
    )


def _export() -> Iterator[str]:
    """Every event as one JSON array, written a page at a time (it can be large)."""
    yield "[\n"
    first = True
    last_id = 0
    with Session(get_engine()) as session:
        while True:
            rows = session.exec(select(Event).where(Event.id > last_id)
                                .order_by(Event.id).limit(500)).all()
            if not rows:
                break
            for event in rows:
                item = EventOut.model_validate(event, from_attributes=True).model_dump(mode="json")
                yield ("" if first else ",\n") + json.dumps(item, ensure_ascii=False)
                first = False
            last_id = rows[-1].id
    yield "\n]\n"


@router.get("/export")
def export_events() -> StreamingResponse:
    name = f"contextos-events-{date.today().isoformat()}.json"
    return StreamingResponse(_export(), media_type="application/json",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("", status_code=204)
def delete_events(session: Session = Depends(get_session)) -> None:
    session.exec(delete(Event))
    session.commit()
