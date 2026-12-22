"""Kubo's natural voice and ears in one step.

Settings shows what it downloads: name, size, source and licence. After one yes the
missing models download together, and when the last one arrives Kubo switches to them by
itself, even if the page was closed. Choosing another voice or other ears in the
meantime calls the switch off.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from contextos.voice.downloads import Downloads

# The student's choice by ear, 17 Dec 2026 (docs/prd/F1-voice.md): Piper Alba starts at
# once and sounds best in English, Kokoro's Alpha says Hinglish well. Whisper base is
# what holding Space needs to hear with.
MODELS = ("piper-en_GB-alba-medium", "kokoro-full", "whisper-base")
CHOICE = {"voice": "piper:en_GB-alba-medium", "hindi_voice": "kokoro:hf_alpha",
          "ears": "whisper:base"}


class VoiceSetup:
    def __init__(self, downloads: Downloads):
        self.downloads = downloads
        self._use: Callable[[dict], None] | None = None  # waiting to switch, with this
        self._lock = threading.Lock()
        downloads.on_ready = self._arrived

    @property
    def waiting(self) -> bool:
        """Kubo switches when the last model arrives."""
        return self._use is not None

    def start(self, use: Callable[[dict], None]) -> None:
        """Download what is missing (the student agreed to it), then `use` the choice."""
        with self._lock:
            self._use = use
        for model in MODELS:
            self.downloads.start(model)
        self._arrived()  # nothing was missing

    def pause(self) -> None:
        self.call_off()
        for model in MODELS:
            self.downloads.cancel(model)

    def call_off(self) -> None:
        with self._lock:
            self._use = None

    def _arrived(self, _model: str | None = None) -> None:
        with self._lock:
            use = self._use
            if use is None or not all(self.downloads.ready(m) for m in MODELS):
                return
            self._use = None
        use(CHOICE)

    def status(self) -> dict:
        return {"models": list(MODELS), "choice": CHOICE, "waiting": self.waiting}
