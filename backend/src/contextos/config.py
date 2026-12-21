"""Settings, read from the environment and a `.env` file.

Everything has a working default so `contextos serve` runs on a fresh
machine with no configuration. API keys are only ever read from the
environment - they are never written to the database.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# The AIs Kubo can use, and the setting that holds each one's key.
LLM_KEYS = {"gemini": "gemini_api_key", "groq": "groq_api_key"}

# backend/, found from this file, so `contextos serve` reads backend/.env from
# any folder. A .env in the folder it starts from is read after it, and wins.
BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILES = (BACKEND_DIR / ".env", Path(".env"))
# The only port the Chrome extension knows (browser-extension/background.js).
EXTENSION_PORT = 8000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Where ContextOS keeps its own state (database, LLM cache).
    data_dir: Path = Path.home() / ".contextos"
    # Where organised files end up: LIBRARY_ROOT/<Semester>/<Subject>/<Type>/.
    library_root: Path = Path.home() / "ContextOS"
    # Folders scanned for new files. Comma-separated in the environment.
    watch_dirs: Annotated[list[Path], NoDecode] = Field(
        default_factory=lambda: [Path.home() / "Downloads"]
    )

    # Watch WATCH_DIRS and scan automatically when a new file lands.
    watch_enabled: bool = True
    # How deep to look inside each watched folder (0 = only the folder itself).
    scan_max_depth: int = 3
    # How to read ambiguous numeric dates like 04/05/2026 found in documents.
    date_order: Literal["DMY", "MDY"] = "DMY"

    # Kubo reminds you this many days before a deadline. Comma-separated.
    reminder_days: Annotated[list[int], NoDecode] = Field(default_factory=lambda: [5, 3])
    reminders_enabled: bool = True
    reminder_check_minutes: int = 15

    # "none" is the heuristics-only mode: nothing leaves the machine. An empty key or a
    # name Kubo doesn't know leaves the AI off too, and `llm_problem` says why.
    llm_provider: str = "none"
    gemini_api_key: str = ""
    # The "lite" models answer a chat message in 1 to 4 seconds; the bigger ones are often
    # overloaded on the free tier (22 Dec 2026: 503s, and no answer in 40 seconds).
    gemini_model: str = "gemini-3.5-flash-lite"
    # Tried in order when the main model is busy or out of quota (comma-separated).
    # Free-tier quotas are per model, so each one adds a day's worth of requests. The
    # last is a name Google keeps pointing at a current model, for when the others retire.
    gemini_fallback_model: str = "gemini-3.1-flash-lite,gemini-3.5-flash,gemini-flash-lite-latest"
    # How hard Gemini thinks before answering: minimal | low | medium | high, or empty for
    # the model's default. Sorting files needs little, and "minimal" is about twice as fast.
    gemini_thinking_level: str = "minimal"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fallback_model: str = "llama-3.1-8b-instant"
    # Characters of a document's text sent to the LLM, never the whole file.
    llm_snippet_chars: int = 1500
    # Free tiers allow roughly 10-30 requests a minute; stay under it.
    llm_requests_per_minute: int = 10
    # Retries per model on "busy" errors before moving to the fallback model.
    llm_max_retries: int = 2
    llm_timeout_seconds: float = 60.0
    # A chat turn asks the AI for no longer than this many seconds in all (the app also
    # has a Stop button). LLM_TIMEOUT_SECONDS is for sorting files, when nobody waits.
    chat_turn_seconds: float = 45.0

    # The event log: what was asked and how it went, kept on this laptop only.
    event_log_enabled: bool = True
    event_log_days: int = 90
    event_log_max_rows: int = 50_000
    # Daily copies of the database kept in DATA_DIR/backups.
    backup_keep: int = 7
    # tesseract.exe, when it is neither on PATH nor in Program Files.
    tesseract_cmd: str = ""

    # Kubo's voice and ears (F1). Online voices are used only once chosen in Settings.
    # Gemini's speech model (it uses GEMINI_API_KEY); Sarvam's voices and ears need
    # their own key from sarvam.ai.
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    sarvam_api_key: str = ""

    host: str = "127.0.0.1"
    port: int = EXTENSION_PORT

    @field_validator("watch_dirs", mode="before")
    @classmethod
    def _split_dirs(cls, value: object) -> object:
        if isinstance(value, str):
            return [p.strip() for p in value.split(",") if p.strip()]
        return value

    @field_validator("reminder_days", mode="before")
    @classmethod
    def _split_days(cls, value: object) -> object:
        if isinstance(value, str):
            return [int(d) for d in value.split(",") if d.strip()]
        return value

    @field_validator("reminder_days", mode="after")
    @classmethod
    def _sort_days(cls, value: list[int]) -> list[int]:
        return sorted({d for d in value if d >= 0}, reverse=True)

    @field_validator("llm_provider", mode="after")
    @classmethod
    def _tidy_provider(cls, value: str) -> str:
        return value.strip().lower() or "none"

    @field_validator("data_dir", "library_root", mode="after")
    @classmethod
    def _expand(cls, value: Path) -> Path:
        return value.expanduser()

    @field_validator("watch_dirs", mode="after")
    @classmethod
    def _expand_all(cls, value: list[Path]) -> list[Path]:
        return [p.expanduser() for p in value]

    @property
    def llm_problem(self) -> str | None:
        """Why the AI that was asked for is off, in words the student can act on. It never
        repeats what the file says: a key pasted on the wrong line must not be shown."""
        if self.llm_provider == "none":
            return None
        key = LLM_KEYS.get(self.llm_provider)
        if key is None:
            return "LLM_PROVIDER in backend/.env must be gemini, groq or none."
        if not getattr(self, key).strip():
            return (f"The {self.llm_provider.title()} key is missing: "
                    f"{key.upper()} in backend/.env is empty.")
        return None

    @property
    def llm_in_use(self) -> tuple[str, str | None]:
        """The AI Kubo really uses and its main model: ("none", None) when it is off."""
        if self.llm_provider == "none" or self.llm_problem:
            return "none", None
        return self.llm_provider, getattr(self, f"{self.llm_provider}_model")

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'contextos.db'}"

    @property
    def llm_cache_dir(self) -> Path:
        return self.data_dir / "llm_cache"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def models_dir(self) -> Path:
        """Downloaded voice and ears models (F1.10)."""
        return self.data_dir / "models"

    @property
    def voice_dir(self) -> Path:
        """The voice lab's recordings and results (F1.1): never in the repository."""
        return self.data_dir / "voice"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def set_settings(settings: Settings | None) -> None:
    """Swap the settings - used by tests so nothing touches the real home folder."""
    global _settings
    _settings = settings
