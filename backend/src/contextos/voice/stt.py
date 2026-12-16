"""Kubo's ears (F1.3): speech-to-text engines behind one interface.

Every engine takes one utterance (16 kHz, 16-bit mono PCM) and returns the text
with its language, a confidence when the engine gives one, and how long it took.
`hints` carries the student's vocabulary (hints.py): subject names, course
codes, app names and Kubo's command words, so they are heard right.

Chrome's recogniser runs in the browser, not here: the voice lab records what it
heard next to each clip.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from contextos.voice.audio import EARS_RATE, to_float, wav_bytes
from contextos.voice.base import (
    INSTALL,
    VoiceUnavailable,
    check_response,
    installed,
    transport_error,
)
from contextos.voice.downloads import Downloads


@dataclass(frozen=True)
class Ears:
    id: str
    engine: str  # chrome | whisper | groq | sarvam (or fake in tests)
    name: str
    about: str
    where: str = "laptop"  # browser | laptop | online
    models: tuple[str, ...] = ()


EARS: tuple[Ears, ...] = (
    Ears("chrome", "chrome", "Chrome's recogniser",
         "Today's ears. Google Chrome only; your voice goes to Google.", where="browser"),
    Ears("whisper:tiny", "whisper", "Whisper tiny", "On this laptop. The fastest.",
         models=("whisper-tiny",)),
    Ears("whisper:base", "whisper", "Whisper base", "On this laptop. Balanced.",
         models=("whisper-base",)),
    Ears("whisper:small", "whisper", "Whisper small", "On this laptop. The most accurate.",
         models=("whisper-small",)),
    Ears("groq:whisper-large-v3-turbo", "groq", "Whisper large v3 turbo on Groq",
         "Online: your Groq key; the audio goes to Groq.", where="online"),
    Ears("sarvam:saaras:v4", "sarvam", "Sarvam Saaras v4",
         "Online, built for Indian languages and code-mixed speech. Needs a Sarvam key.",
         where="online"),
)


@dataclass
class Transcript:
    text: str
    ears: str
    ms: float  # how long it took to turn the audio into text
    language: str | None = None
    confidence: float | None = None
    extra: dict = field(default_factory=dict)


class STTEngine(ABC):
    name: str

    @abstractmethod
    def problem(self, ears: Ears) -> str | None:
        """Why these ears cannot listen now (None when they can)."""

    @abstractmethod
    def transcribe(self, pcm: bytes, ears: Ears, *, lang: str | None = None,
                   hints: str = "", keyterms: list[str] | None = None) -> Transcript:
        """`pcm` is 16 kHz mono. `lang` is "en", "hi" or None to let the engine tell."""

    def unload(self, model_id: str) -> None:  # noqa: B027 - most keep nothing loaded
        """A model was removed: forget anything loaded from it."""


class WhisperEngine(STTEngine):
    """faster-whisper on the CPU, 8-bit: tiny, base or small."""

    name = "whisper"

    def __init__(self, downloads: Downloads, threads: int | None = None):
        self.downloads = downloads
        self.threads = threads or min(4, os.cpu_count() or 4)
        self._models: dict[str, object] = {}
        self._lock = threading.Lock()

    def problem(self, ears: Ears) -> str | None:
        if not installed("faster_whisper"):
            return INSTALL
        if not any(self.downloads.ready(m) for m in ears.models):
            return "Not downloaded yet."
        return None

    def _model(self, ears: Ears):
        model_id = next((m for m in ears.models if self.downloads.ready(m)), None)
        if model_id is None:
            raise VoiceUnavailable(f"{ears.name} isn't downloaded yet.")
        if model_id not in self._models:
            from faster_whisper import WhisperModel

            # local_files_only: never let the library download anything by itself
            self._models[model_id] = WhisperModel(
                str(self.downloads.folder(model_id)), device="cpu", compute_type="int8",
                cpu_threads=self.threads, local_files_only=True)
        return self._models[model_id]

    def transcribe(self, pcm: bytes, ears: Ears, *, lang: str | None = None,
                   hints: str = "", keyterms: list[str] | None = None) -> Transcript:
        with self._lock:
            model = self._model(ears)
            started = time.perf_counter()
            segments, info = model.transcribe(
                to_float(pcm), language=lang, beam_size=1, temperature=0.0,
                vad_filter=False, condition_on_previous_text=False, without_timestamps=True,
                initial_prompt=hints or None)
            segments = list(segments)  # the work happens while reading them
            ms = (time.perf_counter() - started) * 1000
        text = " ".join(s.text.strip() for s in segments).strip()
        confidence = (sum(math.exp(s.avg_logprob) for s in segments) / len(segments)
                      if segments else None)
        return Transcript(text, ears.id, ms, language=info.language, confidence=confidence)

    def unload(self, model_id: str) -> None:
        with self._lock:
            self._models.pop(model_id, None)


class _OnlineEngine(STTEngine):
    service = ""
    key_name = ""

    def __init__(self, api_key: str, client=None):
        self.api_key, self._client = api_key, client

    def problem(self, ears: Ears) -> str | None:
        return None if self.api_key else f"Needs a {self.service} API key " \
                                         f"({self.key_name} in backend/.env)."

    def _http(self):
        if self._client is None:
            import httpx

            self._client = httpx.Client(timeout=30)
        return self._client

    def _post(self, url: str, **kw):
        import httpx

        try:
            r = self._http().post(url, **kw)
        except httpx.TransportError as e:
            raise transport_error(self.service) from e
        check_response(r, self.service)
        return r.json()


class GroqEngine(_OnlineEngine):
    """Whisper large v3 turbo on Groq (OpenAI-style API; the app already takes Groq
    keys). Groq bills at least 10 seconds of audio per request."""

    name = "groq"
    service = "Groq"
    key_name = "GROQ_API_KEY"
    URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def transcribe(self, pcm: bytes, ears: Ears, *, lang: str | None = None,
                   hints: str = "", keyterms: list[str] | None = None) -> Transcript:
        data = {"model": ears.id.split(":", 1)[1], "response_format": "verbose_json",
                "temperature": "0"}
        if lang:
            data["language"] = lang
        if hints:
            data["prompt"] = hints[:800]  # the API takes up to 224 tokens
        started = time.perf_counter()
        j = self._post(self.URL, headers={"Authorization": f"Bearer {self.api_key}"},
                       data=data, files={"file": ("command.wav", wav_bytes(pcm, EARS_RATE),
                                                  "audio/wav")})
        ms = (time.perf_counter() - started) * 1000
        segments = j.get("segments") or []
        confidence = (sum(math.exp(s.get("avg_logprob", 0.0)) for s in segments) / len(segments)
                      if segments else None)
        return Transcript((j.get("text") or "").strip(), ears.id, ms,
                          language=j.get("language"), confidence=confidence)


class SarvamEars(_OnlineEngine):
    """Sarvam's Saaras v4 in code-mixed mode: English words in English, Hindi words
    in Devanagari."""

    name = "sarvam"
    service = "Sarvam"
    key_name = "SARVAM_API_KEY"
    URL = "https://api.sarvam.ai/speech-to-text"

    def transcribe(self, pcm: bytes, ears: Ears, *, lang: str | None = None,
                   hints: str = "", keyterms: list[str] | None = None) -> Transcript:
        data = {"model": ears.id.split(":", 1)[1], "mode": "codemix",
                "language_code": {"en": "en-IN", "hi": "hi-IN"}.get(lang or "", "unknown")}
        if keyterms:
            data["keyterms"] = json.dumps(keyterms[:50])
        started = time.perf_counter()
        j = self._post(self.URL, headers={"api-subscription-key": self.api_key}, data=data,
                       files={"file": ("command.wav", wav_bytes(pcm, EARS_RATE), "audio/wav")})
        ms = (time.perf_counter() - started) * 1000
        return Transcript((j.get("transcript") or "").strip(), ears.id, ms,
                          language=j.get("language_code"),
                          confidence=j.get("language_probability"))
