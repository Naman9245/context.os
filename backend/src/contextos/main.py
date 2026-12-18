"""FastAPI application.

In development the React app runs on Vite's dev server and proxies `/api`
here. In production `npm run build` writes `frontend/dist`, and this app
serves it, so a single `contextos serve` starts everything.

Starting up (lifespan): logs to the file, SQLite's check of the database,
the tables brought up to date (or a clear stop), then the background work:
housekeeping (backups, trimming), reminders and the folder watcher.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from contextos import __version__, frontend, logs
from contextos.api import router as api_router
from contextos.background import Every
from contextos.config import EXTENSION_PORT, Settings, get_settings
from contextos.db import MigrationError, check_integrity, database_path, get_engine, init_db
from contextos.monitor import RequestMonitor
from contextos.security import LOCAL_HOSTS, hostname

log = logging.getLogger("contextos")


def _start_reminders(settings: Settings) -> Every:
    from datetime import datetime

    from sqlmodel import Session

    from contextos.agent.notify import notify
    from contextos.tasks.reminders import run_reminders

    def check() -> None:
        with Session(get_engine()) as session:
            sent = run_reminders(session, now=datetime.now(), offsets=settings.reminder_days,
                                 send=notify)
        if sent:
            log.info("sent %d reminder(s)", len(sent))  # titles are the student's: not logged

    return Every(check, settings.reminder_check_minutes * 60, name="kubo-reminders").start()


def _check_database(settings: Settings) -> dict:
    """SQLite's check of an existing database. A damaged one still starts (the
    student can reach Diagnostics), but it is said loudly and backups pause."""
    engine = get_engine()
    path = database_path(engine)
    if path is None or not path.is_file():
        return {"ok": True, "detail": "new database"}
    ok, detail = check_integrity(engine)
    if not ok:
        log.error("the database at %s failed SQLite's check: %s. Daily backups are paused; "
                  "earlier copies are in %s", path, detail, settings.backup_dir)
    return {"ok": ok, "detail": detail}


def _warm_voice() -> None:
    """Load the laptop voice or ears the student chose, in the background, so the
    first reply after starting is not slowed by loading a model (F1.9)."""
    from sqlmodel import Session

    from contextos.voice import prefs as voice_prefs
    from contextos.voice.service import get_service

    with Session(get_engine()) as session:
        chosen = voice_prefs.load(session)
    if chosen.voice != "browser" or chosen.ears != "chrome":
        get_service().warm(chosen)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logs.setup(settings.data_dir)
    log.info("ContextOS %s starting; data in %s", __version__, settings.data_dir)
    if settings.port != EXTENSION_PORT:
        log.warning("running on port %d: the Chrome extension only connects to port %d",
                    settings.port, EXTENSION_PORT)
    app.state.started_at = datetime.now(UTC)
    app.state.db_check = _check_database(settings)
    try:
        init_db(backups=settings.backup_dir)
    except MigrationError as e:
        log.critical("%s", e)
        logs.close()
        raise

    from sqlmodel import Session

    from contextos.maintenance import EVERY_SECONDS, Maintenance
    from contextos.tasks.service import ensure_assignment_tasks

    with Session(get_engine()) as session:
        ensure_assignment_tasks(session)  # assignments scanned before tasks existed
    background = [Every(Maintenance(settings, db_ok=app.state.db_check["ok"]).run,
                        EVERY_SECONDS, name="housekeeping").start()]
    if settings.reminders_enabled:
        background.append(_start_reminders(settings))
    app.state.watcher = None
    if settings.watch_enabled:
        try:
            from contextos.ingest.jobs import scan_job
            from contextos.ingest.watcher import FolderWatcher

            watcher = FolderWatcher(settings.watch_dirs, scan_job.request,
                                    max_depth=settings.scan_max_depth,
                                    exclude=[settings.library_root])
            if watcher.start():
                app.state.watcher = watcher
        except ImportError:
            log.warning("watchdog not installed - folder watching is off "
                        '(pip install -e ".[ingest]")')
    _warm_voice()
    yield
    if app.state.watcher is not None:
        app.state.watcher.stop()
    for job in background:
        job.stop()
    from contextos.talk.turns import set_manager

    set_manager(None)  # the orb's turns belong to this event loop
    log.info("ContextOS stopped")
    logs.close()


def create_app() -> FastAPI:
    app = FastAPI(title="ContextOS", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        """This API moves files and opens apps, so only this machine's pages may call it.

        - Host check: blocks DNS-rebinding (a website resolving its name to 127.0.0.1).
        - Origin check: blocks other websites' pages from POSTing to localhost.
        """
        if hostname(request.headers.get("host", "")) not in LOCAL_HOSTS:
            return JSONResponse({"detail": "ContextOS only answers on localhost"}, 403)
        origin = request.headers.get("origin")
        if origin and hostname(origin) not in LOCAL_HOSTS:
            return JSONResponse({"detail": "cross-site request refused"}, 403)
        return await call_next(request)

    # Added last, so it is the outermost layer: it times everything and turns any
    # unexpected error into {detail, error_id}.
    app.add_middleware(RequestMonitor)

    app.include_router(api_router, prefix="/api")

    dist = frontend.FRONTEND_DIST
    if dist.is_dir():
        # Bundles have content hashes in their names, so they can be cached forever.
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            # Client-side routes (/tasks, /organize, ...) all load index.html.
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and candidate.is_relative_to(dist):
                return FileResponse(candidate)
            # index.html must never be served stale: it names the current bundles,
            # and the old ones are deleted by every rebuild.
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
