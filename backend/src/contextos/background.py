"""Work that repeats while the server runs (reminders, housekeeping), each on a
daemon thread of its own so a slow run never holds up a request."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)


class Every:
    """Run `job` now, then every `seconds`, until stopped. A failing run is logged
    and the next one still happens."""

    def __init__(self, job: Callable[[], object], seconds: float, name: str):
        self._job = job
        self._every = seconds
        self.name = name
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> Every:
        self._thread = threading.Thread(target=self._loop, name=self.name, daemon=True)
        self._thread.start()
        return self

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._job()
            except Exception:
                log.exception("%s failed", self.name)
            self._stop.wait(self._every)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
