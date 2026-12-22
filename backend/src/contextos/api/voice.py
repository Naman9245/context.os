"""Kubo's voice and ears over HTTP (F1.9), model downloads with consent (F1.10)
and the voice lab (F1.1).

- /voice/speak streams 16-bit mono PCM at 24 kHz (header X-Sample-Rate) while
  the rest of the reply is still being made; the app plays it as it arrives and
  stops it by cancelling the request.
- /voice/transcribe takes one WAV utterance; /voice/listen is a WebSocket that
  takes the mic's audio as it comes, notices where each utterance ends and
  answers with its text.
- Recordings are sent as raw WAV bodies; what the student typed about them goes
  in JSON afterwards, never in a URL (URLs end up in logs).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from contextos import live
from contextos.config import get_settings
from contextos.db import get_engine, get_session
from contextos.models import VoiceClip, VoiceRating
from contextos.security import local_socket
from contextos.voice import hints, lab
from contextos.voice import prefs as voice_prefs
from contextos.voice.audio import EARS_RATE, OUT_RATE, AudioError, read_wav, resample
from contextos.voice.base import VoiceUnavailable
from contextos.voice.downloads import DownloadError
from contextos.voice.normalise import normalise, prepare, split_sentences
from contextos.voice.prefs import VoicePrefs
from contextos.voice.service import get_service

log = logging.getLogger("contextos.voice")
router = APIRouter(prefix="/voice", tags=["voice"])

MAX_UPLOAD = 10 * 1024 * 1024  # a 30-second clip at 48 kHz is under 3 MB


def _unavailable(e: Exception) -> HTTPException:
    return HTTPException(503, str(e))


# -- status and choices ------------------------------------------------------------------

@router.get("")
def voice_status(session: Session = Depends(get_session)) -> dict:
    return {"prefs": voice_prefs.load(session).model_dump(), **get_service().catalogue()}


@router.put("/prefs", response_model=VoicePrefs)
def put_prefs(body: VoicePrefs, session: Session = Depends(get_session)) -> VoicePrefs:
    service = get_service()
    try:
        service.voice(body.voice)
        service.ear(body.ears)
        if body.hindi_voice:
            service.voice(body.hindi_voice)
    except VoiceUnavailable as e:
        raise HTTPException(422, str(e)) from None
    before = voice_prefs.load(session)
    if (body.voice, body.hindi_voice, body.ears) != (before.voice, before.hindi_voice,
                                                     before.ears):
        service.setup.call_off()  # they chose something else while it downloads
    return _use(session, body)


def _use(session: Session, prefs: VoicePrefs) -> VoicePrefs:
    """Save the choice, load its models ahead of time, and tell the orb and open pages."""
    saved = voice_prefs.save(session, prefs)
    get_service().warm(saved)
    from contextos.talk.turns import voice_prefs_changed

    voice_prefs_changed(saved)
    live.publish({"type": "voice_prefs"})
    return saved


# -- speaking ----------------------------------------------------------------------------

class SayIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice: str | None = None  # a voice id; the chosen one when left out


@router.post("/say-text")
def say_text(body: SayIn, session: Session = Depends(get_session)) -> dict:
    """What the browser's own voice should say: the same normalised words a
    laptop or online voice would get."""
    p = voice_prefs.load(session)
    order = get_settings().date_order
    today = date.today()
    sentences = [normalise(s, today=today, date_order=order)
                 for s in split_sentences(prepare(body.text, p.pronunciations))]
    sentences = [s for s in sentences if s.strip(" .,!?")]
    return {"text": " ".join(sentences), "sentences": sentences}


@router.post("/speak")
def speak(body: SayIn, session: Session = Depends(get_session)) -> StreamingResponse:
    service = get_service()
    p = voice_prefs.load(session)
    try:
        plan = service.plan(body.text, p, body.voice)  # a problem is a 503 before any audio
    except VoiceUnavailable as e:
        raise _unavailable(e) from None

    def audio():
        try:
            yield from service.say(plan, p.speed)
        except VoiceUnavailable as e:
            log.warning("a voice stopped mid-reply: %s", e)

    return StreamingResponse(audio(), media_type="application/octet-stream",
                             headers={"X-Sample-Rate": str(OUT_RATE),
                                      "Cache-Control": "no-store"})


# -- listening ----------------------------------------------------------------------------

async def _body(request: Request) -> bytes:
    data = await request.body()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That recording is too long.")
    if not data:
        raise HTTPException(400, "No recording was sent.")
    return data


def _heard(t) -> dict:
    return {"text": t.text, "heard": t.extra.get("heard", t.text), "ears": t.ears,
            "ms": round(t.ms), "language": t.language, "confidence": t.confidence}


@router.post("/transcribe")
async def transcribe(request: Request, ears: str | None = None,
                     session: Session = Depends(get_session)) -> dict:
    try:
        pcm, rate = read_wav(await _body(request))
    except AudioError as e:
        raise HTTPException(400, str(e)) from None
    p = voice_prefs.load(session)
    words = hints.vocabulary(session)
    try:
        heard = await run_in_threadpool(get_service().transcribe, pcm, rate, p, ears_id=ears,
                                        vocabulary=words)
    except VoiceUnavailable as e:
        raise _unavailable(e) from None
    return _heard(heard)


def _local(ws: WebSocket) -> bool:
    """WebSockets skip the HTTP middleware: only this laptop's pages may connect."""
    return local_socket(ws.headers)


@router.websocket("/listen")
async def listen(ws: WebSocket) -> None:
    """The mic as it comes: {"type": "start", "rate": 16000, "ears": id?} first,
    then 16-bit mono PCM frames, then {"type": "stop"}. Kubo answers "speech"
    when you start talking and {"type": "text", ...} after each utterance."""
    if not _local(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    from contextos.voice.vad import Endpointer, default_scorer

    service = get_service()
    with Session(get_engine()) as session:
        p = voice_prefs.load(session)
        words = hints.vocabulary(session)
    try:
        start = await ws.receive_json()
    except (WebSocketDisconnect, ValueError):
        return
    ears_id = start.get("ears") or p.ears
    rate = int(start.get("rate") or EARS_RATE)
    try:
        ears = service.ear(ears_id)
        problem = "Chrome's recogniser runs in the browser." if ears.engine == "chrome" \
            else service.ears_problem(ears)
    except VoiceUnavailable as e:
        problem = str(e)
    if problem:
        await ws.send_json({"type": "error", "message": problem})
        await ws.close()
        return

    queue: asyncio.Queue = asyncio.Queue()
    started: list[float] = []
    endpointer = Endpointer(default_scorer(), threshold=p.vad_threshold,
                            silence_ms=p.vad_silence_ms, on_start=started.append)

    async def worker() -> None:
        while (utterance := await queue.get()) is not None:
            try:
                heard = await run_in_threadpool(service.transcribe, utterance.audio, EARS_RATE,
                                                p, ears_id=ears_id, vocabulary=words)
                await ws.send_json({"type": "text", **_heard(heard),
                                    "noticed_ms": round(utterance.noticed_ms - utterance.end_ms)})
            except VoiceUnavailable as e:
                await ws.send_json({"type": "error", "message": str(e)})
            except (WebSocketDisconnect, RuntimeError):
                return

    task = asyncio.create_task(worker())
    await ws.send_json({"type": "ready", "ears": ears_id})
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes"):
                pcm = msg["bytes"] if rate == EARS_RATE else resample(msg["bytes"], rate,
                                                                       EARS_RATE)
                was = len(started)
                for utterance in endpointer.feed(pcm):
                    await queue.put(utterance)
                if len(started) > was:
                    await ws.send_json({"type": "speech"})
            elif msg.get("text") and '"stop"' in msg["text"]:
                last = endpointer.flush()
                if last is not None:
                    await queue.put(last)
                await queue.put(None)
                await task
                await ws.send_json({"type": "done"})
                await ws.close()
                return
    except WebSocketDisconnect:
        pass
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


# -- model downloads ------------------------------------------------------------------------

class DownloadIn(BaseModel):
    # The student saw the name, size, source and licence, and pressed Download.
    agree: bool = False


def _model(model_id: str) -> None:
    try:
        get_service().downloads.info(model_id)
    except DownloadError as e:
        raise HTTPException(404, str(e)) from None


@router.get("/models")
def models() -> list[dict]:
    return get_service().catalogue()["models"]


@router.post("/models/{model_id}/download")
def download(model_id: str, body: DownloadIn) -> dict:
    _model(model_id)
    if not body.agree:
        raise HTTPException(400, "A model downloads only after you agree to it.")
    return get_service().downloads.start(model_id)


def _switch(choice: dict) -> None:
    """The set-up's models have all arrived (called from a download's thread)."""
    with Session(get_engine()) as session:
        _use(session, voice_prefs.load(session).model_copy(update=choice))


@router.post("/setup")
def set_up(body: DownloadIn) -> dict:
    """Kubo's natural voice and ears in one step: download what is missing, then switch."""
    if not body.agree:
        raise HTTPException(400, "The voices download only after you agree to them.")
    service = get_service()
    service.setup.start(_switch)
    return service.setup.status()


@router.post("/setup/pause")
def pause_set_up() -> dict:
    service = get_service()
    service.setup.pause()
    return service.setup.status()


@router.post("/models/{model_id}/cancel")
def cancel_download(model_id: str) -> dict:
    _model(model_id)
    return get_service().downloads.cancel(model_id)


@router.delete("/models/{model_id}", status_code=204)
def remove_model(model_id: str) -> None:
    _model(model_id)
    try:
        get_service().downloads.remove(model_id)
    except DownloadError as e:
        raise HTTPException(400, str(e)) from None


# -- the voice lab ------------------------------------------------------------------------------

class ClipIn(BaseModel):
    said: str | None = Field(None, max_length=300)
    meant: str | None = Field(None, max_length=300)
    language: str | None = Field(None, pattern="^(hinglish|english|hindi)$")
    noisy: bool | None = None
    chrome_text: str | None = Field(None, max_length=500)
    # When Chrome's final text arrived, in ms from the start of the recording.
    chrome_final_ms: float | None = Field(None, ge=0, le=120_000)


def _clip_out(c: VoiceClip) -> dict:
    return c.model_dump(mode="json")


def _names() -> dict[str, str]:
    service = get_service()
    return {**{v.id: v.name for v in service.voices.values()},
            **{e.id: e.name for e in service.ears.values()}}


def _where() -> dict[str, str]:
    service = get_service()
    return {**{v.id: v.where for v in service.voices.values()},
            **{e.id: e.where for e in service.ears.values()}}


@router.get("/lab")
def lab_state(session: Session = Depends(get_session)) -> dict:
    clips = session.exec(select(VoiceClip).order_by(col(VoiceClip.id))).all()
    table = lab.summary(session, hints.vocabulary(session), _names())
    ratings = session.exec(select(VoiceRating)).all()
    return {
        "clips": [_clip_out(c) for c in clips],
        "commands": lab.COMMANDS,
        "lines": lab.LINES,
        "ratings": [{"voice_id": r.voice_id, "kind": r.kind, "rating": r.rating}
                    for r in ratings],
        "table": table,
        "suggested": lab.suggest(table, _where()),
        "vad": lab.vad_results(get_settings()),
        "run": dict(lab.bakeoff.status),
        "heard": _heard_by_clip(session),
    }


def _heard_by_clip(session: Session) -> dict[int, dict[str, str]]:
    from contextos.models import VoiceResult

    out: dict[int, dict[str, str]] = {}
    for r in session.exec(select(VoiceResult).where(col(VoiceResult.kind) == "ears")).all():
        if r.clip_id is not None:
            out.setdefault(r.clip_id, {})[r.engine_id] = r.error and f"({r.error})" or r.text
    return out


@router.post("/lab/clips", status_code=201)
async def add_clip(request: Request, session: Session = Depends(get_session)) -> dict:
    data = await _body(request)
    try:
        clip = await run_in_threadpool(lab.save_clip, session, get_settings(), data)
    except AudioError as e:
        raise HTTPException(400, str(e)) from None
    except VoiceUnavailable as e:
        raise HTTPException(422, str(e)) from None
    return _clip_out(clip)


def _get_clip(session: Session, clip_id: int) -> VoiceClip:
    clip = session.get(VoiceClip, clip_id)
    if clip is None:
        raise HTTPException(404, "That recording is gone.")
    return clip


@router.patch("/lab/clips/{clip_id}")
def edit_clip(clip_id: int, body: ClipIn, session: Session = Depends(get_session)) -> dict:
    clip = _get_clip(session, clip_id)
    for field in ("said", "meant", "language", "noisy", "chrome_text"):
        value = getattr(body, field)
        if value is not None:
            setattr(clip, field, value.strip() if isinstance(value, str) else value)
    if body.chrome_final_ms is not None and clip.speech_end_ms is not None:
        clip.chrome_ms = max(0.0, body.chrome_final_ms - clip.speech_end_ms)
    session.add(clip)
    session.commit()
    session.refresh(clip)
    return _clip_out(clip)


@router.get("/lab/clips/{clip_id}/audio")
def clip_audio(clip_id: int, session: Session = Depends(get_session)) -> Response:
    _get_clip(session, clip_id)
    path = lab.clip_path(get_settings(), clip_id)
    if not path.is_file():
        raise HTTPException(404, "That recording's audio is gone.")
    return Response(path.read_bytes(), media_type="audio/wav",
                    headers={"Cache-Control": "no-store"})


@router.delete("/lab/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: int, session: Session = Depends(get_session)) -> None:
    lab.delete_clip(session, get_settings(), _get_clip(session, clip_id))


@router.delete("/lab/clips")
def delete_all_clips(session: Session = Depends(get_session)) -> dict:
    return {"deleted": lab.delete_all(session, get_settings())}


class RatingIn(BaseModel):
    voice_id: str
    kind: str = Field("english", pattern="^(english|hinglish)$")
    rating: int = Field(ge=1, le=5)


@router.post("/lab/ratings", status_code=204)
def rate(body: RatingIn, session: Session = Depends(get_session)) -> None:
    try:
        get_service().voice(body.voice_id)
    except VoiceUnavailable as e:
        raise HTTPException(422, str(e)) from None
    old = session.exec(select(VoiceRating).where(col(VoiceRating.voice_id) == body.voice_id,
                                                 col(VoiceRating.kind) == body.kind)).all()
    for r in old:  # one rating per voice and kind: the latest
        session.delete(r)
    session.add(VoiceRating(voice_id=body.voice_id, kind=body.kind, rating=body.rating))
    session.commit()


class RunIn(BaseModel):
    ears: list[str] = Field(default_factory=list)
    voices: list[str] = Field(default_factory=list)


@router.post("/lab/run")
def run(body: RunIn, session: Session = Depends(get_session)) -> dict:
    service = get_service()
    try:
        ears = [service.ear(e) for e in body.ears]
        voices = [service.voice(v) for v in body.voices]
    except VoiceUnavailable as e:
        raise HTTPException(422, str(e)) from None
    not_ready = [x.name for x in ears if x.engine == "chrome" or service.ears_problem(x)] + \
        [x.name for x in voices if x.engine == "browser" or service.voice_problem(x)]
    if not_ready:
        raise HTTPException(422, "Not ready to run here: " + ", ".join(not_ready))
    if not ears and not voices:
        raise HTTPException(400, "Tick at least one ears or voice to compare.")
    return lab.bakeoff.start(service=service, settings=get_settings(), engine=get_engine(),
                             prefs=voice_prefs.load(session), ears_ids=[e.id for e in ears],
                             voice_ids=[v.id for v in voices],
                             vocabulary=hints.vocabulary(session))


@router.post("/lab/run/stop")
def stop_run() -> dict:
    return lab.bakeoff.stop()


@router.get("/lab/report", response_class=PlainTextResponse)
def report(session: Session = Depends(get_session)) -> str:
    table = lab.summary(session, hints.vocabulary(session), _names())
    clips = len(session.exec(select(VoiceClip.id)).all())
    return lab.markdown(table, clips=clips, today=date.today().isoformat())
