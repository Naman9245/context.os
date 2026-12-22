"""Kubo's mouth (F1.6): text-to-speech engines behind one interface.

Every engine takes one sentence, already normalised, and yields 16-bit mono PCM
with its sample rate as soon as it has some. Laptop engines load a model once
and keep it warm; online ones make one request per sentence. The voice service
(service.py) picks the voice, splits the reply into sentences and streams.
"""

from __future__ import annotations

import base64
import re
import threading
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

from contextos.voice.audio import from_float, read_wav
from contextos.voice.base import (
    INSTALL,
    VoiceUnavailable,
    check_response,
    installed,
    transport_error,
)
from contextos.voice.downloads import Downloads

Chunk = tuple[bytes, int]  # 16-bit mono PCM, sample rate

KOKORO = ("kokoro-full", "kokoro-small")
# espeak marks where a sentence changes language: "(en)nˈəʊts(hi) kʰˈoːloː". Piper takes
# the marks out; kokoro-onnx does not, and Kokoro says them: "en notes hi kholo".
_LANGUAGE_MARK = re.compile(r"\([a-z]{2,3}(?:-[a-z0-9]+)*\)")


@dataclass(frozen=True)
class Voice:
    id: str
    engine: str  # browser | piper | kokoro | gemini | sarvam (or fake in tests)
    name: str
    about: str
    lang: str = "en"  # the language it speaks: en | hi
    where: str = "laptop"  # browser | laptop | online
    models: tuple[str, ...] = ()  # any one of these, downloaded, makes it work
    hinglish: bool = False  # speaks code-mixed Hinglish well by itself
    devanagari: bool = False  # Hindi words must reach it in Devanagari


VOICES: tuple[Voice, ...] = (
    Voice("browser", "browser", "This browser's voice",
          "Today's voice: whatever the browser has. Pick it in the list below.",
          where="browser"),
    Voice("kokoro:af_heart", "kokoro", "Kokoro Heart", "American English, female",
          models=KOKORO),
    Voice("kokoro:bf_emma", "kokoro", "Kokoro Emma", "British English, female", models=KOKORO),
    Voice("kokoro:hf_alpha", "kokoro", "Kokoro Alpha", "Hindi, female", lang="hi",
          models=KOKORO, devanagari=True),
    Voice("kokoro:hf_beta", "kokoro", "Kokoro Beta", "Hindi, female", lang="hi",
          models=KOKORO, devanagari=True),
    Voice("piper:en_GB-alba-medium", "piper", "Piper Alba", "Scottish English, female",
          models=("piper-en_GB-alba-medium",)),
    Voice("piper:en_GB-cori-medium", "piper", "Piper Cori", "British English, female",
          models=("piper-en_GB-cori-medium",)),
    Voice("piper:hi_IN-priyamvada-medium", "piper", "Piper Priyamvada", "Hindi, female",
          lang="hi", models=("piper-hi_IN-priyamvada-medium",), devanagari=True),
    Voice("piper:hi_IN-rohan-medium", "piper", "Piper Rohan", "Hindi, male", lang="hi",
          models=("piper-hi_IN-rohan-medium",), devanagari=True),
    Voice("gemini:Kore", "gemini", "Gemini Kore",
          "Firm. Online: detects Hindi and English by itself", where="online", hinglish=True),
    Voice("gemini:Sulafat", "gemini", "Gemini Sulafat", "Warm. Online", where="online",
          hinglish=True),
    Voice("gemini:Aoede", "gemini", "Gemini Aoede", "Breezy. Online", where="online",
          hinglish=True),
    Voice("sarvam:priya", "sarvam", "Sarvam Priya", "Indian English and Hindi, female. Online",
          where="online", hinglish=True, devanagari=True),
    Voice("sarvam:ritu", "sarvam", "Sarvam Ritu", "Indian English and Hindi, female. Online",
          where="online", hinglish=True, devanagari=True),
    Voice("sarvam:shubh", "sarvam", "Sarvam Shubh", "Indian English and Hindi, male. Online",
          where="online", hinglish=True, devanagari=True),
)


class TTSEngine(ABC):
    name: str
    # Makes speech about as slowly as it plays: long sentences go to it phrase by phrase.
    slow = False

    @abstractmethod
    def problem(self, voice: Voice) -> str | None:
        """Why this voice cannot speak now (None when it can)."""

    @abstractmethod
    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        """The sentence as audio, piece by piece."""

    def unload(self, model_id: str) -> None:  # noqa: B027 - most keep nothing loaded
        """A model was removed: forget anything loaded from it."""


class _LaptopEngine(TTSEngine):
    """Loads each model once and keeps it; one sentence at a time per engine."""

    modules: tuple[str, ...] = ()

    def __init__(self, downloads: Downloads):
        self.downloads = downloads
        self._loaded: dict[str, tuple[str, object]] = {}  # voice id -> (model id, engine)
        self._lock = threading.Lock()

    def model_for(self, voice: Voice) -> str | None:
        return next((m for m in voice.models if self.downloads.ready(m)), None)

    def problem(self, voice: Voice) -> str | None:
        if not installed(*self.modules):
            return INSTALL
        if self.model_for(voice) is None:
            return "Not downloaded yet."
        return None

    def loaded(self, voice: Voice):
        with self._lock:
            if voice.id not in self._loaded:
                model = self.model_for(voice)
                if model is None:
                    raise VoiceUnavailable(f"{voice.name} isn't downloaded yet.")
                self._loaded[voice.id] = (model, self._load(voice, self.downloads.folder(model)))
            return self._loaded[voice.id][1]

    @abstractmethod
    def _load(self, voice: Voice, folder): ...

    def unload(self, model_id: str) -> None:
        with self._lock:
            for key in [k for k, (m, _) in self._loaded.items() if m == model_id]:
                del self._loaded[key]


class PiperEngine(_LaptopEngine):
    """Piper (piper-tts, GPL-3.0): very fast, one voice per model file."""

    name = "piper"
    modules = ("piper_tts", "piper")

    def _load(self, voice: Voice, folder):
        try:
            from piper_tts import PiperVoice
        except ImportError:  # piper-tts before 1.9 was imported as `piper`
            from piper import PiperVoice
        return PiperVoice.load(folder / "voice.onnx", config_path=folder / "voice.onnx.json")

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        engine = self.loaded(voice)
        try:
            from piper_tts import SynthesisConfig
        except ImportError:
            from piper import SynthesisConfig
        config = SynthesisConfig(length_scale=1 / max(0.5, min(speed, 2.0)))
        with self._lock:
            chunks = [(c.audio_int16_bytes, c.sample_rate)
                      for c in engine.synthesize(text, syn_config=config)]
        yield from chunks


class KokoroEngine(_LaptopEngine):
    """Kokoro-82M (Apache-2.0) through kokoro-onnx: English and Hindi voices."""

    name = "kokoro"
    slow = True  # 0.7 s of work for a second of speech on mains power, 1.2 s on battery
    modules = ("kokoro_onnx",)
    LANGS = {"a": "en-us", "b": "en-gb", "h": "hi"}

    def __init__(self, downloads: Downloads):
        super().__init__(downloads)
        self._models: dict[str, object] = {}  # model id -> Kokoro (shared by its voices)

    def _load(self, voice: Voice, folder):
        key = str(folder)
        if key not in self._models:
            from kokoro_onnx import Kokoro

            self._models[key] = Kokoro(str(folder / "model.onnx"), str(folder / "voices.bin"))
        return self._models[key]

    def unload(self, model_id: str) -> None:
        super().unload(model_id)
        with self._lock:
            for key in [k for k in self._models if k.endswith(model_id)]:
                del self._models[key]

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        engine = self.loaded(voice)
        name = voice.id.split(":", 1)[1]
        lang = self.LANGS.get(name[0], "en-us")
        with self._lock:
            sounds = _LANGUAGE_MARK.sub("", engine.tokenizer.phonemize(text, lang))
            samples, rate = engine.create(sounds, voice=name, speed=max(0.5, min(speed, 2.0)),
                                          lang=lang, is_phonemes=True)
        yield from_float(samples), rate


class GeminiEngine(TTSEngine):
    """Gemini's speech generation (online, the Interactions API, 16 Dec 2026 docs).
    The free tier is allowed to use what it is sent to improve Google's products;
    Settings says so before it can be chosen."""

    name = "gemini"
    URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
    RATE = 24_000

    def __init__(self, api_key: str, model: str, client=None):
        self.api_key, self.model, self._client = api_key, model, client

    def problem(self, voice: Voice) -> str | None:
        return None if self.api_key else "Needs a Gemini API key (GEMINI_API_KEY in backend/.env)."

    def _http(self):
        if self._client is None:
            import httpx

            self._client = httpx.Client(timeout=30)
        return self._client

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        import httpx

        body = {
            "model": self.model,
            "input": [{"type": "user_input", "content": [{"type": "text", "text": text}]}],
            "response_format": {"type": "audio", "mime_type": "audio/l16",
                                "sample_rate": self.RATE},
            "generation_config": {"speech_config": [{"voice": voice.id.split(":", 1)[1]}]},
        }
        try:
            r = self._http().post(self.URL, headers={"x-goog-api-key": self.api_key}, json=body)
        except httpx.TransportError as e:
            raise transport_error("Gemini") from e
        check_response(r, "Gemini")
        audio = [c.get("data") for step in r.json().get("steps", [])
                 if step.get("type") == "model_output"
                 for c in step.get("content", []) if c.get("type") == "audio"]
        if not audio or not audio[-1]:
            raise VoiceUnavailable("Gemini answered without any audio.")
        data = base64.b64decode(audio[-1])
        yield read_wav(data) if data[:4] == b"RIFF" else (data, self.RATE)


class SarvamEngine(TTSEngine):
    """Sarvam's Bulbul (online, Indian voices; code-mixed text with Hindi words in
    Devanagari)."""

    name = "sarvam"
    URL = "https://api.sarvam.ai/text-to-speech"

    def __init__(self, api_key: str, model: str = "bulbul:v3", client=None):
        self.api_key, self.model, self._client = api_key, model, client

    def problem(self, voice: Voice) -> str | None:
        return None if self.api_key else "Needs a Sarvam API key (SARVAM_API_KEY in backend/.env)."

    def _http(self):
        if self._client is None:
            import httpx

            self._client = httpx.Client(timeout=30)
        return self._client

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        import httpx

        hindi = any("ऀ" <= ch <= "ॿ" for ch in text)
        body = {"text": text[:2500], "language_code": "hi-IN" if hindi else "en-IN",
                "speaker": voice.id.split(":", 1)[1], "model": self.model,
                "pace": max(0.5, min(speed, 2.0)), "speech_sample_rate": 24000}
        try:
            r = self._http().post(self.URL, headers={"api-subscription-key": self.api_key},
                                  json=body)
        except httpx.TransportError as e:
            raise transport_error("Sarvam") from e
        check_response(r, "Sarvam")
        audios = r.json().get("audios") or []
        if not audios:
            raise VoiceUnavailable("Sarvam answered without any audio.")
        yield read_wav(base64.b64decode(audios[0]))
