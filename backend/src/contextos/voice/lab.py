"""The voice lab (F1.1, F1.2): the student's recordings, a bake-off that runs every
chosen engine on them, and the table the defaults are picked from.

Recordings are 16 kHz WAVs in DATA_DIR/voice/clips, each with a VoiceClip row.
They never leave the laptop, except to the online ears the student ticks for a
bake-off. "Delete all recordings" removes the clips and everything heard in them.

How the table is scored:

- Words right: 1 - word error rate against what the student typed they said.
  Hindi in Devanagari is written in Latin letters first, so scripts compare.
- Commands understood: the words are 80% right (against what was said, or what
  was meant, for ears that translate) and every name from the student's
  vocabulary in it was heard, and where the rules understand the command, the
  heard text means the same command.
- Last word to text: for laptop and online ears, the time to turn the utterance
  into text; for Chrome, from the last word to its final text while recording.
"""

from __future__ import annotations

import json
import logging
import os
import re
import statistics
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, col, delete, select

from contextos.agent import intents
from contextos.config import Settings
from contextos.models import VoiceClip, VoiceRating, VoiceResult
from contextos.voice.audio import EARS_RATE, duration_ms, read_wav, resample, wav_bytes
from contextos.voice.base import VoiceUnavailable
from contextos.voice.normalise import HINDI_WORDS
from contextos.voice.prefs import VoicePrefs

log = logging.getLogger("contextos.voice")

MAX_CLIP_MS = 30_000

# Suggestions to record: say each your own way, then fix the words under it.
COMMANDS: list[dict] = [
    {"said": s, "meant": m, "language": lang} for s, m, lang in [
        ("DBMS ke notes kholo", "open my DBMS notes", "hinglish"),
        ("BCS403 ka assignment kab due hai", "when is the BCS403 assignment due", "hinglish"),
        ("open Spotify", "open Spotify", "english"),
        ("YouTube pe lofi chalao", "play lofi on YouTube", "hinglish"),
        ("what's due this week", "what's due this week", "english"),
        ("kal kya due hai", "what's due tomorrow", "hinglish"),
        ("search deadlock in operating systems on Google",
         "search deadlock in operating systems on Google", "english"),
        ("Operating Systems ka syllabus dikhao", "show the Operating Systems syllabus",
         "hinglish"),
        ("remind me to submit the DAA lab record on Friday",
         "remind me to submit the DAA lab record on Friday", "english"),
        ("CN ka last year ka paper dhundo", "find last year's CN question paper", "hinglish"),
        ("mark the DBMS mini project as done", "mark the DBMS mini project as done", "english"),
        ("Downloads saaf kar do", "organise my downloads", "hinglish"),
        ("organise my files", "organise my files", "english"),
        ("Arijit Singh ke gaane chalao", "play Arijit Singh on Spotify", "hinglish"),
        ("open Chrome", "open Chrome", "english"),
        ("WhatsApp kholo", "open WhatsApp", "hinglish"),
        ("is anything overdue", "what's overdue", "english"),
        ("Module 3 ke notes padho", "read the Module 3 notes", "hinglish"),
        ("play some chill music", "play chill music", "english"),
        ("Wikipedia pe black hole search karo", "search black hole on Wikipedia", "hinglish"),
        ("open the first video", "open the first video", "english"),
        ("ruko", "stop", "hinglish"),
        ("what's the time", "what's the time", "english"),
        ("aaj ka plan batao", "what's due today", "hinglish"),
        ("find my Compiler Design notes", "find my Compiler Design notes", "english"),
        ("DAA assignment kab submit karna hai", "when is the DAA assignment due", "hinglish"),
        ("open VS Code", "open VS Code", "english"),
        ("Classroom kholo", "open Google Classroom", "hinglish"),
        ("search dynamic programming tutorial on YouTube",
         "search dynamic programming tutorial on YouTube", "english"),
        ("mera DBMS lab manual kahan hai", "find my DBMS lab manual", "hinglish"),
        ("add a task: prepare for the viva on Monday",
         "add a task: prepare for the viva on Monday", "english"),
        ("thoda neeche scroll karo", "scroll down a little", "hinglish"),
        ("open Gmail", "open Gmail", "english"),
        ("Kubo, BCS403 ka lab record ho gaya", "mark the BCS403 lab record done", "hinglish"),
        ("show my deadlines for next week", "show my deadlines for next week", "english"),
        ("Spotify pe lofi beats lagao", "play lofi beats on Spotify", "hinglish"),
        ("thank you Kubo", "thanks", "english"),
        ("exam ke liye important questions dhundo", "find important questions for the exam",
         "hinglish"),
        ("open Calculator", "open Calculator", "english"),
        ("hey Kubo, kal ka timetable dikhao", "show tomorrow's timetable", "hinglish"),
    ]
]

# What every voice says in "Compare voices".
LINES: list[dict] = [
    {"text": "Haan, ho gaya! DBMS ke notes khol diye.", "kind": "hinglish"},
    {"text": "Your DBMS assignment is due on Sat, Dec 5, 2026.", "kind": "english"},
    {"text": "Good morning! You have 3 things due this week. The first is BCS403, "
             "due in 5 days, 23:59.", "kind": "english"},
    {"text": "Arre, yeh file mujhe nahi mili. Ek baar naam phir se bolo?", "kind": "hinglish"},
    {"text": "I moved 12 files into Semester 3. Module3_final(2).pdf is now in Operating "
             "Systems, Notes.", "kind": "english"},
]


# -- clips ---------------------------------------------------------------------------

def clips_dir(settings: Settings) -> Path:
    return settings.voice_dir / "clips"


def clip_path(settings: Settings, clip_id: int) -> Path:
    return clips_dir(settings) / f"{clip_id}.wav"


def save_clip(session: Session, settings: Settings, data: bytes) -> VoiceClip:
    """Keep a recording (WAV from the app) as a 16 kHz clip, and find where its
    last word ends."""
    pcm, rate = read_wav(data)
    pcm = resample(pcm, rate, EARS_RATE)
    length = duration_ms(pcm, EARS_RATE)
    if length < 300:
        raise VoiceUnavailable("That recording is too short. Hold on a moment longer.")
    if length > MAX_CLIP_MS:
        raise VoiceUnavailable("Keep each recording under 30 seconds: one command each.")
    from contextos.voice.vad import speech_bounds

    bounds = speech_bounds(pcm)
    clip = VoiceClip(duration_ms=length, speech_end_ms=bounds[1] if bounds else None)
    session.add(clip)
    session.commit()
    session.refresh(clip)
    path = clip_path(settings, clip.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(wav_bytes(pcm, EARS_RATE))
    return clip


def load_clip(settings: Settings, clip_id: int) -> bytes:
    pcm, _ = read_wav(clip_path(settings, clip_id).read_bytes())
    return pcm


def delete_clip(session: Session, settings: Settings, clip: VoiceClip) -> None:
    clip_path(settings, clip.id).unlink(missing_ok=True)
    session.exec(delete(VoiceResult).where(col(VoiceResult.clip_id) == clip.id))
    session.delete(clip)
    session.commit()


def delete_all(session: Session, settings: Settings) -> int:
    """Every recording, and everything the engines heard in them, gone."""
    count = len(session.exec(select(VoiceClip.id)).all())
    folder = clips_dir(settings)
    if folder.is_dir():
        for f in folder.glob("*.wav"):
            f.unlink(missing_ok=True)
    session.exec(delete(VoiceResult).where(col(VoiceResult.kind) == "ears"))
    session.exec(delete(VoiceClip))
    session.commit()
    (settings.voice_dir / "vad.json").unlink(missing_ok=True)
    return count


# -- scoring --------------------------------------------------------------------------

_LATIN_OF = {}
for _latin, _dev in HINDI_WORDS.items():
    _LATIN_OF.setdefault(_dev, _latin)

_CONSONANTS = dict(zip(
    "क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह".split(),
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
    strict=True))
_VOWELS = dict(zip("अ आ इ ई उ ऊ ऋ ए ऐ ओ औ".split(),
                   "a aa i ee u oo ri e ai o au".split(), strict=True))
_SIGNS = dict(zip("ा ि ी ु ू ृ े ै ो ौ".split(), "aa i ee u oo ri e ai o au".split(),
                  strict=True))


def to_latin(text: str) -> str:
    """Devanagari written in Latin letters, well enough to compare transcripts:
    known words from the Hinglish list, the rest letter by letter."""
    def word(m: re.Match[str]) -> str:
        w = m[0]
        if w in _LATIN_OF:
            return _LATIN_OF[w]
        out = []
        for i, ch in enumerate(w):
            if ch in _CONSONANTS:
                out.append(_CONSONANTS[ch])
                nxt = w[i + 1] if i + 1 < len(w) else ""
                if nxt and nxt not in _SIGNS and nxt not in "़्" and i + 1 < len(w):
                    out.append("a")
            elif ch in _VOWELS:
                out.append(_VOWELS[ch])
            elif ch in _SIGNS:
                out.append(_SIGNS[ch])
            elif ch in "ंँ":
                out.append("n")
        return "".join(out)

    return re.sub(r"[ऀ-ॿ]+", word, text)


def words(text: str) -> list[str]:
    """Lower-case words for comparing transcripts: Devanagari in Latin letters,
    "BCS403" as "bcs 403", spelled-out letters joined ("d b m s" -> "dbms")."""
    t = to_latin(text or "").lower()
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)
    tokens = re.findall(r"[a-z0-9]+(?:'[a-z]+)?", t)
    out: list[str] = []
    run = ""
    for tok in tokens:
        if len(tok) == 1 and tok.isalpha():
            run += tok
            continue
        if run:
            out.append(run)
            run = ""
        out.append(tok)
    if run:
        out.append(run)
    return out


def word_error_rate(reference: str, heard: str) -> float:
    ref, hyp = words(reference), words(heard)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)


def _key_terms(text: str, vocabulary: list[str]) -> list[str]:
    squashed = "".join(words(text))
    return [v for v in vocabulary if len(v) >= 2 and "".join(words(v)) in squashed]


def understood(clip: VoiceClip, heard: str, vocabulary: list[str]) -> bool:
    heard_squash = "".join(words(heard))
    for reference in (clip.said, clip.meant):
        if not reference or word_error_rate(reference, heard) > 0.2:
            continue
        if any("".join(words(k)) not in heard_squash for k in _key_terms(reference, vocabulary)):
            continue
        want = intents.parse(reference)
        if want is not None:
            got = intents.parse(heard)
            if got is None or got.name != want.name:
                continue
        return True
    return False


def _median(values: list[float]) -> float | None:
    return round(statistics.median(values)) if values else None


def _p90(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))])


def _share(n: int, of: int) -> float | None:
    return round(n / of, 3) if of else None


def summary(session: Session, vocabulary: list[str], names: dict[str, str]) -> dict:
    """The results table: one row per ears and per voice."""
    clips = {c.id: c for c in session.exec(select(VoiceClip)).all()}
    by_ears: dict[str, list[tuple[VoiceClip, str, float, float | None]]] = {}
    for c in clips.values():
        if c.chrome_text is not None:
            by_ears.setdefault("chrome", []).append((c, c.chrome_text, c.chrome_ms or 0.0, None))
    errors: dict[str, int] = {}
    for r in session.exec(select(VoiceResult).where(col(VoiceResult.kind) == "ears")).all():
        if r.error:
            errors[r.engine_id] = errors.get(r.engine_id, 0) + 1
        elif r.clip_id in clips:
            by_ears.setdefault(r.engine_id, []).append((clips[r.clip_id], r.text, r.ms, r.cpu))

    ears_rows = []
    for ears_id, rows in by_ears.items():
        scored = [(c, h, ms, cpu) for c, h, ms, cpu in rows if c.said]
        ok = [understood(c, h, vocabulary) for c, h, _, _ in scored]
        by_lang = {}
        for lang in ("hinglish", "english"):
            picked = [u for (c, *_), u in zip(scored, ok, strict=True) if c.language == lang]
            by_lang[lang] = _share(sum(picked), len(picked))
        noisy = [u for (c, *_), u in zip(scored, ok, strict=True) if c.noisy]
        times = [ms for c, _, ms, _ in rows if ms and (ears_id != "chrome" or c.chrome_ms)]
        cpus = [cpu for *_, cpu in rows if cpu is not None]
        ears_rows.append({
            "id": ears_id, "name": names.get(ears_id, ears_id), "clips": len(scored),
            "words_right": round(1 - statistics.mean(word_error_rate(c.said, h)
                                                     for c, h, _, _ in scored), 3)
            if scored else None,
            "understood": _share(sum(ok), len(scored)), "understood_count": sum(ok),
            "by_language": by_lang, "noisy": _share(sum(noisy), len(noisy)),
            "ms": _median(times), "ms_p90": _p90(times),
            "cpu": round(statistics.mean(cpus), 3) if cpus else None,
            "errors": errors.get(ears_id, 0),
        })
    ears_rows.sort(key=lambda r: (-(r["understood"] or 0), r["ms"] or 1e9))

    ratings: dict[str, dict[str, list[int]]] = {}
    for rt in session.exec(select(VoiceRating)).all():
        ratings.setdefault(rt.voice_id, {}).setdefault(rt.kind, []).append(rt.rating)
    by_voice: dict[str, list[VoiceResult]] = {}
    for r in session.exec(select(VoiceResult).where(col(VoiceResult.kind) == "voice")).all():
        by_voice.setdefault(r.engine_id, []).append(r)
    voice_rows = []
    for voice_id in sorted(set(by_voice) | set(ratings)):
        results = [r for r in by_voice.get(voice_id, []) if not r.error]
        first = [r.ms for r in results]
        speed = [r.total_ms / r.audio_ms for r in results if r.total_ms and r.audio_ms]
        cpus = [r.cpu for r in results if r.cpu is not None]
        rated = ratings.get(voice_id, {})
        voice_rows.append({
            "id": voice_id, "name": names.get(voice_id, voice_id),
            "first_sound_ms": _median(first), "first_sound_p90": _p90(first),
            "real_time": round(statistics.mean(speed), 2) if speed else None,
            "cpu": round(statistics.mean(cpus), 3) if cpus else None,
            "english": round(statistics.mean(rated["english"]), 1) if rated.get("english")
            else None,
            "hinglish": round(statistics.mean(rated["hinglish"]), 1) if rated.get("hinglish")
            else None,
            "errors": sum(1 for r in by_voice.get(voice_id, []) if r.error),
        })
    voice_rows.sort(key=lambda r: -((r["english"] or 0) + (r["hinglish"] or 0)))
    return {"ears": ears_rows, "voices": voice_rows}


def suggest(table: dict, where: dict[str, str]) -> dict:
    """The defaults the table points to: the best ears that turn a command into
    text within a second, and the best-rated voice that starts within half a second.
    Each also on the laptop only, for when the student wants private and offline."""
    def best_ears(rows):
        fast = [r for r in rows if r["understood"] is not None and (r["ms"] or 0) <= 1000]
        return max(fast, key=lambda r: (r["understood"], -(r["ms"] or 0)), default=None)

    def best_voice(rows):
        quick = [r for r in rows if r["first_sound_ms"] is not None
                 and r["first_sound_ms"] <= 500 and (r["english"] or r["hinglish"])]
        return max(quick, key=lambda r: ((r["english"] or 0) + (r["hinglish"] or 0)) / 2,
                   default=None)

    laptop = [r for r in table["ears"] if where.get(r["id"]) == "laptop"]
    laptop_voices = [r for r in table["voices"] if where.get(r["id"]) == "laptop"]
    pick = {"ears": best_ears(table["ears"]), "ears_laptop": best_ears(laptop),
            "voice": best_voice(table["voices"]), "voice_laptop": best_voice(laptop_voices)}
    return {k: v["id"] if v else None for k, v in pick.items()}


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x * 100:.0f}%"


def _ms(x: float | None) -> str:
    return "-" if x is None else f"{x:.0f} ms"


def _rating(x: float | None) -> str:
    return "-" if x is None else f"{x:.1f}"


def markdown(table: dict, *, clips: int, today: str) -> str:
    """The results as Markdown, for docs/ASSISTANT.md (F1's done-when)."""
    lines = [f"Voice lab results, {today}: {clips} recorded commands on this laptop.", "",
             "| Ears | Words right | Commands understood | Hinglish | English | Noisy room "
             "| Last word to text (median, p90) | CPU |", "|---|---|---|---|---|---|---|---|"]
    for r in table["ears"]:
        lines.append(
            f"| {r['name']} | {_pct(r['words_right'])} | {_pct(r['understood'])} "
            f"({r['understood_count']} of {r['clips']}) | {_pct(r['by_language']['hinglish'])} "
            f"| {_pct(r['by_language']['english'])} | {_pct(r['noisy'])} "
            f"| {_ms(r['ms'])}, {_ms(r['ms_p90'])} | {_pct(r['cpu'])} |")
    lines += ["", "| Voice | Your rating, English | Your rating, Hinglish | First sound (median, "
              "p90) | Time to make / time to play | CPU |", "|---|---|---|---|---|---|"]
    for r in table["voices"]:
        lines.append(
            f"| {r['name']} | {_rating(r['english'])} | {_rating(r['hinglish'])} "
            f"| {_ms(r['first_sound_ms'])}, {_ms(r['first_sound_p90'])} "
            f"| {r['real_time'] or '-'} | {_pct(r['cpu'])} |")
    return "\n".join(lines) + "\n"


# -- the bake-off ------------------------------------------------------------------------

@dataclass
class _Measure:
    wall_ms: float
    cpu: float


def _measured(fn):
    w0, c0 = time.perf_counter(), time.process_time()
    result = fn()
    wall = time.perf_counter() - w0
    cpu = (time.process_time() - c0) / max(wall, 1e-6) / (os.cpu_count() or 1)
    return result, _Measure(wall * 1000, min(1.0, cpu))


class BakeOff:
    """Runs the chosen ears on every clip and the chosen voices on every line, in
    a background thread. One at a time; Stop ends it after the current item."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.status: dict = {"running": False, "done": 0, "total": 0, "step": "",
                             "error": None, "finished_at": None}

    def start(self, *, service, settings: Settings, engine, prefs: VoicePrefs,
              ears_ids: list[str], voice_ids: list[str], vocabulary: list[str]) -> dict:
        with self._lock:
            if self.status["running"]:
                return dict(self.status)
            self._stop.clear()
            self.status = {"running": True, "done": 0, "total": 0, "step": "Starting",
                           "error": None, "finished_at": None}
            self._thread = threading.Thread(
                target=self._run, name="voice-bakeoff", daemon=True,
                args=(service, settings, engine, prefs, ears_ids, voice_ids, vocabulary))
            self._thread.start()
        return dict(self.status)

    def stop(self) -> dict:
        self._stop.set()
        return dict(self.status)

    def wait(self, timeout: float = 30) -> dict:
        if self._thread is not None:
            self._thread.join(timeout)
        return dict(self.status)

    def _run(self, service, settings, engine, prefs, ears_ids, voice_ids, vocabulary) -> None:
        try:
            with Session(engine) as session:
                clips = session.exec(select(VoiceClip).order_by(col(VoiceClip.id))).all()
                self.status["total"] = len(ears_ids) * len(clips) + len(voice_ids) * len(LINES)
                for ears_id in ears_ids:
                    self._ears(session, service, settings, prefs, ears_id, clips, vocabulary)
                for voice_id in voice_ids:
                    self._voice(session, service, prefs, voice_id)
                if clips and not self._stop.is_set():
                    self.status["step"] = "Tuning when Kubo notices you stopped"
                    self._tune(settings, clips)
        except Exception as e:  # noqa: BLE001 - reported in the lab, never a dead thread
            log.warning("voice bake-off failed: %r", e)
            self.status["error"] = "The bake-off stopped on an unexpected error."
        finally:
            self.status["running"] = False
            self.status["step"] = "Stopped" if self._stop.is_set() else "Done"
            self.status["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")

    def _ears(self, session, service, settings, prefs, ears_id, clips, vocabulary) -> None:
        session.exec(delete(VoiceResult).where(col(VoiceResult.engine_id) == ears_id,
                                               col(VoiceResult.kind) == "ears"))
        session.commit()
        name = service.ear(ears_id).name
        warmed = False
        for clip in clips:
            if self._stop.is_set():
                return
            self.status["step"] = f"{name}: clip {clip.id}"
            pcm = load_clip(settings, clip.id)
            if not warmed:  # loading the model is not part of the time to text
                try:
                    service.transcribe(pcm[: EARS_RATE * 2], EARS_RATE, prefs, ears_id=ears_id,
                                       vocabulary=vocabulary)
                except VoiceUnavailable:
                    pass
                warmed = True
            try:
                heard, m = _measured(lambda p=pcm: service.transcribe(
                    p, EARS_RATE, prefs, ears_id=ears_id, vocabulary=vocabulary))
                row = VoiceResult(kind="ears", engine_id=ears_id, clip_id=clip.id,
                                  text=heard.text, ms=heard.ms, cpu=m.cpu)
            except VoiceUnavailable as e:
                row = VoiceResult(kind="ears", engine_id=ears_id, clip_id=clip.id, error=str(e))
            session.add(row)
            session.commit()
            self.status["done"] += 1

    def _voice(self, session, service, prefs, voice_id) -> None:
        session.exec(delete(VoiceResult).where(col(VoiceResult.engine_id) == voice_id,
                                               col(VoiceResult.kind) == "voice"))
        session.commit()
        voice = service.voice(voice_id)
        one = prefs.model_copy(update={"voice": voice_id, "hindi_voice": None})
        try:
            for _ in service.speak("Hello.", one, remember=False):  # load it first, untimed
                pass
        except VoiceUnavailable:
            pass
        for i, line in enumerate(LINES):
            if self._stop.is_set():
                return
            self.status["step"] = f"{voice.name}: line {i + 1}"
            started, c0 = time.perf_counter(), time.process_time()
            first = None
            audio = 0
            try:
                for pcm in service.speak(line["text"], one, remember=False):
                    if first is None:
                        first = (time.perf_counter() - started) * 1000
                    audio += len(pcm)
                total = (time.perf_counter() - started) * 1000
                cpu = (time.process_time() - c0) / max(total / 1000, 1e-6) / (os.cpu_count() or 1)
                row = VoiceResult(kind="voice", engine_id=voice_id, line=i, ms=first or total,
                                  total_ms=total, audio_ms=audio / 2 / 24_000 * 1000,
                                  cpu=min(1.0, cpu))
            except VoiceUnavailable as e:
                row = VoiceResult(kind="voice", engine_id=voice_id, line=i, error=str(e))
            session.add(row)
            session.commit()
            self.status["done"] += 1

    def _tune(self, settings: Settings, clips: list[VoiceClip]) -> None:
        from contextos.voice.vad import default_scorer, tune

        audio = [load_clip(settings, c.id) for c in clips]
        results = tune(audio, default_scorer())
        noisy = [load_clip(settings, c.id) for c in clips if c.noisy]
        best = results[0]
        out = {"scorer": default_scorer().name, "best": best.__dict__,
               "top": [r.__dict__ for r in results[:5]], "clips": len(audio),
               "noisy_clips": len(noisy)}
        settings.voice_dir.mkdir(parents=True, exist_ok=True)
        (settings.voice_dir / "vad.json").write_text(json.dumps(out))


def vad_results(settings: Settings) -> dict | None:
    path = settings.voice_dir / "vad.json"
    try:
        return json.loads(path.read_text()) if path.is_file() else None
    except ValueError:
        return None


bakeoff = BakeOff()
