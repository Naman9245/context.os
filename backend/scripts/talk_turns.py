"""Turns in a row through a running server's real WebSockets, from recorded audio
(F2's quality bar: 500 turns with no failure).

    .venv/bin/python scripts/e2e_server.py 8765          # in one terminal
    .venv/bin/python scripts/talk_turns.py --turns 500   # in another

This stands in for the desktop shell (it holds the key on /api/talk/shell) and
for the orb's page (it opens "the mic", streams audio on /api/talk/orb and
"speaks" each answer), so each turn goes through the server's real path: the
key, the ears, the chat, the voice and the event log. Every fifth turn the
student talks over Kubo's answer instead, and the time until Kubo's voice is
told to stop is measured (the target is under 150 ms).

By default it uses the test voice and test ears (no models) and streams a
speech-like ripple. With real engines, give a 16 kHz mono WAV of you saying a
command and what the answer should contain:

    scripts/talk_turns.py --voice piper:en_GB-alba-medium --ears whisper:base \\
        --wav open_spotify.wav --expect Spotify

Never point it at the real ~/.contextos: the chat history would fill with test
turns. scripts/e2e_server.py keeps everything in a temporary folder.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import json
import math
import statistics
import sys
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import websockets

PIECE_MS = 20
RATE = 16_000


def now_ms() -> float:
    return time.time() * 1000


def ripple(ms: float, amp: float = 0.3) -> bytes:
    """Speech-like noise, loud enough for the loudness detector (scripts only)."""
    n = int(RATE * ms / 1000)
    return array.array("h", (int(amp * 32767 * math.sin(i * 0.37) * math.sin(i * 0.011 + 0.5))
                             for i in range(n))).tobytes()


def read_wav(path: Path) -> bytes:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise SystemExit(f"{path}: needs 16 kHz, mono, 16-bit PCM")
        return w.readframes(w.getnframes())


def pieces(pcm: bytes, ms: int = PIECE_MS) -> list[bytes]:
    size = RATE * ms // 1000 * 2
    return [pcm[i:i + size] for i in range(0, len(pcm), size)]


@dataclass
class Turn:
    listening_ms: float | None = None  # "start" sent -> the orb told it's listening
    answer_ms: float | None = None  # key up -> the answer to speak
    barge_ms: float | None = None  # talking over Kubo -> its voice told to stop
    phase: str = ""
    words: str = ""
    reply: str = ""
    problem: str | None = None

    @property
    def ok(self) -> bool:
        return self.phase == "done" and not self.problem


@dataclass
class TalkClient:
    """One pretend shell and one pretend orb on a server."""

    base: str
    speak_ms: float = 30  # how long each answer "plays"
    states: asyncio.Queue = field(default_factory=asyncio.Queue)
    _shell: websockets.ClientConnection | None = None
    _orb: websockets.ClientConnection | None = None
    _tasks: list[asyncio.Task] = field(default_factory=list)
    _speak: asyncio.Queue = field(default_factory=asyncio.Queue)
    _voice_started: asyncio.Event = field(default_factory=asyncio.Event)
    _stopped: asyncio.Event = field(default_factory=asyncio.Event)
    _stopped_at: float = 0.0
    _long_voice: bool = False

    async def __aenter__(self) -> TalkClient:
        ws = self.base.replace("http", "ws", 1)
        self._shell = await websockets.connect(f"{ws}/api/talk/shell")
        await self._shell.send(json.dumps({"type": "hello", "version": "talk_turns"}))
        # The orb that connects last gets the audio: this one, not an open app's.
        self._orb = await websockets.connect(f"{ws}/api/talk/orb")
        await self._orb.send(json.dumps({"type": "hello", "shell": True}))
        self._tasks = [asyncio.create_task(self._drain_shell()),
                       asyncio.create_task(self._orb_loop())]
        return self

    async def __aexit__(self, *exc) -> None:
        for task in self._tasks:
            task.cancel()
        for ws in (self._shell, self._orb):
            if ws is not None:
                await ws.close()

    async def _drain_shell(self) -> None:
        async for _ in self._shell:  # prefs and states for the shell: nothing to do
            pass

    async def _orb_loop(self) -> None:
        async for raw in self._orb:
            if not isinstance(raw, str):
                continue
            m = json.loads(raw)
            kind = m.get("type")
            if kind == "mic":
                event = "opened" if m.get("open") else "closed"
                await self._send_orb({"type": "mic", "event": event, "at": now_ms()})
            elif kind == "state":
                if m.get("phase") == "listening" and m.get("turn"):
                    await self._send_orb({"type": "shown", "phase": "listening",
                                          "turn": m["turn"], "at": now_ms()})
                await self.states.put(m)
            elif kind == "speak":
                await self._speak.put((time.monotonic(), m))
                asyncio.create_task(self._say())
            elif kind == "stop_voice":
                self._stopped_at = time.monotonic()
                self._stopped.set()

    async def _send_orb(self, message: dict) -> None:
        await self._orb.send(json.dumps(message))

    async def _say(self) -> None:
        """Plays the answer: short, or (to be talked over) until told to stop."""
        await self._send_orb({"type": "voice", "event": "start", "at": now_ms(), "by": "stream"})
        self._voice_started.set()
        if self._long_voice:
            try:
                await asyncio.wait_for(self._stopped.wait(), 5)
            except TimeoutError:
                pass
        else:
            await asyncio.sleep(self.speak_ms / 1000)
        await self._send_orb({"type": "voice", "event": "end", "at": now_ms()})

    async def key(self, phase: str) -> None:
        await self._shell.send(json.dumps({"type": "key", "phase": phase, "at": now_ms()}))

    async def wait_for(self, phases: tuple[str, ...], timeout: float = 30) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no {phases} within {timeout} s")
            m = await asyncio.wait_for(self.states.get(), left)
            if m.get("phase") in phases:
                return m

    async def stream(self, audio: list[bytes], *, until: asyncio.Event | None = None) -> float:
        """Sends audio as a microphone would, one piece every 20 ms; returns when it began."""
        began = time.monotonic()
        for n, piece in enumerate(audio):
            if until is not None and until.is_set():
                break
            await self._orb.send(piece)
            await asyncio.sleep(max(0.0, began + (n + 1) * PIECE_MS / 1000 - time.monotonic()))
        return began

    async def turn(self, audio: list[bytes], *, barge: bool = False,
                   timeout: float = 60) -> Turn:
        """Hold the key, talk, let go, and wait for Kubo to finish (or talk over it)."""
        for queue in (self.states, self._speak):
            while not queue.empty():
                queue.get_nowait()
        self._voice_started.clear()
        self._stopped.clear()
        self._long_voice = barge
        t = Turn()
        await self.key("arming")
        await self.wait_for(("arming",))
        await self.key("prepare")
        await asyncio.sleep(0.05)
        sent = time.monotonic()
        await self.key("start")
        state = await self.wait_for(("listening", "needs_you", "failed"))
        if state["phase"] != "listening":
            t.phase, t.problem = state["phase"], (state.get("problem") or {}).get("message")
            await self.key("end")
            return t
        t.listening_ms = (time.monotonic() - sent) * 1000
        await self.stream(audio)
        await asyncio.sleep(0.25)  # a moment of silence, as when someone stops talking
        released = time.monotonic()
        await self.key("end")
        if barge:
            return await self._talk_over(t, audio, released, timeout)
        final = await self.wait_for(("done", "failed", "needs_you", "idle"), timeout)
        if not self._speak.empty():
            at, speak = self._speak.get_nowait()
            t.answer_ms = (at - released) * 1000
            t.reply = (speak.get("message") or {}).get("text", "")
        t.phase, t.words = final["phase"], final.get("words", "")
        t.reply = t.reply or ((final.get("reply") or {}).get("text") or "")
        t.problem = (final.get("problem") or {}).get("message")
        return t

    async def _talk_over(self, t: Turn, audio: list[bytes], released: float,
                         timeout: float) -> Turn:
        state = await self.wait_for(("speaking", "failed", "needs_you", "done"), timeout)
        if state["phase"] != "speaking":
            t.phase, t.problem = state["phase"], (state.get("problem") or {}).get("message")
            return t
        at, speak = await asyncio.wait_for(self._speak.get(), 5)
        t.answer_ms = (at - released) * 1000
        t.reply = (speak.get("message") or {}).get("text", "")
        t.words = state.get("words", "")
        await asyncio.wait_for(self._voice_started.wait(), 5)
        await asyncio.sleep(0.6)  # past the first 400 ms, when Kubo's own echo settles
        began = await self.stream(audio * 3, until=self._stopped)
        if not self._stopped.is_set():
            t.phase, t.problem = "speaking", "talking over Kubo did not stop its voice"
            return t
        t.barge_ms = (self._stopped_at - began) * 1000
        # Talking over Kubo starts a new turn; Esc ends it, as the student might.
        await self._shell.send(json.dumps({"type": "esc"}))
        await self.wait_for(("idle",), 15)
        t.phase = "done"
        return t


async def set_engines(base: str, voice: str, ears: str) -> dict:
    """Chooses the voice and ears, and returns the old choice to put back."""
    async with httpx.AsyncClient(base_url=base, timeout=30) as http:
        old = (await http.get("/api/voice")).json()["prefs"]
        r = await http.put("/api/voice/prefs", json={**old, "voice": voice, "ears": ears})
        r.raise_for_status()
        return old


async def restore_engines(base: str, old: dict) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=30) as http:
        await http.put("/api/voice/prefs", json=old)


def stats(values: list[float]) -> str:
    if not values:
        return "-"
    values = sorted(values)
    p95 = values[min(len(values) - 1, int(len(values) * 0.95))]
    return (f"median {statistics.median(values):.0f} ms, p95 {p95:.0f} ms, "
            f"worst {values[-1]:.0f} ms ({len(values)} turns)")


def summary(turns: list[Turn]) -> str:
    return "\n".join([
        f"key held to listening:  {stats([t.listening_ms for t in turns if t.listening_ms])}",
        f"key up to the answer:   {stats([t.answer_ms for t in turns if t.answer_ms])}",
        f"talking over Kubo:      {stats([t.barge_ms for t in turns if t.barge_ms])}",
    ])


async def run(args: argparse.Namespace) -> int:
    audio = pieces(read_wav(args.wav) if args.wav else ripple(args.talk_ms))
    old = await set_engines(args.base, args.voice, args.ears)
    turns: list[Turn] = []
    failed = 0
    try:
        async with TalkClient(args.base) as client:
            for n in range(1, args.turns + 1):
                barge = args.barge_every > 0 and n % args.barge_every == 0
                t = await client.turn(audio, barge=barge)
                turns.append(t)
                if not (t.ok and args.expect.lower() in t.reply.lower()):
                    failed += 1
                    print(f"turn {n}: {t.phase}: heard {t.words!r}, answered {t.reply!r}, "
                          f"problem {t.problem!r}", file=sys.stderr)
                if n % 50 == 0 or n == args.turns:
                    print(f"{n} turns, {failed} failed", flush=True)
    finally:
        await restore_engines(args.base, old)
    print(summary(turns))
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="http://127.0.0.1:8765",
                        help="the server (scripts/e2e_server.py)")
    parser.add_argument("--turns", type=int, default=500)
    parser.add_argument("--barge-every", type=int, default=5,
                        help="talk over every Nth answer (0: never)")
    parser.add_argument("--voice", default="fake:en")
    parser.add_argument("--ears", default="fake:ears")
    parser.add_argument("--wav", type=Path, help="16 kHz mono WAV to say each turn")
    parser.add_argument("--talk-ms", type=float, default=800, help="length of the ripple")
    parser.add_argument("--expect", default="Spotify", help="text each answer must contain")
    return asyncio.run(run(parser.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
