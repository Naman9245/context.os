"""One exchange with Kubo: the student's words in, Kubo's reply out, both saved.

The chat page (POST /api/chat) and the orb (F2, talk/turns.py) both come through
here, so they share one conversation: the same history, and the same
`Reply.context`, so "open it" after a spoken search works in the app too.

Each exchange is traced (agent/trace.py) and saved in the event log. The orb
adds its own stages first (the key, listening, the ears), so one event shows the
whole turn from the key to the reply.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from sqlmodel import Session

from contextos import errors, events, live
from contextos.agent import trace
from contextos.agent.chat import respond
from contextos.agent.tools import Reply
from contextos.config import Settings
from contextos.llm import LLMProvider
from contextos.models import ChatMessage

MAX_LEN = 2000


@dataclass
class Exchanged:
    user: ChatMessage
    kubo: ChatMessage
    reply: Reply
    event_id: int | None


def exchange(session: Session, text: str, *, source: str, settings: Settings,
             llm: LLMProvider | None, turn_id: str | None = None,
             before: list[dict] | None = None, started: float | None = None) -> Exchanged:
    """Answer `text` and save both messages.

    `before`: stages that happened before the words were known (the orb's key,
    listening and ears), put first in the event. `started`: when the turn began
    (time.perf_counter()), if earlier than now. Raises TurnCancelled when the
    turn was stopped (nothing is kept but its event); any other failure is
    recorded with its error id and raised.
    """
    text = text.strip()[:MAX_LEN]
    with trace.traced(turn_id, budget_seconds=settings.chat_turn_seconds) as turn:
        if started is not None:
            turn.started = started
        if before:
            turn.stages.extend(before)
        try:
            reply = respond(session, text, settings=settings, llm=llm)
            turn.check()  # Stop pressed while Kubo worked: keep nothing but the event
        except trace.TurnCancelled:
            session.rollback()
            events.record(turn, text=text, source=source, outcome="stopped",
                          settings=settings)
            raise
        except Exception as e:
            session.rollback()
            events.record(turn, text=text, source=source, outcome="error",
                          error_id=errors.error_id(e), settings=settings)
            raise
        # The student's message is saved after Kubo answers, so it is not in Kubo's
        # AI history twice (it is already the prompt's last line).
        user = ChatMessage(role="user", text=text)
        session.add(user)
        session.commit()
        kubo = ChatMessage(role="kubo", text=reply.text, payload=reply.payload())
        session.add(kubo)
        session.commit()
        session.refresh(user)
        session.refresh(kubo)
        event = events.record(turn, text=text, source=source, reply=reply, reply_id=kubo.id,
                              settings=settings)
    live.publish({"type": "chat", "source": source, "id": kubo.id})
    return Exchanged(user, kubo, reply, event.id if event else None)


def now() -> float:
    """The clock `started` is measured on."""
    return time.perf_counter()
