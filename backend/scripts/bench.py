"""Time the API against a big library (make_big_fixture.py), with the AI off.

    .venv/bin/python scripts/bench.py /tmp/contextos-big [--rounds 40]

Each endpoint is called ROUNDS times in-process (no network) after one warm-up
call; p50 and p95 are printed per endpoint, then the p95 of every call
together, which F0's quality bar wants under 200 ms.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

GETS = [
    "/api/health",
    "/api/files?limit=100",
    "/api/files?limit=0",
    "/api/files?limit=100&offset=5000",
    "/api/files?limit=100&q=normalization",
    "/api/files?limit=100&subject=Operating%20Systems",
    "/api/subjects",
    "/api/tasks",
    "/api/kubo/briefing",
    "/api/chat?limit=200",
    "/api/chat?limit=6",
    "/api/organize/plan",
    "/api/organize/status",
    "/api/events?limit=50",
    "/api/diagnostics",
]


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, round(p / 100 * len(ordered) + 0.5) - 1))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--rounds", type=int, default=40)
    args = parser.parse_args()
    data = args.data_dir.expanduser().resolve()
    os.environ.update(DATA_DIR=str(data), LIBRARY_ROOT=str(data / "Library"),
                      WATCH_DIRS=str(data / "Downloads"), WATCH_ENABLED="false",
                      REMINDERS_ENABLED="false", LLM_PROVIDER="none")

    from fastapi.testclient import TestClient

    from contextos.config import Settings, set_settings

    set_settings(Settings(_env_file=None))
    from contextos.main import create_app

    every: list[float] = []
    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as client:
        print(f"{'endpoint':<52} {'p50':>8} {'p95':>8}  size")
        for path in GETS:
            first = client.get(path)
            assert first.status_code == 200, (path, first.status_code, first.text[:200])
            times = []
            for _ in range(args.rounds):
                start = time.perf_counter()
                client.get(path)
                times.append((time.perf_counter() - start) * 1000)
            every += times
            print(f"GET {path:<48} {percentile(times, 50):7.1f}  {percentile(times, 95):7.1f}  "
                  f"{len(first.content) / 1024:.0f} KB")
        times = []
        for _ in range(max(5, args.rounds // 4)):
            start = time.perf_counter()
            r = client.post("/api/chat", json={"text": "what's due this week"})
            times.append((time.perf_counter() - start) * 1000)
            assert r.status_code == 200, r.text[:200]
        every += times
        print(f"{'POST /api/chat (rules)':<52} {percentile(times, 50):7.1f}  "
              f"{percentile(times, 95):7.1f}")
    print(f"\nall calls: p95 {percentile(every, 95):.1f} ms (target under 200 ms)")


if __name__ == "__main__":
    main()
