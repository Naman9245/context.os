"""One voice service for everything that speaks or listens (F1.9).

The web app reaches it through /api/voice; the desktop runtime (F2) will call
the same functions. It owns the engines, so models load once and stay warm, and
it does the work around them:

- Speaking: the reply is split into sentences; each is normalised (normalise.py)
  and said by the chosen voice, or by the Hindi voice when the main voice can't do
  Hindi: the whole of a Hinglish reply, so the voice doesn't change in the middle,
  or one Hinglish sentence of an English reply. Each sentence is sent as soon as it
  is made, as 24 kHz PCM, so the first plays while the rest are being made. What Kubo
  said lately is kept in memory: "Haan, bolo!" plays at once the second time.
- Listening: an utterance goes to the chosen ears with the student's vocabulary,
  and names heard nearly right are corrected afterwards (hints.py).
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Iterator
from datetime import date

from contextos.config import Settings
from contextos.voice.audio import EARS_RATE, OUT_RATE, resample
from contextos.voice.base import VoiceUnavailable
from contextos.voice.catalog import MODELS
from contextos.voice.downloads import Downloads
from contextos.voice.hints import fix, prompt
from contextos.voice.normalise import (
    is_hinglish,
    normalise,
    prepare,
    split_phrases,
    split_sentences,
)
from contextos.voice.prefs import VoicePrefs
from contextos.voice.setup import VoiceSetup
from contextos.voice.stt import (
    EARS,
    Ears,
    GroqEngine,
    SarvamEars,
    STTEngine,
    Transcript,
    WhisperEngine,
)
from contextos.voice.tts import (
    VOICES,
    GeminiEngine,
    KokoroEngine,
    PiperEngine,
    SarvamEngine,
    TTSEngine,
    Voice,
)

log = logging.getLogger("contextos.voice")

SAID_BYTES = 30 * 1024 * 1024  # about ten minutes of speech


class _Said:
    """The sentences Kubo said lately, as audio, the oldest dropped first. Only in memory:
    they can hold the student's own words (an assignment's title)."""

    def __init__(self, limit: int = SAID_BYTES):
        self.limit, self.size = limit, 0
        self._audio: OrderedDict[tuple, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple) -> bytes | None:
        with self._lock:
            if key in self._audio:
                self._audio.move_to_end(key)
            return self._audio.get(key)

    def put(self, key: tuple, pcm: bytes) -> None:
        with self._lock:
            self.size += len(pcm) - len(self._audio.pop(key, b""))
            self._audio[key] = pcm
            while self.size > self.limit and self._audio:
                self.size -= len(self._audio.popitem(last=False)[1])

    def clear(self) -> None:
        with self._lock:
            self._audio.clear()
            self.size = 0


class VoiceService:
    def __init__(self, settings: Settings, *, downloads: Downloads | None = None,
                 tts: dict[str, TTSEngine] | None = None, stt: dict[str, STTEngine] | None = None,
                 voices: tuple[Voice, ...] = VOICES, ears: tuple[Ears, ...] = EARS):
        self.settings = settings
        self.downloads = downloads or Downloads(settings.models_dir)
        self.downloads.on_removed = self._forget
        self.setup = VoiceSetup(self.downloads)
        self.said = _Said()
        self.voices = {v.id: v for v in voices}
        self.ears = {e.id: e for e in ears}
        self.tts = tts if tts is not None else {
            "piper": PiperEngine(self.downloads),
            "kokoro": KokoroEngine(self.downloads),
            "gemini": GeminiEngine(settings.gemini_api_key, settings.gemini_tts_model),
            "sarvam": SarvamEngine(settings.sarvam_api_key),
        }
        self.stt = stt if stt is not None else {
            "whisper": WhisperEngine(self.downloads),
            "groq": GroqEngine(settings.groq_api_key),
            "sarvam": SarvamEars(settings.sarvam_api_key),
        }

    def _forget(self, model_id: str) -> None:
        self.said.clear()
        for engine in [*self.tts.values(), *self.stt.values()]:
            engine.unload(model_id)

    # -- what there is ---------------------------------------------------------------

    def voice(self, voice_id: str) -> Voice:
        try:
            return self.voices[voice_id]
        except KeyError:
            raise VoiceUnavailable(f"Kubo has no voice called {voice_id!r}.") from None

    def ear(self, ears_id: str) -> Ears:
        try:
            return self.ears[ears_id]
        except KeyError:
            raise VoiceUnavailable(f"Kubo has no ears called {ears_id!r}.") from None

    def voice_problem(self, voice: Voice) -> str | None:
        if voice.engine == "browser":
            return None
        engine = self.tts.get(voice.engine)
        return "This engine isn't available here." if engine is None else engine.problem(voice)

    def ears_problem(self, ears: Ears) -> str | None:
        if ears.engine == "chrome":
            return None
        engine = self.stt.get(ears.engine)
        return "This engine isn't available here." if engine is None else engine.problem(ears)

    def catalogue(self) -> dict:
        """Every voice, ears and model, with whether each can be used now."""
        return {
            "voices": [voice_out(v, self.voice_problem(v)) for v in self.voices.values()],
            "ears": [ears_out(e, self.ears_problem(e)) for e in self.ears.values()],
            "models": [model_out(m.id, self.downloads) for m in MODELS.values()
                       if m.id in self.downloads.catalog],
            "setup": self.setup.status(),
        }

    # -- speaking ---------------------------------------------------------------------

    def _usable(self, voice: Voice) -> Voice:
        if voice.engine == "browser":
            raise VoiceUnavailable("The browser's own voice speaks in the browser, not here.")
        problem = self.voice_problem(voice)
        if problem:
            raise VoiceUnavailable(f"{voice.name}: {problem}")
        return voice

    def _hindi_voice(self, prefs: VoicePrefs, main: Voice) -> Voice | None:
        if not prefs.hindi_voice or main.lang == "hi" or main.hinglish:
            return None
        voice = self.voices.get(prefs.hindi_voice)
        if voice is None or self.voice_problem(voice):
            return None  # not ready: the main voice reads Hinglish as written
        return voice

    def plan(self, text: str, prefs: VoicePrefs, voice_id: str | None = None
             ) -> list[tuple[Voice, str]]:
        """Which voice says what: [(voice, normalised sentence), ...]."""
        main = self._usable(self.voice(voice_id or prefs.voice))
        hindi = self._hindi_voice(prefs, main)
        today = date.today()
        sentences = split_sentences(prepare(text, prefs.pronunciations))
        whole = _is_hinglish_reply(sentences)
        out = []
        for sentence in sentences:
            hinglish = is_hinglish(sentence)
            voice = hindi if hindi is not None and (whole or hinglish) else main
            spoken = normalise(sentence, today=today, date_order=self.settings.date_order,
                               hindi=hinglish and voice.devanagari)
            pieces = split_phrases(spoken) if self.tts[voice.engine].slow else [spoken]
            out += [(voice, piece) for piece in pieces if piece.strip(" .,!?")]
        return out

    def say(self, plan: list[tuple[Voice, str]], speed: float, *, remember: bool = True
            ) -> Iterator[bytes]:
        """A plan as 24 kHz PCM, sentence by sentence. Stopping the iteration (the
        app pressed stop) stops after the sentence being made. `remember=False` makes
        every sentence anew (the voice lab times it)."""
        for voice, sentence in plan:
            key = (voice.id, sentence, speed)
            before = self.said.get(key) if remember else None
            if before is not None:
                yield before
                continue
            made = []
            for pcm, rate in self.tts[voice.engine].synthesize(sentence, voice, speed):
                if pcm:
                    made.append(resample(pcm, rate, OUT_RATE))
                    yield made[-1]
            if remember and made:
                self.said.put(key, b"".join(made))

    def speak(self, text: str, prefs: VoicePrefs, voice_id: str | None = None, *,
              remember: bool = True) -> Iterator[bytes]:
        return self.say(self.plan(text, prefs, voice_id), prefs.speed, remember=remember)

    # -- listening ------------------------------------------------------------------------

    def transcribe(self, pcm: bytes, rate: int, prefs: VoicePrefs, *,
                   ears_id: str | None = None, vocabulary: list[str] | None = None,
                   lang: str | None = None) -> Transcript:
        ears = self.ear(ears_id or prefs.ears)
        if ears.engine == "chrome":
            raise VoiceUnavailable("Chrome's recogniser listens in the browser, not here.")
        problem = self.ears_problem(ears)
        if problem:
            raise VoiceUnavailable(f"{ears.name}: {problem}")
        if rate != EARS_RATE:
            pcm = resample(pcm, rate, EARS_RATE)
        words = vocabulary or []
        if lang is None and prefs.ears_lang != "auto":
            lang = prefs.ears_lang
        result = self.stt[ears.engine].transcribe(pcm, ears, lang=lang, hints=prompt(words),
                                                  keyterms=words[:50])
        result.extra["heard"] = result.text
        result.text = fix(result.text, words)
        return result

    # -- keeping models warm ----------------------------------------------------------------

    def warm(self, prefs: VoicePrefs) -> threading.Thread:
        """Load the chosen laptop voices (the main one and the one for Hinglish) and
        ears in the background, so the first reply after starting is not slowed by
        loading a model."""
        def run() -> None:
            try:
                main = self.voices.get(prefs.voice)
                hindi = self._hindi_voice(prefs, main) if main else None
                for voice in (main, hindi):
                    if voice and voice.where == "laptop" and not self.voice_problem(voice):
                        load = getattr(self.tts[voice.engine], "loaded", None)
                        if load:
                            load(voice)
                ears = self.ears.get(prefs.ears)
                if ears and ears.where == "laptop" and not self.ears_problem(ears):
                    load = getattr(self.stt[ears.engine], "_model", None)
                    if load:
                        load(ears)
            except Exception as e:  # noqa: BLE001 - warming is a nicety, never a failure
                log.warning("couldn't load the voice models ahead of time: %r", e)

        thread = threading.Thread(target=run, name="voice-warm", daemon=True)
        thread.start()
        return thread


def _is_hinglish_reply(sentences: list[str]) -> bool:
    """Whether one voice should say it all in Hinglish: it starts in Hinglish ("Aaj 2
    cheezein due hain: DBMS Assignment 2, ..."), or most of it is ("Hey! Kya haal hai?")."""
    if not sentences:
        return False
    first = next((s for s in sentences if len(s.split()) > 1), sentences[0])
    words = sum(len(s.split()) for s in sentences)
    hinglish = sum(len(s.split()) for s in sentences if is_hinglish(s))
    return is_hinglish(first) or hinglish * 2 > words


def voice_out(v: Voice, problem: str | None) -> dict:
    return {"id": v.id, "engine": v.engine, "name": v.name, "about": v.about, "lang": v.lang,
            "where": v.where, "models": list(v.models), "hinglish": v.hinglish,
            "ready": problem is None, "problem": problem}


def ears_out(e: Ears, problem: str | None) -> dict:
    return {"id": e.id, "engine": e.engine, "name": e.name, "about": e.about,
            "where": e.where, "models": list(e.models), "ready": problem is None,
            "problem": problem}


def model_out(model_id: str, downloads: Downloads) -> dict:
    m = downloads.info(model_id)
    from contextos.voice.base import installed

    return {"id": m.id, "title": m.title, "kind": m.kind, "engine": m.engine,
            "size": m.size, "licence": m.licence, "licence_url": m.licence_url,
            "source": m.source, "note": m.note, "package": m.package,
            "installed": installed(m.module, *(("piper",) if m.engine == "piper" else ())),
            **downloads.status(m.id)}


_service: VoiceService | None = None
_lock = threading.Lock()


def get_service() -> VoiceService:
    global _service
    from contextos.config import get_settings

    settings = get_settings()
    with _lock:
        if _service is None or _service.settings.data_dir != settings.data_dir:
            _service = VoiceService(settings)
        return _service


def set_service(service: VoiceService | None) -> None:
    """Swap the service: tests use fake engines and a temporary models folder."""
    global _service
    with _lock:
        _service = service
