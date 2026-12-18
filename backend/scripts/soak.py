"""Kubo's soak test (F2): hours of turns, with memory and CPU written down every
minute. It passes when nothing died, no turn failed and memory grew by less
than 50 MB (the first hour after warming up against the last hour). A shorter
run also fails when memory is still climbing fast enough to pass 50 MB in 8 hours.

    .venv/bin/python scripts/soak.py --hours 8            # the server
    .venv/bin/python scripts/soak.py --hours 8 --shell    # and Kubo's desktop app

It starts scripts/e2e_server.py (throwaway folders, the test voice and ears)
and runs a turn every --every seconds:

- the server alone: a pretend shell and orb (scripts/talk_turns.py) hold the
  key and stream a recorded ripple; every fifth answer is talked over.
- --shell: Kubo's desktop app runs too (attached to the server, on port 8000),
  and its own orb does the listening and speaking, with a fake microphone and
  no sound (KUBO_TEST_MEDIA=1). A pretend shell holds the key, so no real key
  is pressed; the orb still pops up for each turn, so run it when the laptop
  is free (overnight). Build the app first (cargo build in desktop/src-tauri).
  The app's own key still works: a turn someone starts on the laptop (holding
  the key, quick type) is waited out and listed, and isn't one of the soak's.

On Windows it asks the laptop not to sleep while it runs (the screen may still
turn off): sleeping pauses the turns, and the server's first 8-hour run lost
102 minutes that way. Closing the lid or choosing Sleep still sleeps.

The samples go to a CSV in the system's temp folder (the path is printed).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx
import psutil
import websockets

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from talk_turns import TalkClient, Turn, pieces, ripple, set_engines  # noqa: E402

SHELL_PORT = 8000  # the desktop app only talks to this port
GROWTH_LIMIT_MB = 50
TARGET_HOURS = 8  # the soak docs/prd/F2-anywhere.md asks for
LIVE = ("listening", "thinking", "speaking")  # Kubo is busy with a turn (talk/turns.py)


_seen: dict[int, psutil.Process] = {}


def stay_awake(on: bool) -> None:
    """Keeps Windows from sleeping while the soak runs (asked of this thread, so it
    ends with the script at the latest)."""
    if sys.platform != "win32":
        return
    import ctypes

    set_state = ctypes.windll.kernel32.SetThreadExecutionState
    set_state.restype = ctypes.c_uint32  # the previous state; 0 means it failed
    continuous, system_required = 0x80000000, 0x00000001
    if not set_state(continuous | (system_required if on else 0)) and on:
        print("Windows didn't agree to stay awake: keep the laptop from sleeping yourself.",
              flush=True)


def tree(proc: psutil.Process) -> list[psutil.Process]:
    """The process and its children (the venv's python.exe starts the real one, and
    the app has its WebView2 processes). The same objects each time: psutil measures
    CPU since the object's last reading."""
    try:
        found = [proc, *proc.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []
    return [_seen.setdefault(p.pid, p) for p in found]


def private_mb(procs: list[psutil.Process]) -> float:
    """Memory the processes hold for themselves (what a leak grows)."""
    total = 0
    for p in procs:
        try:
            info = p.memory_info()
            private = getattr(info, "private", None)  # Windows
            total += private if private is not None else p.memory_full_info().uss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total / 2**20


def cpu_percent(procs: list[psutil.Process]) -> float:
    """CPU since the last call, as a share of the whole laptop."""
    total = 0.0
    for p in procs:
        try:
            total += p.cpu_percent(None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return total / (psutil.cpu_count() or 1)


def kill(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    for p in reversed(tree(psutil.Process(proc.pid))):
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass


async def wait_until(check, timeout: float, what: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if await check():
                return
        except (httpx.HTTPError, OSError):
            pass
        await asyncio.sleep(0.25)
    raise SystemExit(f"{what} did not happen within {timeout:.0f} s")


class ShellDriver:
    """Holds the key for Kubo's desktop app; its own orb listens and speaks.

    The app's real key works too. A turn started on the laptop itself (holding the
    key, quick type) keeps Kubo busy, and a key pressed then is ignored (the first
    overnight soak lost a turn that way), so each turn waits for Kubo to be idle.
    Those turns go in `outside`."""

    def __init__(self, base: str, outside: list[datetime] | None = None):
        self.base = base
        self.states: asyncio.Queue = asyncio.Queue()
        self.phase = "idle"  # the server's latest
        self.own = False  # one of the soak's turns is under way
        self.outside = outside if outside is not None else []
        self._ws: websockets.ClientConnection | None = None
        self._task: asyncio.Task | None = None

    async def __aenter__(self) -> ShellDriver:
        self._ws = await websockets.connect(self.base.replace("http", "ws", 1) + "/api/talk/shell")
        await self._ws.send(json.dumps({"type": "hello", "version": "soak"}))
        self._task = asyncio.create_task(self._loop())
        return self

    async def __aexit__(self, *exc) -> None:
        if self._task is not None:
            self._task.cancel()
        if self._ws is not None:
            await self._ws.close()

    async def _loop(self) -> None:
        async for raw in self._ws:
            m = json.loads(raw)
            if m.get("type") == "state":
                phase = m.get("phase")
                if phase in LIVE and self.phase not in LIVE and not self.own:
                    self.outside.append(datetime.now())
                    print(f"{datetime.now():%H:%M} Kubo started a turn on the laptop itself "
                          "(its key or quick type): not one of the soak's", flush=True)
                self.phase = phase
                await self.states.put(m)

    async def key(self, phase: str) -> None:
        await self._ws.send(json.dumps({"type": "key", "phase": phase, "at": time.time() * 1000}))

    async def wait_for(self, phases: tuple[str, ...], timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            m = await asyncio.wait_for(self.states.get(), max(0.01, deadline - time.monotonic()))
            if m.get("phase") in phases:
                return m

    async def turn(self, audio: list[bytes] | None = None, *, barge: bool = False) -> Turn:
        while not self.states.empty():
            self.states.get_nowait()
        t = Turn()
        if self.phase != "idle":  # busy with a turn started on the laptop itself
            try:
                await self.wait_for(("idle",), 60)
            except TimeoutError:
                t.phase = "busy"  # Kubo never came back: a stuck turn
                return t
        self.own = True
        try:
            await self.key("arming")
            await self.wait_for(("arming",), 10)
            await self.key("prepare")
            await asyncio.sleep(0.3)  # the orb opens the (fake) microphone
            await self.key("start")
            state = await self.wait_for(("listening", "needs_you", "failed"), 10)
            if state["phase"] != "listening":
                t.phase = state["phase"]
                await self.key("end")
                return t
            await asyncio.sleep(1.0)  # "talking": the fake microphone's beeps
            await self.key("end")
            final = await self.wait_for(("done", "failed", "needs_you"), 60)
            t.phase = final["phase"]
            t.reply = "Spotify"  # the shell isn't told the words; the event log has them
            await self.wait_for(("idle",), 30)
            return t
        finally:
            self.own = False


async def run(args: argparse.Namespace) -> int:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.out or Path(tempfile.gettempdir()) / f"kubo-soak-{stamp}.csv")
    port = SHELL_PORT if args.shell else args.port
    base = f"http://127.0.0.1:{port}"
    if any(c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN
           for c in psutil.net_connections("tcp")):
        raise SystemExit(f"Port {port} is in use: stop that server first.")

    stay_awake(True)
    server_log = out.with_suffix(".server.log").open("w")
    server = subprocess.Popen([sys.executable, str(HERE / "e2e_server.py"), str(port)],
                              stdout=server_log, stderr=subprocess.STDOUT)
    shell = None
    try:
        async def healthy() -> bool:
            async with httpx.AsyncClient(timeout=2) as http:
                return (await http.get(f"{base}/api/health")).status_code == 200
        await wait_until(healthy, 120, "The server starting")
        await set_engines(base, "fake:en", "fake:ears")

        if args.shell:
            async with httpx.AsyncClient(base_url=base, timeout=10) as http:
                prefs = (await http.get("/api/talk")).json()["prefs"]
                # The fake microphone never stops beeping, which would count as talking
                # over every answer: the soak leaves interrupting to talk_turns.py.
                await http.put("/api/talk/prefs", json={**prefs, "barge_in": False})
            env = {**os.environ, "KUBO_ATTACH": "1", "KUBO_TEST_MEDIA": "1"}
            shell = subprocess.Popen([str(args.shell_exe), "--autostart"], env=env)

            async def attached() -> bool:
                async with httpx.AsyncClient(timeout=2) as http:
                    status = (await http.get(f"{base}/api/talk")).json()["status"]
                    return status["shell"] and status["orb"]
            await wait_until(attached, 60, "Kubo's desktop app connecting")

        procs = {"server": psutil.Process(server.pid)}
        if shell is not None:
            procs["app"] = psutil.Process(shell.pid)
        for p in procs.values():
            cpu_percent(tree(p))

        print(f"Soaking for {args.hours} h, a turn every {args.every:.0f} s. Samples: {out}",
              flush=True)
        return await soak(args, base, server, shell, procs, out)
    finally:
        kill(shell)
        kill(server)
        server_log.close()
        stay_awake(False)


async def soak(args, base, server, shell, procs, out: Path) -> int:
    audio = pieces(ripple(800))
    started = time.time()
    ends = started + args.hours * 3600
    turns = failed = barged = 0
    died: str | None = None
    rows: list[dict] = []
    last_sample = time.time()
    slept_s = 0.0
    outside: list[datetime] = []  # turns started on the laptop itself (--shell)
    make = (lambda: ShellDriver(base, outside)) if shell is not None else (lambda: TalkClient(base))

    with out.open("w", newline="") as f:
        fields = ["time", "minutes", "turns", "failed", *(f"{k}_mb" for k in procs),
                  *(f"{k}_cpu" for k in procs)]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        client = None
        while time.time() < ends and died is None:
            began = time.time()
            try:
                if client is None:
                    client = await make().__aenter__()
                barge = shell is None and (turns + 1) % 5 == 0
                t = await client.turn(audio, barge=barge)
                ok = t.ok and "spotify" in t.reply.lower()
            except (TimeoutError, OSError, websockets.ConnectionClosed) as e:
                ok, t = False, Turn(phase=type(e).__name__)
                if client is not None:
                    await client.__aexit__(None, None, None)
                client = None
            turns += 1
            barged += bool(t.barge_ms)
            if not ok:
                failed += 1
                print(f"{datetime.now():%H:%M} turn {turns} failed: {t.phase} {t.problem or ''}",
                      flush=True)

            for name, proc in (("server", server), ("app", shell)):
                if proc is not None and proc.poll() is not None:
                    died = f"the {name} exited with code {proc.returncode}"

            now = time.time()
            if now - last_sample >= 60 or died:
                gap = now - last_sample
                if gap > 180:  # the laptop slept
                    slept_s += gap
                last_sample = now
                row = {"time": datetime.now().isoformat(timespec="seconds"),
                       "minutes": round((now - started) / 60, 1), "turns": turns,
                       "failed": failed}
                for name, p in procs.items():
                    row[f"{name}_mb"] = round(private_mb(tree(p)), 1)
                    row[f"{name}_cpu"] = round(cpu_percent(tree(p)), 2)
                rows.append(row)
                writer.writerow(row)
                f.flush()
                if len(rows) % 10 == 1:
                    print(", ".join(f"{k} {v}" for k, v in row.items()), flush=True)

            await asyncio.sleep(max(0.0, args.every - (time.time() - began)))
        if client is not None:
            await client.__aexit__(None, None, None)

    return verdict(rows, procs, turns, failed, barged, died, slept_s, outside)


def climb(rows: list[dict], name: str, since: float) -> float:
    """How fast memory rises after warming up, in MB an hour: a straight line through
    the samples."""
    points = [(r["minutes"], r[f"{name}_mb"]) for r in rows if r["minutes"] >= since]
    if len(points) < 3:
        return 0.0
    slope, _ = statistics.linear_regression([m for m, _ in points], [mb for _, mb in points])
    return slope * 60


def verdict(rows, procs, turns, failed, barged, died, slept_s, outside=()) -> int:
    print(f"\n{turns} turns ({barged} talked over), {failed} failed"
          + (f"; the laptop slept {slept_s / 60:.0f} min" if slept_s else ""))
    if outside:
        times = ", ".join(f"{t:%H:%M}" for t in outside)
        print(f"Not counted: {len(outside)} started on the laptop itself (its key or quick "
              f"type), at {times}. The soak waited for {'it' if len(outside) == 1 else 'them'}.")
    if died:
        print(f"FAILED: {died}")
        return 1
    if len(rows) < 4:
        print("Too short to judge memory.")
        return 1 if failed else 0
    minutes = rows[-1]["minutes"]
    warm = min(10.0, minutes * 0.1)
    window = 60.0 if minutes >= 150 else minutes / 4
    first = [r for r in rows if warm <= r["minutes"] < warm + window]
    last = [r for r in rows if r["minutes"] > minutes - window]
    passed = failed == 0
    for name in procs:
        before = statistics.median(r[f"{name}_mb"] for r in first)
        after = statistics.median(r[f"{name}_mb"] for r in last)
        cpu = statistics.mean(r[f"{name}_cpu"] for r in rows)
        grew = after - before
        rate = climb(rows, name, warm)
        # A run shorter than the bar's is judged by where its climb is heading too
        # (once there is half an hour of it to draw the line through).
        short = minutes < TARGET_HOURS * 60 and minutes - warm >= 30
        ahead = rate * TARGET_HOURS if short else None
        ok = grew < GROWTH_LIMIT_MB and (ahead is None or ahead < GROWTH_LIMIT_MB)
        passed &= ok
        heading = "" if ahead is None else f", {ahead:+.0f} MB in {TARGET_HOURS} hours at that rate"
        print(f"{name}: {before:.0f} MB -> {after:.0f} MB ({grew:+.1f} MB, limit "
              f"+{GROWTH_LIMIT_MB}); rising {rate:+.1f} MB an hour{heading}; "
              f"CPU {cpu:.2f}% of the laptop on average" + ("" if ok else "  <- too much"))
    print("PASSED" if passed else "FAILED")
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    root = HERE.parent.parent / "desktop" / "src-tauri" / "target"
    exe = "kubo.exe" if sys.platform == "win32" else "kubo"
    built = next((p for p in (root / "release" / exe, root / "debug" / exe) if p.exists()),
                 root / "debug" / exe)
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--hours", type=float, default=8)
    parser.add_argument("--every", type=float, default=30, help="seconds between turns")
    parser.add_argument("--port", type=int, default=8766, help="the server's port (no --shell)")
    parser.add_argument("--shell", action="store_true", help="run Kubo's desktop app too")
    parser.add_argument("--shell-exe", type=Path, default=built)
    parser.add_argument("--out", type=Path, help="where to write the samples (CSV)")
    return asyncio.run(run(parser.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
