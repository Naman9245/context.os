import platform

from fastapi import APIRouter, Request

from contextos import __version__, frontend
from contextos.agent.notify import notifications_available
from contextos.browser import bridge
from contextos.config import EXTENSION_PORT, get_settings
from contextos.ingest.ocr import install_hint, ocr_available

router = APIRouter(tags=["health"])

SYSTEMS = {"Windows": "windows", "Darwin": "mac", "Linux": "linux"}
# Asked once at start: the first call can take a quarter of a second on Windows.
SYSTEM = platform.system()


@router.get("/health")
def health(request: Request) -> dict:
    settings = get_settings()
    model = {"gemini": settings.gemini_model, "groq": settings.groq_model}.get(
        settings.llm_provider)
    watcher = getattr(request.app.state, "watcher", None)
    db_check = getattr(request.app.state, "db_check", None) or {"ok": True}
    system = SYSTEM
    return {
        "status": "ok",
        "version": __version__,
        "build": frontend.build_id(),
        "system": SYSTEMS.get(system, system.lower()),
        "llm_provider": settings.llm_provider,
        "llm_model": model,
        "ocr_available": ocr_available(),
        "ocr_install": install_hint(system),
        "watching": bool(watcher and watcher.running),
        "notifications_available": notifications_available(),
        "browser_extension": bridge.connected,
        "extension_folder": str(frontend.FRONTEND_DIST.parents[1] / "browser-extension"),
        "port": settings.port,
        "extension_port": EXTENSION_PORT,
        "db_ok": bool(db_check.get("ok", True)),
        "reminder_days": settings.reminder_days,
        "library_root": str(settings.library_root),
        "watch_dirs": [str(p) for p in settings.watch_dirs],
    }
