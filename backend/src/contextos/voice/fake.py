"""Stand-in voice and ears for tests and the end-to-end server: no models, no
network, no microphone. The test voice makes a soft tone as long as the words;
the test ears hear whatever they were told to."""

from __future__ import annotations

import array
import math
import time
from collections.abc import Iterator

from contextos.config import Settings
from contextos.voice.downloads import Downloads
from contextos.voice.service import VoiceService
from contextos.voice.stt import EARS, Ears, STTEngine, Transcript
from contextos.voice.tts import VOICES, Chunk, TTSEngine, Voice


def tone(ms: float, *, rate: int = 16_000, freq: float = 220.0, amp: float = 0.3) -> bytes:
    """A sine tone as 16-bit mono PCM: loud enough to count as speech."""
    n = int(rate * ms / 1000)
    return array.array("h", (int(amp * 32767 * math.sin(2 * math.pi * freq * i / rate))
                             for i in range(n))).tobytes()


def hush(ms: float, *, rate: int = 16_000, amp: float = 0.002) -> bytes:
    """A quiet room: very soft noise-like ripple, as 16-bit mono PCM."""
    n = int(rate * ms / 1000)
    return array.array("h", (int(amp * 32767 * math.sin(i * 1.7) * math.sin(i * 0.31))
                             for i in range(n))).tobytes()


class FakeTTS(TTSEngine):
    name = "fake"

    def __init__(self, *, rate: int = 16_000, ms_per_char: float = 6.0, delay: float = 0.0):
        self.rate, self.ms_per_char, self.delay = rate, ms_per_char, delay
        self.calls: list[tuple[str, str]] = []  # (voice id, sentence)

    def problem(self, voice: Voice) -> str | None:
        return None

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterator[Chunk]:
        self.calls.append((voice.id, text))
        if self.delay:
            time.sleep(self.delay)
        yield tone(self.ms_per_char * len(text) / speed, rate=self.rate, amp=0.05), self.rate


class FakeSTT(STTEngine):
    name = "fake"

    def __init__(self, replies: list[str] | None = None, default: str = "open spotify"):
        self.replies = list(replies or [])
        self.default = default
        self.calls: list[dict] = []

    def problem(self, ears: Ears) -> str | None:
        return None

    def transcribe(self, pcm: bytes, ears: Ears, *, lang: str | None = None,
                   hints: str = "", keyterms: list[str] | None = None) -> Transcript:
        self.calls.append({"bytes": len(pcm), "lang": lang, "hints": hints,
                           "keyterms": keyterms or []})
        text = self.replies.pop(0) if self.replies else self.default
        return Transcript(text, ears.id, ms=5.0, language=lang or "en", confidence=0.9)


FAKE_VOICES = (
    Voice("fake:en", "fake", "Test voice", "A soft tone as long as the words"),
    Voice("fake:hi", "fake", "Test Hindi voice", "A soft tone, for Hindi", lang="hi",
          devanagari=True),
)
FAKE_EARS = (Ears("fake:ears", "fake", "Test ears", "Hear what the test tells them"),)


def fake_service(settings: Settings, *, downloads: Downloads | None = None,
                 replies: list[str] | None = None, real_engines: bool = False) -> VoiceService:
    """The test voice and test ears next to the real voices and ears.

    Tests leave the real engines out, so nothing loads whatever is installed
    (the real voices then say "This engine isn't available here."). The
    end-to-end server keeps them, so a model downloaded there can be tried too.
    """
    service = VoiceService(settings, downloads=downloads, voices=VOICES + FAKE_VOICES,
                           ears=EARS + FAKE_EARS)
    if not real_engines:
        service.tts, service.stt = {}, {}
    service.tts["fake"] = FakeTTS()
    service.stt["fake"] = FakeSTT(replies)
    return service
