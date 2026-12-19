"""How the student calls Kubo from any app (F2.2), kept in the database so the
desktop shell, the orb and Settings agree. The shell gets them over its
WebSocket whenever they change.

The default is the student's choice of 17 December 2026: hold Space for two
seconds. A shorter press still types a space, when the key comes up.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

KEY = "talk"

# Keys the shell can watch. Modifiers are only watched (never swallowed), so a
# shortcut made with them still works and cancels the turn; the others are held
# back while Kubo waits to see whether the press is a hold.
MODIFIERS = ("RightCtrl", "RightAlt", "RightShift")
KEYS = ("Space", *MODIFIERS, "CapsLock", "ScrollLock", "Pause", "Insert",
        *(f"F{n}" for n in range(1, 25)))

_COMBO = re.compile(r"^(?:(?:Ctrl|Alt|Shift|Win)\+){1,3}(?:[A-Z0-9]|Space|F(?:[1-9]|1\d|2[0-4]))$")


class TalkPrefs(BaseModel):
    key: str = "Space"
    # How long to hold the key before Kubo listens. 0: at once (good for a modifier
    # or a spare key; Space needs a hold, or every space would call Kubo).
    hold_ms: int = Field(2000, ge=0, le=5000)
    # While Kubo is listening, thinking or speaking, a short hold is enough to
    # interrupt: the student is clearly talking to Kubo already.
    live_hold_ms: int = Field(300, ge=100, le=2000)
    # hold: talk while holding, let go to send (let go before saying anything and
    # Kubo waits for you, then stops at silence). tap: press once, Kubo stops at silence.
    mode: Literal["hold", "tap"] = "hold"
    # Talking while Kubo speaks stops it (needs the mic open while Kubo answers;
    # the orb shows it). Off: only the key interrupts.
    barge_in: bool = True
    # The student chose "every answer, in full" (17 Dec 2026): the reply and its
    # cards. "short": the reply's words only; the cards stay on screen.
    speak: Literal["all", "short"] = "all"
    # A soft sound when Kubo starts listening.
    chime: bool = True
    # The quick-type box (F2.10): a key combination, empty for none.
    quick_key: str = "Ctrl+Alt+K"

    @field_validator("key")
    @classmethod
    def _known_key(cls, value: str) -> str:
        if value not in KEYS:
            raise ValueError(f"Kubo can't watch the key {value!r}")
        return value

    @model_validator(mode="after")
    def _space_needs_a_hold(self) -> TalkPrefs:
        if self.key == "Space" and self.hold_ms < 500:
            raise ValueError("Space needs a hold of at least half a second, or every space "
                             "you type would call Kubo")
        return self

    @field_validator("quick_key")
    @classmethod
    def _combo(cls, value: str) -> str:
        value = value.strip()
        if value and not _COMBO.match(value):
            raise ValueError("write it like Ctrl+Alt+K: one to three of Ctrl, Alt, Shift, "
                             "Win, then a letter, a digit, Space or F1 to F24")
        return value

    @property
    def watches_modifier(self) -> bool:
        return self.key in MODIFIERS

    def for_shell(self) -> dict:
        """What the desktop shell needs to watch the key."""
        # The arming ring shows after a quarter of the hold (at most half a second),
        # and the mic opens 300 ms before the hold is reached, so it is ready on time.
        show = min(500, self.hold_ms // 4)
        prepare = max(0, self.hold_ms - 300) if self.hold_ms >= 600 else self.hold_ms
        return {"key": self.key, "hold_ms": self.hold_ms, "live_hold_ms": self.live_hold_ms,
                "show_ms": show, "prepare_ms": prepare, "mode": self.mode,
                "modifier": self.watches_modifier, "quick_key": self.quick_key}


def load(session) -> TalkPrefs:
    from contextos.models import Setting

    row = session.get(Setting, KEY)
    if row is None:
        return TalkPrefs()
    try:
        return TalkPrefs.model_validate_json(row.value)
    except ValueError:
        return TalkPrefs()


def save(session, prefs: TalkPrefs) -> TalkPrefs:
    from contextos.models import Setting

    row = session.get(Setting, KEY) or Setting(key=KEY, value="")
    row.value = prefs.model_dump_json()
    session.add(row)
    session.commit()
    return prefs
