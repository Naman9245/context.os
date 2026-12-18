"""The orb's turns: hold the key, talk, let go; Kubo hears it, does it and answers
aloud (F2.4 to F2.9).

One TurnManager per server holds the only copy of what the orb shows. It runs
on the server's event loop; the slow parts (the ears, the chat, the AI) run in
threads, so a key press or a frame of audio is never kept waiting.

    shell (desktop/)  --key: arming, prepare, start, end, cancel; esc; mic; pause-->  manager
    orb page          --16 kHz PCM, mic and voice events, shown, cancel-->            manager
    manager           --state; mic open/close; speak; stop_voice-->                   orb
    manager           --prefs; state (live, visible); open-->                         shell

A turn:
1. The shell says the key has been held for a moment ("arming": the orb shows a
   ring filling up), then that the hold is nearly reached ("prepare": the orb
   opens the mic, so it is ready in time), then that it is reached ("start":
   listening).
2. Audio from the orb goes through end-of-speech detection (voice/vad.py). A
   pause mid-hold ends a phrase, whose words are shown while the student goes on.
3. The key comes up: the last 200 ms are kept, then the words go to the ears.
   Let go before saying anything and Kubo keeps listening, and stops at silence.
4. The words go through the same exchange as the chat page (agent/exchange.py),
   so the orb and the app are one conversation.
5. The orb speaks the reply. Talking over it (heard on the mic, which the orb
   keeps open while Kubo answers, with the browser's echo cancellation) or
   holding the key again stops it, and the new turn begins.

Privacy: the mic is open only while the key is held or a turn is live, and the
orb shows it. Audio is kept in memory for the turn and dropped; the log file
never holds what was said (the event log does, on this laptop).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from contextos import errors
from contextos.agent import trace
from contextos.voice import vad
from contextos.voice.audio import EARS_RATE
from contextos.voice.base import VoiceUnavailable
from contextos.voice.vad import FRAME_BYTES, FRAME_MS, Endpointer, Utterance

log = logging.getLogger("contextos.talk")

LIVE = ("listening", "thinking", "speaking")
# The ears the orb may use in place of Chrome's recogniser, which a desktop
# window doesn't have: laptop ones only, so nothing leaves the laptop unasked.
LAPTOP_EARS = ("whisper:base", "whisper:small", "whisper:tiny")


def now_ms() -> float:
    """Wall-clock milliseconds: the shell, the orb and the server share this clock."""
    return time.time() * 1000


@dataclass
class Timings:
    """How long things wait. Tests make them short."""

    tail_ms: int = 200  # audio kept after the key comes up: the last syllable
    hands_free_wait_ms: int = 6000  # let go before talking: how long Kubo waits for words
    hold_pause_ms: int = 700  # a pause this long, mid-hold, ends a phrase (its words show)
    done_ms: int = 2500  # the tick stays this long
    cards_ms: int = 8000  # ... or this long when the reply has a card
    problem_ms: int = 7000  # "needs you" and failures stay this long
    voice_grace_ms: int = 400  # talking over Kubo counts after its first 400 ms (echo settles)
    barge_frames: int = 3  # this many 32 ms frames of sure speech stop Kubo's voice
    barge_threshold: float = 0.7
    max_listen_ms: int = 30_000
    speak_timeout_s: float = 20.0  # no word from the orb's voice: the turn ends anyway
    speak_per_char_s: float = 0.12


class Peer:
    """One connected shell or orb. What is sent goes out in order, through one
    writer, so a slow socket never holds up the manager."""

    def __init__(self, kind: str, send: Callable[[dict], Awaitable[None]], *,
                 info: dict | None = None):
        self.kind = kind
        self.info = dict(info or {})
        self._send = send
        self._queue: asyncio.Queue = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self.closed = False

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._write())

    def post(self, message: dict) -> None:
        if not self.closed:
            self._queue.put_nowait(message)

    async def _write(self) -> None:
        while True:
            message = await self._queue.get()
            try:
                await self._send(message)
            except Exception:  # noqa: BLE001 - the socket went away; the reader notices
                self.closed = True
                return

    async def drain(self) -> None:
        """Wait until everything posted so far has been sent (tests)."""
        while not self._queue.empty() and not self.closed:
            await asyncio.sleep(0)

    async def close(self) -> None:
        self.closed = True
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task


@dataclass
class Talk:
    """One turn, from the key (or an interruption) to Kubo's last word."""

    id: str
    mode: str  # hold | hands_free | typed
    started_at: float  # wall-clock ms when listening began
    perf: float  # time.perf_counter() then, for the event's total
    ears_id: str | None = None
    vocabulary: list[str] | None = None  # looked up once, by the ears' thread
    ep: Endpointer | None = None
    segments: list[asyncio.Task] = field(default_factory=list)
    heard: list[str] = field(default_factory=list)  # words of finished phrases, in order
    speech_at: float | None = None  # ms into the audio where speech began
    audio_ms: float = 0.0
    released_at: float | None = None
    listen_end_at: float | None = None
    key_at: float | None = None
    mic_ready_at: float | None = None
    shown_at: float | None = None
    stages: list[dict] = field(default_factory=list)
    reply_at: float | None = None
    voice_at: float | None = None
    event_id: int | None = None
    outcome: str = "ok"
    work: asyncio.Task | None = None
    key_stage: dict | None = None
    typed_text: str | None = None
    chat_started: bool = False  # from here on, the exchange keeps the event
    voice_by: str | None = None  # stream (the page plays it) | browser (speechSynthesis)


class BargeDetector:
    """Hears the student start talking while Kubo answers. Frames of sure speech
    in a row (with the browser's echo cancellation removing Kubo's own voice)
    count as an interruption; the last second of audio is kept, so the first
    word of what they say next is not lost."""

    def __init__(self, scorer, *, frames: int, threshold: float, keep_ms: float = 1000):
        self.scorer, self.frames, self.threshold = scorer, frames, threshold
        self._pending = b""
        self._ring: deque[bytes] = deque(maxlen=max(1, round(keep_ms / FRAME_MS)))
        self._run = 0
        self._first_at: float | None = None  # wall-clock ms the run of speech began
        self.scorer.reset()

    def reset(self) -> None:
        self._pending = b""
        self._ring.clear()
        self._run = 0
        self._first_at = None
        self.scorer.reset()

    def feed(self, pcm: bytes, *, listening: bool) -> tuple[bytes, float] | None:
        """(audio from just before the speech, when it began) once the student is
        clearly talking; None until then. `listening`: False while Kubo's voice
        is still settling, so nothing counts yet."""
        from contextos.voice.audio import to_float

        data = self._pending + pcm
        whole = len(data) - len(data) % FRAME_BYTES
        self._pending = data[whole:]
        for at in range(0, whole, FRAME_BYTES):
            frame = data[at:at + FRAME_BYTES]
            self._ring.append(frame)
            p = self.scorer(to_float(frame))
            if not listening:
                self._run = 0
                continue
            if p >= self.threshold:
                if self._run == 0:
                    self._first_at = now_ms()
                self._run += 1
                if self._run >= self.frames:
                    keep = self.frames + max(1, round(200 / FRAME_MS))  # and 200 ms before
                    audio = b"".join(list(self._ring)[-keep:])
                    began = self._first_at or now_ms()
                    self.reset()
                    return audio, began
            else:
                self._run = 0
        return None


ChatRunner = Callable[..., dict]


def chat_in_thread(text: str, *, turn_id: str, before: list[dict], started: float,
                   source: str) -> dict:
    """The default chat runner: one exchange, saved like a message sent on the chat
    page. Runs in a worker thread."""
    from sqlmodel import Session

    from contextos.agent.exchange import exchange
    from contextos.api.chat import message_out
    from contextos.config import get_settings
    from contextos.db import get_engine
    from contextos.llm import get_llm

    settings = get_settings()
    with Session(get_engine()) as session:
        done = exchange(session, text, source=source, settings=settings, llm=get_llm(),
                        turn_id=turn_id, before=before, started=started)
        message = message_out(session, done.kubo).model_dump(mode="json")
    reply = done.reply
    failed = any(not a.get("ok", True) for a in reply.actions)
    return {"message": message, "event_id": done.event_id,
            "outcome": "failed" if failed else "unclear" if reply.unresolved else "ok"}


class TurnManager:
    def __init__(self, *, service: Callable | None = None, run_chat: ChatRunner | None = None,
                 timings: Timings | None = None, load_prefs: Callable | None = None,
                 mic_access: Callable | None = None, scorer: Callable | None = None):
        """Everything is replaceable for tests: the voice service, the chat, the
        timings, the settings, the Windows mic check and the speech detector
        (`scorer` makes one; Silero when installed, else loudness)."""
        from contextos.talk import privacy

        self._service = service
        self._make_scorer = scorer
        self.run_chat = run_chat or chat_in_thread
        self.t = timings or Timings()
        self._load_prefs = load_prefs or _load_prefs
        self._mic_access = mic_access or privacy.check
        self.shells: list[Peer] = []
        self.orbs: list[Peer] = []
        self.phase = "idle"
        self.talk: Talk | None = None
        self.words = ""
        self.reply: dict | None = None
        self.problem: dict | None = None
        self.mic = "closed"  # closed | opening | open
        self.mic_enabled = True
        self.paused = False
        self.hovered = False
        self.linger_ms: int | None = None
        self.arming: dict | None = None
        self._timers: dict[str, asyncio.TimerHandle] = {}
        self._barge: BargeDetector | None = None
        self._scorer = None
        self.talk_prefs, self.voice_prefs = self._load_prefs()
        self.last: dict | None = None  # the last finished turn, for tests and Diagnostics
        self.watchers: list[Callable[[str], None]] = []  # told each new phase (the harness)
        self.turns = 0

    # -- what there is ----------------------------------------------------------------

    def service(self):
        if self._service is not None:
            return self._service()
        from contextos.voice.service import get_service

        return get_service()

    def reload_prefs(self, talk_prefs=None) -> None:
        """New talk settings: the shell watches the key they name. Call on the loop."""
        if talk_prefs is None:
            self.talk_prefs, self.voice_prefs = self._load_prefs()
        else:
            self.talk_prefs = talk_prefs
        for shell in self.shells:
            shell.post({"type": "prefs", **self.talk_prefs.for_shell()})

    @property
    def orb(self) -> Peer | None:
        """The orb that records and speaks: the newest one."""
        return self.orbs[-1] if self.orbs else None

    @property
    def live(self) -> bool:
        return self.phase in LIVE

    def snapshot(self) -> dict:
        return {"type": "state", "phase": self.phase,
                "turn": self.talk.id if self.talk else None, "words": self.words,
                "reply": self.reply, "problem": self.problem,
                "mic": "off" if not self.mic_enabled else self.mic,
                "hands_free": bool(self.talk and self.talk.mode == "hands_free"),
                "arming": self.arming, "linger_ms": self.linger_ms,
                "speak": self.talk_prefs.speak, "paused": self.paused,
                "key": self.talk_prefs.key, "hold_ms": self.talk_prefs.hold_ms,
                "shell": bool(self.shells), "at": now_ms()}

    def status(self) -> dict:
        return {"phase": self.phase, "shell": bool(self.shells), "orb": bool(self.orbs),
                "shell_info": self.shells[-1].info if self.shells else None,
                "mic_enabled": self.mic_enabled, "paused": self.paused, "turns": self.turns}

    def _broadcast(self) -> None:
        state = self.snapshot()
        for orb in self.orbs:
            orb.post(state)
        shell_state = {"type": "state", "phase": self.phase, "live": self.live,
                       "visible": self.phase != "idle", "mic": state["mic"]}
        for shell in self.shells:
            shell.post(shell_state)

    def _set(self, phase: str, **fields) -> None:
        self.phase = phase
        for name, value in fields.items():
            setattr(self, name, value)
        if phase != "arming":
            self.arming = None
        self._broadcast()
        for watcher in list(self.watchers):
            watcher(phase)

    # -- connections ------------------------------------------------------------------

    def attach(self, peer: Peer) -> None:
        if peer.kind == "shell":
            self.shells.append(peer)
            peer.post({"type": "prefs", **self.talk_prefs.for_shell()})
            if "mic" in peer.info:
                self.mic_enabled = bool(peer.info["mic"])
            if "paused" in peer.info:
                self.paused = bool(peer.info["paused"])
            self._broadcast()
        else:
            self.orbs.append(peer)
            peer.post(self.snapshot())

    def detach(self, peer: Peer) -> None:
        if peer in self.shells:
            self.shells.remove(peer)
            # A key held when the shell went away will never come up: treat it as up.
            if self.phase == "listening" and self.talk and self.talk.mode == "hold":
                self._released()
            elif self.phase == "arming":
                self._idle()
        elif peer in self.orbs:
            was_audio = peer is self.orb
            self.orbs.remove(peer)
            if was_audio:
                self.mic = "closed"
                if self.phase in ("arming", "listening"):
                    self._fail("lost", "Kubo's orb closed while listening. Try again.",
                               error=False)
                elif self.phase == "speaking":
                    self._done()

    # -- the key (from the shell) -----------------------------------------------------

    def key(self, phase: str, at: float | None = None) -> None:
        at = at or now_ms()
        if self.paused:
            return
        if phase == "arming":
            if not self.live:
                self._cancel_timer("linger")
                self._set("arming", words="", reply=None, problem=None, linger_ms=None,
                          arming={"since": at, "hold_ms": self.talk_prefs.hold_ms})
        elif phase == "prepare":
            if self._ready_to_listen() is None:
                self._open_mic()
        elif phase == "start":
            self._key_start(at)
        elif phase == "end":
            if self.phase == "listening" and self.talk and self.talk.mode == "hold":
                self._released()
        elif phase == "cancel":
            if self.phase == "arming":
                self._idle()
            elif self.phase == "listening" and self.talk and self.talk.mode == "hold" \
                    and self.talk.speech_at is None:
                # The key turned out to be part of a shortcut: nothing was said yet.
                self._idle()
            elif not self.live:
                self._close_mic()

    def esc(self) -> None:
        """Esc: stop whatever Kubo is doing."""
        self.cancel()

    def _key_start(self, at: float) -> None:
        if self.phase == "listening" and self.talk:
            if self.talk.mode == "hands_free" and self.talk_prefs.mode == "tap":
                self._released()  # tap mode: a second tap sends now
            elif self.talk.mode == "hands_free":
                self.talk.mode = "hold"  # holding the key again: it ends when you let go
                self._cancel_timer("hands_free")
            return
        barging = self.phase in ("thinking", "speaking")
        if barging:
            self._interrupt()
        problem = self._ready_to_listen()
        if problem is not None:
            self._needs_you(**problem)
            return
        mode = "hands_free" if self.talk_prefs.mode == "tap" else "hold"
        talk = self._new_talk(mode, at)
        talk.key_at = at
        if barging:
            talk.stages.append({"stage": "barge_in", "by": "key", "ms": 0.0})
        self._listen(talk)

    # -- the orb's events -------------------------------------------------------------

    def audio(self, pcm: bytes) -> None:
        talk = self.talk
        if self.phase == "listening" and talk is not None and talk.ep is not None:
            self._feed(talk, pcm)
        elif self.phase == "speaking" and self.talk_prefs.barge_in and \
                (talk is None or talk.voice_by != "browser"):
            # Only while Kubo speaks: a word added just after letting go of the key
            # must not cancel the command it belongs to.
            settled = talk is not None and talk.voice_at is not None and \
                now_ms() - talk.voice_at >= self.t.voice_grace_ms
            heard = self._detector().feed(pcm, listening=settled)
            if heard is not None:
                self._barge_by_voice(*heard)

    def mic_event(self, event: str, info: dict | None = None) -> None:
        info = info or {}
        if event == "opened":
            self.mic = "open"
            if self.talk and self.talk.mic_ready_at is None:
                self.talk.mic_ready_at = float(info.get("at") or now_ms())
                self._key_stage()
            self._broadcast()
        elif event == "closed":
            self.mic = "closed"
            self._broadcast()
        elif event in ("error", "ended"):
            self.mic = "closed"
            name = info.get("name") or ""
            if event == "ended" or name in ("NotFoundError", "OverconstrainedError"):
                kind, message = "mic_missing", "I can't find a microphone. Plug one in and " \
                                              "hold the key again."
                fix = None
            elif name in ("NotAllowedError", "SecurityError"):
                access = self._mic_access()
                kind = "mic_blocked"
                message = access.problem or "The microphone is blocked for Kubo."
                fix = {"label": "Open Windows' microphone settings", "open": access.open,
                       "text": access.fix} if access.open else None
            elif name == "NotReadableError":
                kind, message, fix = "mic_busy", "Another app is using the microphone.", None
            else:
                kind, message, fix = "mic_failed", str(info.get("message") or
                                                       "I couldn't start the microphone."), None
            if self.phase in ("arming", "listening"):
                self._cancel_work()
                self._needs_you(kind=kind, message=message, fix=fix)
            else:
                self._broadcast()

    def voice_event(self, event: str, at: float | None = None, by: str | None = None) -> None:
        """The orb's voice started, ended or failed. `by` "browser": the browser's own
        speech, which its echo cancellation can't hear, so talking over it can't be
        told from Kubo's own voice: only the key interrupts, and the mic closes."""
        talk = self.talk
        if talk is None or self.phase != "speaking":
            return
        at = at or now_ms()
        if event == "start" and talk.voice_at is None:
            talk.voice_at = at
            talk.voice_by = by
            if by == "browser":
                self._close_mic()
            self._detector().reset()
        elif event in ("end", "error"):
            self._done()

    def shown(self, phase: str, turn: str | None, at: float | None = None) -> None:
        talk = self.talk
        if phase == "listening" and talk is not None and turn == talk.id \
                and talk.shown_at is None:
            talk.shown_at = at or now_ms()
            self._key_stage()

    def hover(self, on: bool) -> None:
        self.hovered = on
        if not on and self.phase in ("done", "failed", "needs_you") and "linger" not in \
                self._timers:
            self._linger(1500)

    def cancel(self) -> None:
        """Esc, or the orb's close button: stop listening, thinking or speaking."""
        if self.phase in ("speaking",):
            self._stop_voice()
            self._done(stopped=True)
        elif self.phase in ("arming", "listening", "thinking"):
            self._cancel_work()
            self._idle()
        elif self.phase in ("done", "failed", "needs_you"):
            self._idle()

    # -- the tray -----------------------------------------------------------------------

    def set_mic(self, on: bool) -> None:
        self.mic_enabled = on
        if not on:
            if self.phase in ("arming", "listening"):
                self._cancel_work()
                self._idle()
            self._close_mic()
        self._broadcast()

    def set_paused(self, on: bool) -> None:
        self.paused = on
        if on and self.phase in ("arming", "listening"):
            self._cancel_work()
            self._idle()
        self._broadcast()

    def power(self, event: str) -> None:
        """The laptop slept and woke: no turn survives a sleep."""
        if event in ("suspend", "resume"):
            if self.phase != "idle":
                self._cancel_work()
                self._idle()
            self._close_mic()

    # -- quick type (F2.10) ---------------------------------------------------------------

    def typed(self, text: str) -> str:
        text = text.strip()
        if self.live:
            self._interrupt()
        talk = self._new_talk("typed", now_ms())
        talk.typed_text = text
        self.talk = talk
        self._set("thinking", words=text, reply=None, problem=None, linger_ms=None)
        talk.work = asyncio.get_running_loop().create_task(self._answer(talk, text))
        return talk.id

    # -- listening --------------------------------------------------------------------------

    def _ready_to_listen(self) -> dict | None:
        """What stops Kubo listening right now, as a needs-you problem; None if nothing."""
        if not self.mic_enabled:
            return {"kind": "mic_off", "message": "The mic is off. Turn it on from Kubo's "
                                                  "icon in the tray."}
        if self.orb is None:
            return {"kind": "no_orb", "message": "Kubo's orb isn't ready yet. Try again in a "
                                                 "moment."}
        access = self._mic_access()
        if access.ok is False:
            return {"kind": "mic_blocked", "message": access.problem,
                    "fix": {"label": "Open Windows' microphone settings", "open": access.open,
                            "text": access.fix}}
        ears, problem = self.ears_for_orb()
        if ears is None:
            return {"kind": "no_ears", "message": problem,
                    "fix": {"label": "Choose Kubo's ears", "path": "/settings#voice"}}
        return None

    def ears_for_orb(self):
        """The ears the orb listens with: the chosen ones when they can work here.
        Chrome's recogniser can't (a desktop window has none), so ears downloaded to
        this laptop stand in; online ears are used only when chosen."""
        service = self.service()
        chosen = service.ears.get(self.voice_prefs.ears)
        if chosen is not None and chosen.engine != "chrome" and \
                service.ears_problem(chosen) is None:
            return chosen, None
        for ears_id in LAPTOP_EARS:
            ears = service.ears.get(ears_id)
            if ears is not None and service.ears_problem(ears) is None:
                return ears, None
        if chosen is not None and chosen.engine != "chrome":
            return None, f"{chosen.name} can't listen now: {service.ears_problem(chosen)}"
        return None, ("To hear you outside Chrome, Kubo needs ears on this laptop. In "
                      "Settings, under Kubo's voice and ears, download Whisper base "
                      "(about 140 MB) and choose \"On this laptop\".")

    def _new_talk(self, mode: str, at: float) -> Talk:
        self._cancel_timer("linger")
        self.turns += 1
        return Talk(id=uuid.uuid4().hex[:12], mode=mode, started_at=at,
                    perf=time.perf_counter())

    def _listen(self, talk: Talk, seed: bytes = b"") -> None:
        ears, _ = self.ears_for_orb()
        talk.ears_id = ears.id if ears else None
        vp = self.voice_prefs
        talk.ep = Endpointer(self._scorer_for_listening(), threshold=vp.vad_threshold,
                             silence_ms=self._silence(talk), max_ms=self.t.max_listen_ms,
                             on_start=lambda ms, t=talk: self._speech_began(t, ms))
        self.talk = talk
        self._set("listening", words="", reply=None, problem=None, linger_ms=None)
        if self.mic == "open":
            talk.mic_ready_at = talk.mic_ready_at or now_ms()
        else:
            self._open_mic()
        if self.talk_prefs.chime and talk.key_at is not None and self.orb:
            self.orb.post({"type": "chime", "kind": "start"})
        if talk.mode == "hands_free":
            self._wait_for_words(talk)
        if seed:
            self._feed(talk, seed)

    def _silence(self, talk: Talk) -> float:
        # Mid-hold, a longer pause ends a phrase (so short commands aren't cut in
        # two); hands-free, the student's own end-of-speech setting ends the turn.
        return self.t.hold_pause_ms if talk.mode == "hold" else self.voice_prefs.vad_silence_ms

    def _speech_began(self, talk: Talk, ms: float) -> None:
        if talk.speech_at is None:
            talk.speech_at = ms
            self._cancel_timer("hands_free")

    def _feed(self, talk: Talk, pcm: bytes) -> None:
        assert talk.ep is not None
        talk.audio_ms += len(pcm) / 2 / EARS_RATE * 1000
        for utterance in talk.ep.feed(pcm):
            self._phrase(talk, utterance)
            if talk is not self.talk or self.phase != "listening":
                return

    def _phrase(self, talk: Talk, utterance: Utterance) -> None:
        """A stretch of speech ended (a pause, or the end of the command)."""
        task = asyncio.get_running_loop().create_task(self._hear(talk, utterance.audio))
        talk.segments.append(task)
        if talk.mode == "hands_free" or utterance.end_ms - utterance.start_ms >= \
                self.t.max_listen_ms - 1000:
            talk.listen_end_at = now_ms()
            talk.stages.append({"stage": "endpoint",
                                "ms": round(utterance.noticed_ms - utterance.end_ms, 1)})
            self._finish_listening(talk)

    async def _hear(self, talk: Talk, audio: bytes) -> str:
        if talk.ears_id is None:
            raise VoiceUnavailable("Kubo has no ears to listen with.")
        started = time.perf_counter()
        service, prefs = self.service(), self.voice_prefs

        def transcribe():
            if talk.vocabulary is None:
                talk.vocabulary = _vocabulary()
            return service.transcribe(audio, EARS_RATE, prefs, ears_id=talk.ears_id,
                                      vocabulary=talk.vocabulary)
        heard = await asyncio.to_thread(transcribe)
        talk.stages.append({"stage": "phrase", "ms": round((time.perf_counter() - started)
                                                           * 1000, 1)})
        text = heard.text.strip()
        if text and talk is self.talk and self.phase == "listening":
            talk.heard.append(text)
            self._set("listening", words=_join(talk.heard))
        elif text:
            talk.heard.append(text)
        return text

    def _wait_for_words(self, talk: Talk) -> None:
        def give_up() -> None:
            if self.talk is talk and self.phase == "listening" and talk.speech_at is None:
                self._fail("nothing_heard", "I didn't hear anything. Hold the key and talk.",
                           error=False)
        self._timer("hands_free", self.t.hands_free_wait_ms, give_up)

    def _released(self) -> None:
        talk = self.talk
        if talk is None or talk.released_at is not None:
            return
        talk.released_at = now_ms()
        if talk.speech_at is None and not talk.segments:
            # Let go before saying anything: keep listening, and stop at silence.
            talk.mode = "hands_free"
            if talk.ep is not None:
                talk.ep.silence_ms = self.voice_prefs.vad_silence_ms
            self._wait_for_words(talk)
            self._broadcast()
            return

        def after_tail() -> None:
            if self.talk is not talk or self.phase != "listening" or talk.ep is None:
                return
            last = talk.ep.flush()
            if last is not None:
                talk.segments.append(asyncio.get_running_loop().create_task(
                    self._hear(talk, last.audio)))
            talk.listen_end_at = now_ms()
            talk.stages.append({"stage": "release", "ms": float(self.t.tail_ms)})
            self._finish_listening(talk)
        self._timer("tail", self.t.tail_ms, after_tail)

    def _finish_listening(self, talk: Talk) -> None:
        self._cancel_timer("hands_free")
        self._cancel_timer("tail")
        talk.ep = None
        if not self.talk_prefs.barge_in:
            self._close_mic()
        heard_ms = talk.audio_ms - (talk.speech_at or 0.0)
        talk.stages.append({"stage": "listen", "ms": round(heard_ms, 1),
                            "mode": talk.mode})
        self._set("thinking")
        talk.work = asyncio.get_running_loop().create_task(self._understand(talk))

    async def _understand(self, talk: Talk) -> None:
        try:
            started = time.perf_counter()
            texts = []
            for segment in talk.segments:
                texts.append(await segment)
            text = _join([t for t in texts if t])
            talk.stages.append({"stage": "ears", "engine": talk.ears_id,
                                "ms": round((time.perf_counter() - started) * 1000, 1),
                                "phrases": len(talk.segments)})
        except asyncio.CancelledError:
            raise
        except VoiceUnavailable as e:
            if self.talk is talk:
                self._fail("ears", str(e), error=False)
            return
        except Exception as e:  # noqa: BLE001 - said to the student with an error id
            if self.talk is talk:
                eid = errors.report(e, where="talk: ears")
                self._fail("error", errors.friendly(eid), error=True, error_id=eid)
            return
        if self.talk is not talk:
            return
        if not text:
            self._fail("nothing_heard", "I didn't catch that. Hold the key and try again.",
                       error=False)
            return
        self._set("thinking", words=text)
        await self._answer(talk, text)

    async def _answer(self, talk: Talk, text: str) -> None:
        source = "typed" if talk.mode == "typed" else "orb"
        talk.chat_started = True
        try:
            result = await asyncio.to_thread(self.run_chat, text, turn_id=talk.id,
                                             before=list(talk.stages), started=talk.perf,
                                             source=source)
        except asyncio.CancelledError:
            trace.cancel(talk.id)
            raise
        except trace.TurnCancelled:
            return
        except Exception as e:  # noqa: BLE001 - said to the student with an error id
            if self.talk is talk:
                eid = errors.report(e, where="talk: chat")  # the id the event row has
                self._fail("error", errors.friendly(eid), error=True, error_id=eid)
            return
        if self.talk is not talk:
            return
        talk.event_id = result.get("event_id")
        talk.outcome = result.get("outcome", "ok")
        talk.reply_at = now_ms()
        message = result["message"]
        self._set("speaking", reply=message)
        if self.orb is None:
            self._done()
            return
        self.orb.post({"type": "speak", "turn": talk.id, "message": message,
                       "speak": self.talk_prefs.speak})
        self._detector().reset()
        budget = self.t.speak_timeout_s + self.t.speak_per_char_s * len(message.get("text", ""))
        self._timer("speak", int(budget * 1000), lambda: self.phase == "speaking" and
                    self.talk is talk and self._done())

    # -- interrupting -------------------------------------------------------------------

    def _interrupt(self) -> None:
        """Stop the current turn for a new one: its voice now, its work as soon as it can."""
        if self.phase == "speaking":
            self._stop_voice()
            self._record_voice(stopped=True)
        self._cancel_work()

    def _barge_by_voice(self, audio: bytes, began: float) -> None:
        detected = now_ms()
        self._interrupt()
        problem = self._ready_to_listen()
        if problem is not None:
            self._needs_you(**problem)
            return
        talk = self._new_talk("hands_free", began)
        talk.stages.append({"stage": "barge_in", "by": "voice",
                            "ms": round(detected - began, 1)})
        talk.mic_ready_at = detected
        self._listen(talk, seed=audio)

    def _stop_voice(self) -> None:
        if self.orb is not None:
            self.orb.post({"type": "stop_voice", "at": now_ms()})

    def _cancel_work(self) -> None:
        talk = self.talk
        if talk is None:
            return
        trace.cancel(talk.id)
        for task in (talk.work, *talk.segments):
            if task is not None and not task.done():
                task.cancel()
        talk.ep = None
        for name in ("tail", "hands_free", "speak"):
            self._cancel_timer(name)

    # -- the end of a turn ----------------------------------------------------------------

    def _record_voice(self, *, stopped: bool = False) -> None:
        talk = self.talk
        if talk is None or talk.event_id is None or talk.reply_at is None:
            return
        stage: dict = {"stage": "voice", "ms": round(talk.voice_at - talk.reply_at, 1)
                       if talk.voice_at else None, "by": talk.voice_by}
        if talk.voice_at:
            stage["spoken_ms"] = round(now_ms() - talk.voice_at, 1)
        if stopped:
            stage["stopped"] = True
        from contextos import events

        self._background(events.add_stages, talk.event_id, [stage])
        talk.event_id = None  # recorded once

    def _done(self, stopped: bool = False) -> None:
        talk = self.talk
        self._cancel_timer("speak")
        self._record_voice(stopped=stopped)
        self._close_mic()
        cards = bool(self.reply and (self.reply.get("tasks") or self.reply.get("files")))
        linger = self.t.cards_ms if cards else self.t.done_ms
        outcome = talk.outcome if talk else "ok"
        self._remember(talk, "stopped" if stopped else outcome)
        self._set("done", linger_ms=linger,
                  problem=None if outcome == "ok" else {"kind": outcome})
        self._linger(linger)

    def _fail(self, kind: str, message: str, *, error: bool, error_id: str | None = None
              ) -> None:
        self._cancel_work()
        self._close_mic()
        self._remember(self.talk, kind, error_id)
        self._set("failed", problem={"kind": kind, "message": message, "error": error},
                  linger_ms=self.t.problem_ms)
        self._linger(self.t.problem_ms)

    def _needs_you(self, *, kind: str, message: str | None, fix: dict | None = None) -> None:
        self._close_mic()
        self._remember(self.talk, kind)
        self._set("needs_you", problem={"kind": kind, "message": message, "fix": fix},
                  linger_ms=self.t.problem_ms)
        self._linger(self.t.problem_ms)

    def _idle(self) -> None:
        for name in list(self._timers):
            self._cancel_timer(name)
        if self.talk is not None and self.phase in ("arming", "listening", "thinking"):
            self._remember(self.talk, "cancelled")
        self._close_mic()
        self.talk = None
        self._set("idle", words="", reply=None, problem=None, linger_ms=None)

    def _remember(self, talk: Talk | None, outcome: str, error_id: str | None = None) -> None:
        if talk is None:
            return
        self.last = {"turn": talk.id, "outcome": outcome, "words": self.words,
                     "stages": list(talk.stages), "reply": self.reply}
        if talk.chat_started or outcome == "cancelled":
            return  # the exchange recorded it, or nothing happened worth keeping
        # Never reached the chat (nothing heard, the ears failed, the mic went...): still
        # one row in the event log, with the stages it got through.
        turn = trace.Turn(id=talk.id, stages=list(talk.stages))
        turn.started = talk.perf
        self._background(_record_event, turn, self.words, outcome, error_id)

    def _linger(self, ms: int) -> None:
        def fade() -> None:
            if self.hovered:
                return  # hover(False) starts a shorter wait
            if self.phase in ("done", "failed", "needs_you"):
                self.talk = None
                self._set("idle", words="", reply=None, problem=None, linger_ms=None)
        self._timer("linger", ms, fade)

    # -- the mic ---------------------------------------------------------------------------

    def _open_mic(self) -> None:
        if self.orb is None or not self.mic_enabled or self.mic in ("open", "opening"):
            return
        self.mic = "opening"
        self.orb.post({"type": "mic", "open": True})

    def _close_mic(self) -> None:
        if self.mic in ("open", "opening") and self.orb is not None:
            self.orb.post({"type": "mic", "open": False})
        self.mic = "closed"
        if self._barge is not None:
            self._barge.reset()

    def _key_stage(self) -> None:
        """Key to listening: until the orb shows it and the mic is ready, whichever is later."""
        talk = self.talk
        if talk is None or talk.key_at is None or talk.key_stage is not None:
            return
        if talk.shown_at is None or talk.mic_ready_at is None:
            return
        ready = max(talk.shown_at, talk.mic_ready_at)
        talk.key_stage = {"stage": "key", "ms": round(max(0.0, ready - talk.key_at), 1),
                          "shown_ms": round(max(0.0, talk.shown_at - talk.key_at), 1),
                          "mic_ms": round(max(0.0, talk.mic_ready_at - talk.key_at), 1)}
        talk.stages.append(talk.key_stage)

    # -- helpers ------------------------------------------------------------------------------

    def _background(self, fn: Callable, *args) -> None:
        """Database writes and the like, off the event loop: never block a key press."""
        loop = asyncio.get_running_loop()
        loop.run_in_executor(None, fn, *args)

    async def warm(self) -> None:
        """Load the speech detectors before the first turn (Silero takes a moment)."""
        def load() -> None:
            self._scorer_for_listening()
            self._detector()
        with contextlib.suppress(Exception):
            await asyncio.to_thread(load)

    def _new_scorer(self):
        return (self._make_scorer or vad.default_scorer)()

    def _scorer_for_listening(self):
        if self._scorer is None:
            self._scorer = self._new_scorer()
        return self._scorer

    def _detector(self) -> BargeDetector:
        if self._barge is None:
            self._barge = BargeDetector(self._new_scorer(), frames=self.t.barge_frames,
                                        threshold=self.t.barge_threshold)
        return self._barge

    def _timer(self, name: str, ms: float, fn: Callable[[], object]) -> None:
        self._cancel_timer(name)
        loop = asyncio.get_running_loop()

        def run() -> None:
            self._timers.pop(name, None)
            fn()
        self._timers[name] = loop.call_later(ms / 1000, run)

    def _cancel_timer(self, name: str) -> None:
        handle = self._timers.pop(name, None)
        if handle is not None:
            handle.cancel()


def _record_event(turn: trace.Turn, text: str, outcome: str, error_id: str | None) -> None:
    from contextos import events

    events.record(turn, text=text, source="orb", outcome=outcome, error_id=error_id)


def _join(parts: list[str]) -> str:
    return " ".join(p.strip() for p in parts if p and p.strip())


def _vocabulary() -> list[str]:
    from sqlmodel import Session

    from contextos.db import get_engine
    from contextos.voice import hints

    try:
        with Session(get_engine()) as session:
            return hints.vocabulary(session)
    except Exception:  # noqa: BLE001 - hints help, they are never required
        return []


def _load_prefs():
    from sqlmodel import Session

    from contextos.db import get_engine
    from contextos.talk import prefs as talk_prefs
    from contextos.voice import prefs as voice_prefs

    with Session(get_engine()) as session:
        return talk_prefs.load(session), voice_prefs.load(session)


_manager: TurnManager | None = None


def get_manager() -> TurnManager:
    """The server's manager, made on first use (on the server's event loop)."""
    global _manager
    if _manager is None:
        _manager = TurnManager()
    return _manager


def set_manager(manager: TurnManager | None) -> None:
    global _manager
    _manager = manager


def voice_prefs_changed(prefs) -> None:
    """The voice or ears were chosen again in Settings: the next turn uses them.
    (Called from a request thread: one attribute swap, safe.)"""
    if _manager is not None:
        _manager.voice_prefs = prefs
