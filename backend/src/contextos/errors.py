"""Unexpected errors: a friendly message and an id for the student, the full
trace in the log under the same id, and a short record for Diagnostics.

Expected errors (404, 409, a form that doesn't validate) are not handled here:
they keep their own messages.
"""

from __future__ import annotations

import logging
import re
import secrets
from pathlib import Path

log = logging.getLogger("contextos.errors")

KEEP = 200  # short records kept for Diagnostics; the log keeps the traces
ID_PATTERN = re.compile(r"^[0-9a-f]{6}$")

# (pattern, replacement): anything that looks like an API key or a token.
_KEYS = [
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "[key]"),  # Google
    (re.compile(r"gsk_[0-9A-Za-z]{20,}"), "[key]"),  # Groq
    (re.compile(r"sk-[0-9A-Za-z_\-]{20,}"), "[key]"),  # other providers
    (re.compile(r"(?i)\b(api[_-]?key|key|token|authorization)(\s*[=:]\s*)[^\s&,;]+"),
     r"\1\2[key]"),
]


def new_id() -> str:
    return secrets.token_hex(3)


def error_id(exc: BaseException) -> str:
    """The id this exception is known by. Made once, so every report of it agrees."""
    eid = getattr(exc, "contextos_error_id", None)
    if not isinstance(eid, str):
        eid = new_id()
        try:
            exc.contextos_error_id = eid  # type: ignore[attr-defined]
        except AttributeError:  # pragma: no cover - an exception without __dict__
            pass
    return eid


def friendly(eid: str) -> str:
    """What the student sees instead of a stack trace."""
    return f"Something went wrong (error {eid}). Kubo kept a note."


def redact(text: str, limit: int = 300) -> str:
    """Text safe to show on Diagnostics or paste into a report: no API keys, and
    the home folder (which carries the user's name) shortened to ~."""
    from contextos.config import get_settings

    settings = get_settings()
    for secret in (settings.gemini_api_key, settings.groq_api_key):
        if secret:
            text = text.replace(secret, "[key]")
    for pattern, replacement in _KEYS:
        text = pattern.sub(replacement, text)
    home = Path.home()
    for form in {str(home), home.as_posix()}:
        text = text.replace(form, "~")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def report(exc: BaseException, *, where: str) -> str:
    """Log an unexpected server error with its full trace, keep a short record, and
    return its id."""
    eid = error_id(exc)
    log.error("unexpected error on %s: %s", where, type(exc).__name__, exc_info=exc,
              extra={"error_id": eid})
    keep(eid, source="server", where=where, kind=type(exc).__name__, message=str(exc))
    return eid


def report_from_app(eid: str, *, where: str, kind: str, message: str, stack: str) -> None:
    """An error the app hit in the browser (a page that failed to draw, say)."""
    log.error("error in the app on %s: %s: %s\n%s", redact(where, 200), redact(kind, 80),
              redact(message), redact(stack, 4000), extra={"error_id": eid})
    keep(eid, source="app", where=where, kind=kind, message=message)


def keep(eid: str, *, source: str, where: str, kind: str, message: str) -> None:
    """Save the short record. Best effort: the database may be what failed."""
    try:
        from sqlalchemy import text
        from sqlmodel import Session

        from contextos.db import get_engine
        from contextos.models import ErrorRecord

        with Session(get_engine()) as session:
            row = ErrorRecord(error_id=eid, source=source, where=redact(where, 200),
                              kind=redact(kind, 80), message=redact(message))
            session.add(row)
            session.commit()
            if row.id and row.id % 50 == 0:
                session.connection().execute(text(
                    "DELETE FROM errorrecord WHERE id <= (SELECT id FROM errorrecord "
                    "ORDER BY id DESC LIMIT 1 OFFSET :keep)"), {"keep": KEEP})
                session.commit()
    except Exception as e:  # never let reporting an error raise another
        log.warning("couldn't save error %s for Diagnostics: %s", eid, type(e).__name__)
