"""The folders Kubo looks in: see them, choose them, find the study folders."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import Session

from contextos.config import get_settings
from contextos.db import get_session
from contextos.ingest import folders, learning
from contextos.ingest.jobs import scan_job
from contextos.ingest.pipeline import leave_unwatched
from contextos.ingest.watcher import restart_watcher

router = APIRouter(prefix="/folders", tags=["folders"])


class FolderOut(BaseModel):
    path: str
    name: str
    files: int = 0
    watched: bool = False
    missing: bool = False  # it was chosen, and isn't there now


class FoldersOut(BaseModel):
    folders: list[FolderOut]
    chosen: bool  # the student has chosen them; False: still WATCH_DIRS
    library: str
    count_to: int = folders.COUNT_TO  # a count this high means "or more"


class Choice(BaseModel):
    folders: list[str] = Field(max_length=200)


def _now(session: Session) -> FoldersOut:
    settings = get_settings()
    out = []
    for f in settings.watch_dirs:
        there = f.is_dir()
        out.append(FolderOut(
            path=str(f), name=f.name or str(f), watched=True, missing=not there,
            files=folders.count_files(f, settings.library_root, settings.scan_max_depth)
            if there else 0))
    return FoldersOut(folders=out, chosen=folders.saved(session) is not None,
                      library=str(settings.library_root))


@router.get("", response_model=FoldersOut)
def list_folders(session: Session = Depends(get_session)) -> FoldersOut:
    return _now(session)


@router.get("/suggestions", response_model=list[FolderOut])
def suggest(session: Session = Depends(get_session)) -> list[FolderOut]:
    found = folders.suggestions(get_settings(), learning.knowledge(session))
    return [FolderOut(**f.__dict__) for f in found]


@router.get("/inside", response_model=list[FolderOut])
def inside(path: str | None = Query(None, max_length=1000)) -> list[FolderOut]:
    try:
        return [FolderOut(**f.__dict__) for f in folders.inside(path, get_settings())]
    except folders.FolderProblem as e:
        raise HTTPException(404, str(e)) from e


@router.put("", response_model=FoldersOut)
def choose(body: Choice, request: Request, session: Session = Depends(get_session),
           ) -> FoldersOut:
    """Choose the whole list. New folders are scanned at once: a plan, nothing moves."""
    settings = get_settings()
    before = set(settings.watch_dirs)
    try:
        chosen = folders.choose(session, settings, body.folders)
    except folders.FolderProblem as e:
        raise HTTPException(422, str(e)) from e
    restart_watcher(request.app, settings)
    leave_unwatched(session, settings)
    if set(chosen) - before:
        scan_job.request()
    return _now(session)
