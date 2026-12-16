"""The student's own words, so Kubo's ears hear them right (F1.4).

Before listening, the recogniser is told the subjects, course codes, aliases,
app names and Kubo's command words (Whisper's and Groq's prompt, Sarvam's key
terms). Afterwards, names it got nearly right are corrected, with typo tolerance
like the chat's for service names (`intents.fuzzy_service`):

    "D B M S ke notes"   ->  "DBMS ke notes"
    "BCS 403"            ->  "BCS403"
    "open spotifi"       ->  "open Spotify"
"""

from __future__ import annotations

import difflib
import re

from contextos.agent.apps import APPS
from contextos.voice.normalise import HINDI_WORDS

# "due" is here because Whisper hears it as "do" (16 Dec 2026, Whisper base on
# this laptop) unless it is in the prompt.
COMMAND_WORDS = ("Kubo", "what's due", "due", "kholo", "chalao", "dhundo", "batao", "dikhao",
                 "ruko", "bhejo", "padho", "assignment", "notes", "deadline", "syllabus", "lab")
SERVICES = ("YouTube", "Spotify", "Google", "Wikipedia", "WhatsApp", "Chrome", "GitHub",
            "Gmail", "Classroom")


def vocabulary(session) -> list[str]:
    """Words worth hearing right: Kubo's command words (few and short), the
    student's subjects with their codes and aliases, then services and apps. No
    duplicates, in that order: the prompt is cut at its limit, and a long list of
    subjects must not push the command words out."""
    from sqlmodel import select

    from contextos.models import Subject

    words: list[str] = list(COMMAND_WORDS)
    for subject in session.exec(select(Subject)).all():
        words += [subject.name, subject.code or "", *(subject.aliases or [])]
    words += list(SERVICES) + [app.name for app in APPS]
    seen: set[str] = set()
    out = []
    for w in (w.strip() for w in words):
        if w and w.lower() not in seen:
            seen.add(w.lower())
            out.append(w)
    return out


def prompt(words: list[str], limit: int = 600) -> str:
    """The vocabulary as a short prompt for Whisper: a list it has 'just heard'."""
    out = ""
    for w in words:
        if len(out) + len(w) + 2 > limit:
            break
        out += (", " if out else "") + w
    return out + "." if out else ""


_SPELLED = re.compile(r"\b(?:[A-Za-z]\.?\s+){1,7}[A-Za-z]\b\.?")
_CODE_SPLIT = re.compile(r"\b(?P<letters>(?:[A-Za-z]\.?\s?){2,5}?)[\s.-]*(?P<digits>\d{2,4})\b")
_WORD = re.compile(r"[A-Za-z][A-Za-z'-]{3,}")


def _squash(s: str) -> str:
    return re.sub(r"[\s.\-]", "", s).lower()


def fix(text: str, words: list[str]) -> str:
    """Correct near-misses of the vocabulary in a transcript."""
    if not text or not words:
        return text
    by_squash = {_squash(w): w for w in words}

    def spelled(m: re.Match[str]) -> str:
        return by_squash.get(_squash(m[0]), m[0])

    def code(m: re.Match[str]) -> str:
        return by_squash.get(_squash(m["letters"]) + m["digits"], m[0])

    text = _SPELLED.sub(spelled, text)
    text = _CODE_SPLIT.sub(code, text)
    long_words = {w.lower(): w for w in words if len(w) >= 5 and " " not in w}

    def near(m: re.Match[str]) -> str:
        token = m[0]
        low = token.lower()
        if low in long_words:
            return long_words[low]
        if len(low) < 5 or low in HINDI_WORDS:
            return token
        close = difflib.get_close_matches(low, list(long_words), n=1, cutoff=0.84)
        return long_words[close[0]] if close else token

    return _WORD.sub(near, text)
