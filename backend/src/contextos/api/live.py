"""WS /live: open pages hear that something changed elsewhere (F2.6), such as a
message the orb added to the chat. See contextos/live.py."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from contextos import live
from contextos.security import local_socket

router = APIRouter(tags=["live"])


@router.websocket("/live")
async def live_socket(ws: WebSocket) -> None:
    if not local_socket(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    queue = live.subscribe()

    async def drain_incoming() -> None:
        # Nothing is expected from the page; reading notices when it goes away.
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                return

    reader = asyncio.create_task(drain_incoming())
    try:
        while not reader.done():
            getter = asyncio.create_task(queue.get())
            done, _ = await asyncio.wait({getter, reader}, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                await ws.send_json(getter.result())
            else:
                getter.cancel()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        live.unsubscribe(queue)
        reader.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await reader
