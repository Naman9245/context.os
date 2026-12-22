"""Telling open pages that something changed elsewhere (F2.6).

The orb and the app are one conversation: when the orb adds a message, an open
Chat page shows it at once, and when the app changes Kubo's voice, the orb hears
about it. Pages listen on the WebSocket /api/live; anything on the server calls
`publish` from any thread. Messages are small: {"type": "chat", ...}. A page
reloads what it shows; nothing the student said travels this way.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading

_subscribers: set[asyncio.Queue] = set()
_loop: asyncio.AbstractEventLoop | None = None
_lock = threading.Lock()

QUEUE_SIZE = 100  # a page that stops reading loses the oldest news, never blocks the server


def subscribe() -> asyncio.Queue:
    """A queue of messages for one listener. Call on the server's event loop."""
    global _loop
    queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
    with _lock:
        _loop = asyncio.get_running_loop()
        _subscribers.add(queue)
    return queue


def unsubscribe(queue: asyncio.Queue) -> None:
    with _lock:
        _subscribers.discard(queue)


def listeners() -> int:
    with _lock:
        return len(_subscribers)


def _deliver(message: dict) -> None:
    with _lock:
        queues = list(_subscribers)
    for queue in queues:
        if queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
        queue.put_nowait(message)


def publish(message: dict) -> None:
    """Send `message` to every listener. Safe from any thread; never raises."""
    with _lock:
        loop = _loop
        if not _subscribers or loop is None or loop.is_closed():
            return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    try:
        if running is loop:
            _deliver(message)
        else:
            loop.call_soon_threadsafe(_deliver, message)
    except RuntimeError:  # the loop closed in between: nobody is listening
        pass
