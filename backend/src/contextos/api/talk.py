"""Talk from anywhere (F2): the desktop shell's and the orb's connections, and
their settings.

- WS /talk/shell: the desktop shell (desktop/). It says when the talk key goes
  down and up, and the tray's Mic and Pause; it hears the key to watch and
  whether the orb should show.
- WS /talk/orb: the orb's page. It sends the mic's audio (16-bit PCM at 16 kHz)
  while asked to, and what its voice is doing; it hears the state to draw, when
  to open the mic and what to say.
- GET /talk, PUT /talk/prefs: the settings and how things stand, for Settings.
- POST /talk/type: quick type (F2.10). POST /talk/shell: tell the shell
  something (start with Windows, put the orb back in its corner).
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlmodel import Session

from contextos.db import get_session
from contextos.security import local_socket
from contextos.talk import prefs as talk_prefs
from contextos.talk import privacy
from contextos.talk.prefs import KEYS, TalkPrefs
from contextos.talk.turns import Peer, TurnManager, get_manager

log = logging.getLogger("contextos.talk")
router = APIRouter(prefix="/talk", tags=["talk"])

MAX_FRAME = 64_000  # bytes of audio in one message: 2 s at 16 kHz, far more than a piece


@router.get("")
def status(session: Session = Depends(get_session)) -> dict:
    manager = get_manager()
    ears, problem = manager.ears_for_orb()
    return {
        "prefs": talk_prefs.load(session).model_dump(),
        "keys": list(KEYS),
        "status": manager.status(),
        "mic_access": privacy.check().out(),
        "ears": {"id": ears.id if ears else None, "name": ears.name if ears else None,
                 "ready": ears is not None, "problem": problem},
    }


@router.put("/prefs", response_model=TalkPrefs)
async def put_prefs(body: TalkPrefs) -> TalkPrefs:
    def save() -> TalkPrefs:
        from contextos.db import get_engine

        with Session(get_engine()) as session:
            return talk_prefs.save(session, body)

    saved = await run_in_threadpool(save)
    get_manager().reload_prefs(saved)
    return saved


class TypeIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/type", status_code=202)
async def type_command(body: TypeIn) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Type something for Kubo.")
    return {"turn": get_manager().typed(text)}


class ShellIn(BaseModel):
    autostart: bool | None = None  # start with Windows
    reset_orb: bool = False  # put the orb back in its corner


@router.post("/shell", status_code=202)
async def tell_shell(body: ShellIn) -> dict:
    manager = get_manager()
    if not manager.shells:
        raise HTTPException(409, "Kubo's desktop app isn't running.")
    message = {"type": "shell", **body.model_dump(exclude_none=True)}
    for shell in manager.shells:
        shell.post(message)
    return {"sent": True}


# -- the sockets ---------------------------------------------------------------------------

async def _json(ws: WebSocket, text: str) -> dict | None:
    try:
        message = json.loads(text)
    except ValueError:
        return None
    return message if isinstance(message, dict) else None


def _at(message: dict) -> float | None:
    at = message.get("at")
    return float(at) if isinstance(at, int | float) else None


@router.websocket("/shell")
async def shell_socket(ws: WebSocket) -> None:
    if not local_socket(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        hello = await asyncio.wait_for(ws.receive_json(), timeout=10)
    except (WebSocketDisconnect, ValueError, TimeoutError):
        return
    if not isinstance(hello, dict) or hello.get("type") != "hello":
        await ws.close(code=1002)
        return
    manager = get_manager()
    peer = Peer("shell", ws.send_json, info={k: v for k, v in hello.items() if k != "type"})
    peer.start()
    manager.attach(peer)
    log.info("the desktop shell connected (%s)", hello.get("version", "?"))
    try:
        while True:
            message = await ws.receive_json()
            if isinstance(message, dict):
                _from_shell(manager, peer, message)
    except (WebSocketDisconnect, ValueError, RuntimeError):
        pass
    finally:
        manager.detach(peer)
        await peer.close()
        log.info("the desktop shell disconnected")


def _from_shell(manager: TurnManager, peer: Peer, message: dict) -> None:
    kind = message.get("type")
    if kind == "key":
        phase = message.get("phase")
        if phase in ("arming", "prepare", "start", "end", "cancel"):
            manager.key(phase, _at(message))
    elif kind == "esc":
        manager.esc()
    elif kind == "mic":
        manager.set_mic(bool(message.get("on", True)))
    elif kind == "pause":
        manager.set_paused(bool(message.get("on", False)))
    elif kind == "power":
        manager.power(str(message.get("event", "")))
    elif kind == "info":
        peer.info.update({k: v for k, v in message.items() if k != "type"})
    elif kind == "ping":
        peer.post({"type": "pong"})


@router.websocket("/orb")
async def orb_socket(ws: WebSocket) -> None:
    if not local_socket(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    manager = get_manager()
    peer = Peer("orb", ws.send_json)
    peer.start()
    manager.attach(peer)
    asyncio.get_running_loop().create_task(manager.warm())
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            data = message.get("bytes")
            if data:
                if peer is manager.orb and len(data) <= MAX_FRAME:
                    manager.audio(data)
            elif message.get("text"):
                parsed = await _json(ws, message["text"])
                if parsed is not None:
                    _from_orb(manager, peer, parsed)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        manager.detach(peer)
        await peer.close()


def _from_orb(manager: TurnManager, peer: Peer, message: dict) -> None:
    kind = message.get("type")
    if kind == "mic" and peer is manager.orb:
        manager.mic_event(str(message.get("event", "")), message)
    elif kind == "voice" and peer is manager.orb:
        by = message.get("by")
        manager.voice_event(str(message.get("event", "")), _at(message),
                            by=by if by in ("stream", "browser") else None)
    elif kind == "shown":
        manager.shown(str(message.get("phase", "")), message.get("turn"), _at(message))
    elif kind == "cancel":
        manager.cancel()
    elif kind == "hover":
        manager.hover(bool(message.get("on")))
    elif kind == "open":
        # Clicking the orb opens the chat; a fix button opens Windows' microphone
        # settings. The shell decides what it may open.
        relay = {"type": "open"}
        if isinstance(message.get("path"), str) and message["path"].startswith("/"):
            relay["path"] = message["path"][:200]
        if message.get("uri") == privacy.SETTINGS_URI:
            relay["uri"] = privacy.SETTINGS_URI
        for shell in manager.shells:
            shell.post(relay)
    elif kind == "hello":
        peer.info.update({k: v for k, v in message.items() if k != "type"})
    elif kind == "ping":
        peer.post({"type": "pong"})
