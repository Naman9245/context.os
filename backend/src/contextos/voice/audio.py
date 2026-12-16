"""Audio as Kubo passes it around: 16-bit mono PCM bytes, and WAV for clips.

The ears take 16 kHz (what Whisper and Silero VAD expect); the voice service
streams 24 kHz to the app. numpy is imported inside the functions that need
it, so the app starts without the `voice` extra.
"""

from __future__ import annotations

import io
import wave
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

EARS_RATE = 16_000
OUT_RATE = 24_000


class AudioError(ValueError):
    """The audio is not something Kubo can read: said to the student as it is."""


def wav_bytes(pcm: bytes, rate: int) -> bytes:
    """16-bit mono PCM as a WAV file."""
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


def read_wav(data: bytes) -> tuple[bytes, int]:
    """A WAV file as 16-bit mono PCM and its sample rate. Stereo is mixed down."""
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as e:
        raise AudioError("That isn't a WAV recording Kubo can read.") from e
    if width != 2:
        raise AudioError("Kubo reads 16-bit WAV recordings only.")
    if channels == 1:
        return frames, rate
    import numpy as np

    samples = np.frombuffer(frames, dtype="<i2").reshape(-1, channels).mean(axis=1)
    return samples.astype("<i2").tobytes(), rate


def to_float(pcm: bytes) -> np.ndarray:
    """PCM bytes as float32 samples between -1 and 1."""
    import numpy as np

    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def from_float(samples) -> bytes:
    """float samples (-1..1) as 16-bit PCM bytes, clipped."""
    import numpy as np

    clipped = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


def resample(pcm: bytes, src: int, dst: int) -> bytes:
    """Change the sample rate by linear interpolation: plenty for speech."""
    if src == dst or not pcm:
        return pcm
    import numpy as np

    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    n = int(round(len(x) * dst / src))
    if n <= 0:
        return b""
    positions = np.linspace(0, len(x) - 1, n)
    return np.interp(positions, np.arange(len(x)), x).astype("<i2").tobytes()


def duration_ms(pcm: bytes, rate: int) -> float:
    return len(pcm) / 2 / rate * 1000
