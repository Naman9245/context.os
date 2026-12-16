"""Knowing when the student stopped talking (F1.5).

Silero VAD scores each 32 ms of audio for speech. The model is the one that
ships inside faster-whisper (MIT), so the ears need no extra download; without
faster-whisper, a loudness detector with a running noise floor stands in.

`Endpointer` turns a stream of audio into utterances: it notices where speech
starts and, `silence_ms` after the last speech, where it ends. 300 to 500 ms is
the target: shorter cuts the student off mid-thought, longer feels slow. The
voice lab tunes the threshold and the silence on the student's own recordings,
noisy rooms included (`tune`).
"""

from __future__ import annotations

import importlib.util
import math
import statistics
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from contextos.voice.audio import EARS_RATE, to_float

if TYPE_CHECKING:
    import numpy as np

FRAME = 512  # samples at 16 kHz: 32 ms, what Silero expects
FRAME_BYTES = FRAME * 2
FRAME_MS = FRAME / EARS_RATE * 1000


class SpeechScorer(Protocol):
    """How likely a 32 ms frame (float32, 512 samples) is speech, from 0 to 1."""

    name: str

    def __call__(self, frame: np.ndarray) -> float: ...

    def reset(self) -> None: ...


@cache
def silero_path() -> Path | None:
    """faster-whisper's copy of Silero VAD, if faster-whisper is installed."""
    spec = importlib.util.find_spec("faster_whisper")
    if spec is None or not spec.submodule_search_locations:
        return None
    path = Path(next(iter(spec.submodule_search_locations))) / "assets" / "silero_vad_v6.onnx"
    return path if path.is_file() else None


class SileroVAD:
    """Silero VAD v6 (MIT), one frame at a time, keeping its memory between frames."""

    name = "silero"
    CONTEXT = 64  # samples of the previous frame the model sees before each one

    def __init__(self, path: Path):
        import numpy as np
        import onnxruntime

        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.log_severity_level = 4
        self._np = np
        self._session = onnxruntime.InferenceSession(
            str(path), providers=["CPUExecutionProvider"], sess_options=opts)
        self.reset()

    def reset(self) -> None:
        np = self._np
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.CONTEXT, dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        np = self._np
        frame = frame.astype(np.float32)
        x = np.concatenate([self._context, frame])[None, :]
        out, self._h, self._c = self._session.run(
            None, {"input": x, "h": self._h, "c": self._c})
        self._context = frame[-self.CONTEXT:]
        return float(np.asarray(out).reshape(-1)[0])


class EnergyVAD:
    """No model: speech is sound well above the room's noise floor, which is
    tracked as a slowly rising minimum of the loudness."""

    name = "energy"

    def __init__(self, ratio: float = 3.0, floor: float = 0.003):
        self.ratio = ratio  # this many times the noise floor counts as sure speech
        self.floor = floor  # quieter than this is silence, whatever the room
        self.reset()

    def reset(self) -> None:
        self._noise: float | None = None

    def __call__(self, frame: np.ndarray) -> float:
        rms = math.sqrt(float((frame.astype("float64") ** 2).mean())) if len(frame) else 0.0
        level = max(rms, self.floor)
        self._noise = level if self._noise is None else min(level, self._noise * 1.005)
        return max(0.0, min(1.0, (level / self._noise - 1) / (self.ratio - 1)))


def default_scorer() -> SpeechScorer:
    """Silero when faster-whisper and onnxruntime are installed, else loudness."""
    path = silero_path()
    if path is not None:
        try:
            return SileroVAD(path)
        except ImportError:
            pass
    return EnergyVAD()


@dataclass
class Utterance:
    """One stretch of speech: where it starts and ends, and its audio (16 kHz PCM,
    with `pad_ms` either side so no word is clipped)."""

    start_ms: float
    end_ms: float
    audio: bytes
    noticed_ms: float = 0.0  # when the end was noticed: end_ms + about silence_ms


@dataclass
class Endpointer:
    """Feed it audio as it arrives; it says when speech starts and ends."""

    scorer: SpeechScorer
    threshold: float = 0.5
    silence_ms: float = 400
    min_speech_ms: float = 150  # shorter is a click or a cough, not a command
    pad_ms: float = 200
    max_ms: float = 30_000  # one utterance is never longer than this
    on_start: Callable[[float], None] | None = None
    _pending: bytes = field(default=b"", init=False, repr=False)
    _frame: int = field(default=0, init=False, repr=False)
    _before: deque = field(default_factory=deque, init=False, repr=False)
    _speech: list[bytes] | None = field(default=None, init=False, repr=False)
    _start: int = field(default=0, init=False, repr=False)
    _last_voice: int = field(default=0, init=False, repr=False)
    _voiced: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        self.neg_threshold = max(self.threshold - 0.15, 0.01)
        self._pad_frames = max(1, round(self.pad_ms / FRAME_MS))
        self._before = deque(maxlen=self._pad_frames)
        self.scorer.reset()

    @property
    def speaking(self) -> bool:
        return self._speech is not None

    def feed(self, pcm: bytes) -> list[Utterance]:
        """Utterances that ended inside this piece of audio (usually none or one)."""
        data = self._pending + pcm
        whole = len(data) - len(data) % FRAME_BYTES
        self._pending = data[whole:]
        done: list[Utterance] = []
        for at in range(0, whole, FRAME_BYTES):
            utterance = self._step(data[at:at + FRAME_BYTES])
            if utterance is not None:
                done.append(utterance)
        return done

    def flush(self) -> Utterance | None:
        """The audio ended (the student pressed stop): what was being said, if anything."""
        if self._speech is None:
            return None
        return self._finish(self._frame, forced=True)

    def _step(self, frame: bytes) -> Utterance | None:
        i = self._frame
        self._frame += 1
        p = self.scorer(to_float(frame))
        if self._speech is None:
            self._before.append(frame)
            if p >= self.threshold:
                self._speech = list(self._before)
                self._start = i
                self._last_voice = i
                self._voiced = 1
                if self.on_start:
                    self.on_start(i * FRAME_MS)
            return None
        self._speech.append(frame)
        if p >= self.threshold:
            self._last_voice = i
            self._voiced += 1
        too_long = (i - self._start) * FRAME_MS >= self.max_ms
        quiet_for = (i - self._last_voice) * FRAME_MS
        if too_long or (p < self.neg_threshold and quiet_for >= self.silence_ms):
            return self._finish(i)
        return None

    def _finish(self, now: int, forced: bool = False) -> Utterance | None:
        speech, self._speech = self._speech or [], None
        self._before.clear()
        if self._voiced * FRAME_MS < self.min_speech_ms:
            return None
        keep = len(speech) - (now - self._last_voice) + self._pad_frames
        start_ms = max(0.0, (self._start - self._pad_frames + 1) * FRAME_MS)
        return Utterance(start_ms=start_ms, end_ms=(self._last_voice + 1) * FRAME_MS,
                         audio=b"".join(speech[:max(1, keep)]),
                         noticed_ms=(now + (0 if forced else 1)) * FRAME_MS)


def speech_bounds(pcm: bytes, scorer: SpeechScorer | None = None,
                  threshold: float = 0.5) -> tuple[float, float] | None:
    """Where speech starts and ends in a recorded clip (16 kHz), in ms."""
    scorer = scorer or default_scorer()
    scorer.reset()
    first = last = None
    for i in range(len(pcm) // FRAME_BYTES):
        if scorer(to_float(pcm[i * FRAME_BYTES:(i + 1) * FRAME_BYTES])) >= threshold:
            first = i if first is None else first
            last = i
    if first is None or last is None:
        return None
    return first * FRAME_MS, (last + 1) * FRAME_MS


@dataclass
class TuneResult:
    threshold: float
    silence_ms: float
    cut_off: int  # clips where Kubo stopped listening in the middle of the command
    kept_listening: int  # clips where it never noticed the student had stopped
    delay_ms: float | None  # median time from the last word to noticing it


def evaluate(clips: Iterable[bytes], scorer: SpeechScorer, threshold: float,
             silence_ms: float) -> TuneResult:
    """How one setting does on recorded commands: each should be exactly one
    utterance, noticed soon after the student stopped."""
    cut_off = kept = 0
    delays: list[float] = []
    for pcm in clips:
        ep = Endpointer(scorer, threshold=threshold, silence_ms=silence_ms)
        ended = ep.feed(pcm)
        if not ended:
            kept += ep.speaking  # still "speaking" when the recording stopped
            continue
        if len(ended) > 1:
            cut_off += 1
        delays.append(ended[-1].noticed_ms - ended[-1].end_ms)
    return TuneResult(threshold, silence_ms, cut_off, kept,
                      statistics.median(delays) if delays else None)


def tune(clips: list[bytes], scorer: SpeechScorer | None = None) -> list[TuneResult]:
    """Try thresholds and silences on the student's clips; best first: fewest
    commands cut off or never ended, then the quickest to notice the end."""
    scorer = scorer or default_scorer()
    results = [evaluate(clips, scorer, t, s)
               for t in (0.3, 0.4, 0.5, 0.6, 0.7) for s in (250, 300, 350, 400, 500, 600)]
    return sorted(results, key=lambda r: (r.cut_off + r.kept_listening,
                                          abs((r.delay_ms or 10_000) - 400), r.silence_ms))
