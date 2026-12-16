"""Housekeeping, at start and then every hour (on a background.Every thread):

- today's database backup, skipped while the database fails its check so a
  damaged copy never pushes the good ones out;
- the event log trimmed to EVENT_LOG_DAYS and EVENT_LOG_MAX_ROWS;
- AI cache entries older than CACHE_DAYS removed, once per start;
- SQLite's own `PRAGMA optimize`, which refreshes the statistics its query
  planner uses as the library grows.
"""

from __future__ import annotations

import logging

from sqlmodel import Session

from contextos import backup, events
from contextos.config import Settings
from contextos.db import database_path, get_engine
from contextos.llm.cache import LLMCache

log = logging.getLogger(__name__)

CACHE_DAYS = 90
EVERY_SECONDS = 3600


class Maintenance:
    def __init__(self, settings: Settings, *, db_ok: bool):
        self.settings = settings
        self.db_ok = db_ok
        self._cache_trimmed = False

    def run(self) -> None:
        for step in (self.backup, self.trim_events, self.trim_cache, self.optimize):
            try:
                step()
            except Exception:
                log.exception("housekeeping step %s failed", step.__name__)

    def backup(self) -> None:
        path = database_path(get_engine())
        if self.db_ok and path is not None:
            backup.daily_backup(path, self.settings.backup_dir, self.settings.backup_keep)

    def trim_events(self) -> None:
        with Session(get_engine()) as session:
            removed = events.prune(session, days=self.settings.event_log_days,
                                   max_rows=self.settings.event_log_max_rows)
        if removed:
            log.info("trimmed %d old events from the event log", removed)

    def optimize(self) -> None:
        with get_engine().connect() as conn:
            conn.exec_driver_sql("PRAGMA optimize")

    def trim_cache(self) -> None:
        if self._cache_trimmed:
            return
        self._cache_trimmed = True
        removed = LLMCache(self.settings.llm_cache_dir).trim(CACHE_DAYS)
        if removed:
            log.info("removed %d AI cache entries older than %d days", removed, CACHE_DAYS)
