"""Talking to Kubo."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, delete, select

from contextos import errors, events
from contextos.agent import trace
from contextos.agent.chat import respond
from contextos.api.schemas import DocumentOut, documents_out
from contextos.api.tasks import TaskOut, tasks_out
from contextos.config import get_settings
from contextos.db import get_session
from contextos.llm import get_llm
from contextos.models import ChatMessage, Document, Event, Task

router = APIRouter(prefix="/chat", tags=["chat"])

MAX_LEN = 2000


class MessageIn(BaseModel):
    text: str
    # Chosen by the app, so it can stop this turn (POST /chat/stop) while it runs.
    turn_id: str | None = Field(default=None, max_length=64)
    # How it was said: typed, dictated with the mic, or (F2) to the orb.
    source: Literal["typed", "voice", "orb"] = "typed"


class StopIn(BaseModel):
    turn_id: str = Field(max_length=64)


class FeedbackIn(BaseModel):
    rating: Literal["up", "down"] | None = None  # None takes the rating back
    # "That's not what I meant": what they meant, in a line. Implies "down".
    correction: str | None = Field(default=None, max_length=500)


class MessageOut(BaseModel):
    id: int
    role: str
    text: str
    created_at: datetime
    actions: list[dict] = []
    suggestions: list[str] = []
    by: str | None = None
    feedback: Literal["up", "down"] | None = None
    correction: str | None = None
    # Shown as cards with their *current* state (a task finished since shows as done).
    tasks: list[TaskOut] = []
    files: list[DocumentOut] = []


class Exchange(BaseModel):
    user: MessageOut
    reply: MessageOut


def _outs(session: Session, messages: list[ChatMessage]) -> list[MessageOut]:
    """Messages with their task and file cards. The cards of every message are
    loaded together, not message by message: a long chat has many of them."""
    payloads = [m.payload or {} for m in messages]
    task_ids = {i for p in payloads for i in p.get("task_ids") or []}
    doc_ids = {i for p in payloads for i in p.get("doc_ids") or []}
    tasks: dict[int, TaskOut] = {}
    if task_ids:
        rows = session.exec(select(Task).where(Task.id.in_(task_ids))).all()
        tasks = {t.id: t for t in tasks_out(session, list(rows))}
    files: dict[int, DocumentOut] = {}
    if doc_ids:
        rows = session.exec(select(Document).where(Document.id.in_(doc_ids))).all()
        files = {d.id: d for d in documents_out(session, list(rows))}
    return [MessageOut(
        id=m.id, role=m.role, text=m.text, created_at=m.created_at,
        actions=p.get("actions", []), suggestions=p.get("suggestions", []), by=p.get("by"),
        feedback=p.get("feedback"), correction=p.get("correction"),
        tasks=[tasks[i] for i in p.get("task_ids") or [] if i in tasks],
        files=[files[i] for i in p.get("doc_ids") or [] if i in files],
    ) for m, p in zip(messages, payloads, strict=True)]


def _out(session: Session, m: ChatMessage) -> MessageOut:
    return _outs(session, [m])[0]


@router.get("", response_model=list[MessageOut])
def history(limit: int = Query(50, ge=1, le=500), before_id: int | None = None,
            session: Session = Depends(get_session)) -> list[MessageOut]:
    """The latest messages, oldest first. `before_id` pages further back."""
    query = select(ChatMessage).order_by(ChatMessage.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(ChatMessage.id < before_id)
    rows = session.exec(query).all()
    return _outs(session, list(reversed(rows)))


@router.post("", response_model=Exchange)
def send(body: MessageIn, session: Session = Depends(get_session)) -> Exchange:
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "say something!")
    text = text[:MAX_LEN]
    settings = get_settings()
    with trace.traced(body.turn_id, budget_seconds=settings.chat_turn_seconds) as turn:
        try:
            reply = respond(session, text, settings=settings, llm=get_llm())
            turn.check()  # Stop pressed while Kubo worked: keep nothing but the event
        except trace.TurnCancelled:
            session.rollback()
            events.record(turn, text=text, source=body.source, outcome="stopped")
            raise HTTPException(409, "Stopped.") from None
        except Exception as e:
            session.rollback()
            events.record(turn, text=text, source=body.source, outcome="error",
                          error_id=errors.error_id(e))
            raise
        # The user's message is saved after Kubo answers, so it is not in Kubo's LLM
        # history twice (it is already the prompt's last line).
        user = ChatMessage(role="user", text=text)
        session.add(user)
        session.commit()
        kubo = ChatMessage(role="kubo", text=reply.text, payload=reply.payload())
        session.add(kubo)
        session.commit()
        session.refresh(user)
        session.refresh(kubo)
        events.record(turn, text=text, source=body.source, reply=reply, reply_id=kubo.id)
    user_out, reply_out = _outs(session, [user, kubo])
    return Exchange(user=user_out, reply=reply_out)


@router.post("/stop", status_code=204)
def stop(body: StopIn) -> None:
    """The student pressed Stop: the turn ends at its next safe point and saves nothing."""
    trace.cancel(body.turn_id)


@router.post("/{message_id}/feedback", response_model=MessageOut)
def feedback(message_id: int, body: FeedbackIn,
             session: Session = Depends(get_session)) -> MessageOut:
    """Thumbs up or down on one of Kubo's replies, kept with its event for learning."""
    message = session.get(ChatMessage, message_id)
    if message is None or message.role != "kubo":
        raise HTTPException(404, "message not found")
    correction = (body.correction or "").strip() or None
    rating = "down" if correction else body.rating
    payload = dict(message.payload or {})  # a new dict, so the JSON column is saved
    payload["feedback"] = rating
    if correction:
        payload["correction"] = correction
    else:
        payload.pop("correction", None)
    message.payload = payload
    session.add(message)
    event = session.exec(select(Event).where(Event.reply_id == message_id)).first()
    if event is not None:
        event.feedback = rating
        event.correction = correction
        session.add(event)
    session.commit()
    session.refresh(message)
    return _out(session, message)


@router.delete("", status_code=204)
def clear(session: Session = Depends(get_session)) -> None:
    session.exec(delete(ChatMessage))
    session.commit()
