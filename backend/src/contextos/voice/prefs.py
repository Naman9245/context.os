"""Which voice and ears Kubo uses, kept in the database so the app and the
desktop runtime (F2) share them. Whether replies are read aloud, and the
browser's own voice, stay per browser (frontend/src/lib/voice.ts)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

KEY = "voice"


class VoicePrefs(BaseModel):
    voice: str = "browser"  # a voice id from tts.VOICES
    # Said for Hinglish sentences when the main voice cannot do Hindi (optional).
    hindi_voice: str | None = None
    ears: str = "chrome"  # an ears id from stt.EARS
    ears_lang: Literal["auto", "en", "hi"] = "en"
    speed: float = Field(1.0, ge=0.5, le=2.0)
    # How to say words Kubo gets wrong: {"Kubo": "Koobo", "Dr. Iyer": "Doctor Eye-er"}
    pronunciations: dict[str, str] = Field(default_factory=dict)
    # When Kubo notices you stopped talking (tuned in the voice lab).
    vad_threshold: float = Field(0.5, ge=0.1, le=0.95)
    vad_silence_ms: int = Field(400, ge=150, le=1500)

    @field_validator("pronunciations")
    @classmethod
    def _tidy(cls, value: dict[str, str]) -> dict[str, str]:
        out = {k.strip()[:60]: v.strip()[:120] for k, v in value.items() if k.strip()}
        if len(out) > 200:
            raise ValueError("keep it under 200 pronunciations")
        return out


def load(session) -> VoicePrefs:
    from contextos.models import Setting

    row = session.get(Setting, KEY)
    if row is None:
        return VoicePrefs()
    try:
        return VoicePrefs.model_validate_json(row.value)
    except ValueError:
        return VoicePrefs()  # unreadable (an old version?): start from the defaults


def save(session, prefs: VoicePrefs) -> VoicePrefs:
    from contextos.models import Setting

    row = session.get(Setting, KEY) or Setting(key=KEY, value="")
    row.value = prefs.model_dump_json()
    session.add(row)
    session.commit()
    return prefs
