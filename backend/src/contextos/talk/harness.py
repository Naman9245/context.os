"""The recorded-audio harness for the orb's turns (F2 quality bar).

A pretend shell and a pretend orb drive a TurnManager the way the real ones do:
the key goes down and up, audio arrives in 20 ms pieces from a recording (a WAV
file, or the test tones in voice/fake.py), and the "orb" reports its mic and its
voice like the page does. No real microphone, speaker or key is ever touched.

Tests use it with the test ears and voice. scripts/talk_turns.py does the same
over a running server's real WebSockets, with the real ears when they are
downloaded, and scripts/soak.py keeps it up for hours.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Iterable

from contextos.talk.turns import Peer, TurnManager, now_ms

FRAME_MS = 20
ENDED = ("done", "failed", "needs_you", "idle")


def pieces(pcm: bytes, ms: int = FRAME_MS, rate: int = 16_000) -> Iterable[bytes]:
    """16-bit mono PCM in pieces of `ms`, as the orb sends it."""
    size = int(rate * ms / 1000) * 2
    for at in range(0, len(pcm), size):
        yield pcm[at:at + size]


async def _pause(ms: float) -> None:
    # A zero wait still lets everything else run once (Windows' timers are 15 ms coarse).
    await asyncio.sleep(ms / 1000 if ms > 0 else 0)


class FakeShell:
    def __init__(self, manager: TurnManager, info: dict | None = None):
        self.manager = manager
        self.messages: list[dict] = []
        self.peer = Peer("shell", self._receive, info=info or {"version": "harness"})

    async def _receive(self, message: dict) -> None:
        self.messages.append(message)

    def last(self, kind: str) -> dict | None:
        return next((m for m in reversed(self.messages) if m.get("type") == kind), None)


class FakeOrb:
    """Answers like the orb's page: opens "the mic" when asked, says it showed
    "listening", and "speaks" each reply for `speak_ms`, reporting the voice's
    start and end, unless told to stop."""

    def __init__(self, manager: TurnManager, *, speak_ms: float = 0.0,
                 voice_delay_ms: float = 0.0, mic_delay_ms: float = 0.0):
        self.manager = manager
        self.speak_ms, self.voice_delay_ms, self.mic_delay_ms = \
            speak_ms, voice_delay_ms, mic_delay_ms
        self.messages: list[dict] = []
        self.spoken: list[dict] = []
        self.stops: list[float] = []
        self.chimes = 0
        self.mic_open = False
        self.speaking = False
        self.voice_started_at: float | None = None
        self.peer = Peer("orb", self._receive)
        self._voice: asyncio.Task | None = None

    async def _receive(self, message: dict) -> None:
        self.messages.append(message)
        kind = message.get("type")
        if kind == "mic":
            if message.get("open"):
                await _pause(self.mic_delay_ms)
                self.mic_open = True
                self.manager.mic_event("opened", {"at": now_ms()})
            else:
                self.mic_open = False
        elif kind == "state" and message.get("phase") == "listening" and message.get("turn"):
            self.manager.shown("listening", message["turn"], now_ms())
        elif kind == "speak":
            self.spoken.append(message)
            self._voice = asyncio.get_running_loop().create_task(self._say(message))
        elif kind == "stop_voice":
            self.stops.append(now_ms())
            self.speaking = False
            if self._voice is not None:
                self._voice.cancel()
        elif kind == "chime":
            self.chimes += 1

    async def _say(self, message: dict) -> None:
        await _pause(self.voice_delay_ms)
        self.speaking = True
        self.voice_started_at = now_ms()
        self.manager.voice_event("start", self.voice_started_at)
        await _pause(self.speak_ms)
        self.speaking = False
        self.manager.voice_event("end", now_ms())


class Harness:
    def __init__(self, manager: TurnManager, *, speak_ms: float = 0.0,
                 realtime: bool = False):
        self.manager = manager
        self.realtime = realtime
        self.shell = FakeShell(manager)
        self.orb = FakeOrb(manager, speak_ms=speak_ms)

    async def __aenter__(self) -> Harness:
        for peer in (self.shell.peer, self.orb.peer):
            peer.start()
            self.manager.attach(peer)
        await self.settle()
        return self

    async def __aexit__(self, *exc) -> None:
        for peer in (self.orb.peer, self.shell.peer):
            self.manager.detach(peer)
            await peer.close()

    async def settle(self, rounds: int = 5) -> None:
        """Let the writers and the pretend pages catch up."""
        for _ in range(rounds):
            await asyncio.sleep(0)

    async def stream(self, pcm: bytes) -> None:
        for piece in pieces(pcm):
            self.manager.audio(piece)
            if self.realtime:
                await asyncio.sleep(FRAME_MS / 1000)
            else:
                await asyncio.sleep(0)

    async def press(self, *, prepare: bool = True) -> float:
        """The key held long enough: arming, then prepare, then start."""
        self.manager.key("arming", now_ms())
        if prepare:
            self.manager.key("prepare", now_ms())
        await self.settle()
        at = now_ms()
        self.manager.key("start", at)
        await self.settle()
        return at

    async def wait(self, phases: Iterable[str] = ENDED, timeout: float = 10.0) -> str:
        """Until the manager reaches one of `phases`; returns the one it reached (it
        may have moved on since: a short linger fades the orb at once)."""
        wanted = set(phases)
        if self.manager.phase in wanted:
            return self.manager.phase
        reached: asyncio.Future = asyncio.get_running_loop().create_future()

        def watch(phase: str) -> None:
            if phase in wanted and not reached.done():
                reached.set_result(phase)
        self.manager.watchers.append(watch)
        try:
            return await asyncio.wait_for(reached, timeout)
        except TimeoutError:
            raise TimeoutError(f"still {self.manager.phase!r}, waiting for {sorted(wanted)}"
                               ) from None
        finally:
            self.manager.watchers.remove(watch)

    async def say(self, pcm: bytes, *, release: bool = True, timeout: float = 20.0) -> dict:
        """One turn: hold the key, stream the recording, let go; returns how it ended."""
        started = time.perf_counter()
        await self.press()
        await self.stream(pcm)
        if release:
            self.manager.key("end", now_ms())
        result: dict = {}

        def keep(phase: str) -> None:  # what the orb showed as the turn ended
            if phase in ENDED and not result:
                m = self.manager
                result.update(phase=phase, words=m.words, reply=m.reply, problem=m.problem,
                              last=m.last)
        self.manager.watchers.append(keep)
        try:
            await self.wait(timeout=timeout)
        finally:
            self.manager.watchers.remove(keep)
        result["seconds"] = time.perf_counter() - started
        return result

    async def idle(self, timeout: float = 10.0) -> None:
        """Wait for the orb to fade (the end of the turn's linger)."""
        with contextlib.suppress(TimeoutError):
            await self.wait({"idle"}, timeout=timeout)
