"""Logging, set up once per server: a rotating file on the laptop, plus the
terminal when there is one.

- The file is DATA_DIR/logs/contextos.log, rotated at 2 MB, five files kept.
- Every line carries the id of the request it belongs to (`req=`) and, when it
  reports an unexpected error, that error's id (`err=`), so the "error 7f3a2c"
  a student copies finds its trace.
- Started without a console (pythonw, start on login), `sys.stdout` and
  `sys.stderr` are None and anything that writes to them crashes. The CLI
  points them at the log before Uvicorn starts (`adopt_missing_streams`).

Never log file contents, chat text or API keys.
"""

from __future__ import annotations

import io
import logging
import secrets
import sys
import threading
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_NAME = "contextos.log"
MAX_BYTES = 2 * 1024 * 1024
BACKUP_COUNT = 4  # the live file and four old ones: five files of 2 MB

FILE_FORMAT = ("%(asctime)s %(levelname)-7s req=%(request_id)s err=%(error_id)s "
               "%(name)s: %(message)s")
CONSOLE_FORMAT = "%(levelname)-7s %(message)s"

# The request being served on this thread or task; "-" outside a request.
request_id: ContextVar[str] = ContextVar("contextos_request_id", default="-")

_handlers: list[logging.Handler] = []
_lock = threading.Lock()


def new_request_id() -> str:
    return secrets.token_hex(3)


class _Context(logging.Filter):
    """Adds the request id and error id that the formats name."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id.get()
        if not hasattr(record, "error_id"):
            record.error_id = "-"
        return True


class _LogStream(io.TextIOBase):
    """Stands in for a missing sys.stdout or sys.stderr: each line becomes a log record.

    Without a console, Uvicorn's formatter and stray prints would otherwise
    crash on `None.isatty()` or `None.write()`.
    """

    def __init__(self, name: str, level: int):
        self._log = logging.getLogger(name)
        self._level = level
        self._buffer = ""
        self._lock = threading.Lock()
        self._inside = threading.local()

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, text: str) -> int:
        # If writing the record fails, logging reports it on sys.stderr, which is
        # this stream: ignore that rather than loop forever.
        if getattr(self._inside, "on", False):
            return len(text)
        self._inside.on = True
        try:
            with self._lock:
                self._buffer += text
                *lines, self._buffer = self._buffer.split("\n")
            for line in lines:
                if line.strip():
                    self._log.log(self._level, line.rstrip())
        finally:
            self._inside.on = False
        return len(text)

    def flush(self) -> None:
        with self._lock:
            rest, self._buffer = self._buffer, ""
        if rest.strip():
            self.write(rest + "\n")


def adopt_missing_streams() -> bool:
    """Point a missing stdout/stderr (no console: pythonw) at the log. True if it did."""
    adopted = False
    if sys.stdout is None:
        sys.stdout = _LogStream("stdout", logging.INFO)
        adopted = True
    if sys.stderr is None:
        sys.stderr = _LogStream("stderr", logging.WARNING)
        adopted = True
    return adopted


def has_console() -> bool:
    stream = sys.stderr
    return stream is not None and not isinstance(stream, _LogStream)


def log_path(data_dir: Path) -> Path:
    return data_dir / "logs" / LOG_NAME


def setup(data_dir: Path, *, to_file: bool = True, console: bool | None = None) -> Path:
    """Send every log record to the rotating file (and the terminal, if any).

    Safe to call again: the handlers from the last call are replaced, not added to.
    """
    path = log_path(data_dir)
    with _lock:
        _remove_handlers()
        root = logging.getLogger()
        context = _Context()
        if to_file:
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
                                               encoding="utf-8", delay=True)
            file_handler.setFormatter(logging.Formatter(FILE_FORMAT))
            file_handler.addFilter(context)
            _handlers.append(file_handler)
        want_console = has_console() if console is None else console
        if want_console:
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setFormatter(logging.Formatter(CONSOLE_FORMAT))
            console_handler.addFilter(context)
            _handlers.append(console_handler)
        for handler in _handlers:
            root.addHandler(handler)
        root.setLevel(logging.INFO)
        # httpx logs every request it makes at INFO: noise, and the URLs are private.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        logging.captureWarnings(True)
    return path


def close() -> None:
    """Flush and detach the handlers (tests, and a server shutting down)."""
    with _lock:
        _remove_handlers()


def _remove_handlers() -> None:
    root = logging.getLogger()
    for handler in _handlers:
        root.removeHandler(handler)
        try:
            handler.close()
        except Exception:  # pragma: no cover - closing a broken stream
            pass
    _handlers.clear()
