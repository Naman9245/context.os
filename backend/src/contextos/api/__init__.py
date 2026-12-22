"""HTTP API. Each feature area adds its own router here."""

from fastapi import APIRouter

from contextos.api import (
    browser,
    chat,
    diagnostics,
    events,
    files,
    folders,
    health,
    live,
    organize,
    subjects,
    talk,
    tasks,
    voice,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(organize.router)
router.include_router(subjects.router)
router.include_router(files.router)
router.include_router(folders.router)
router.include_router(tasks.router)
router.include_router(chat.router)
router.include_router(browser.router)
router.include_router(events.router)
router.include_router(diagnostics.router)
router.include_router(voice.router)
router.include_router(talk.router)
router.include_router(live.router)
