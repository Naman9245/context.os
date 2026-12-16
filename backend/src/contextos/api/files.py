"""The Files page: the organised library, a page at a time, and opening a file.

A library can hold ten thousand files, so the list is paged and searched
here, not in the browser. Order: semester (Sem 2 before Sem 10), subject,
title. `groups` counts every semester and subject in the filtered list, so
the page can show "12 files" before it has loaded all twelve.

One narrow query fetches the sort fields of every matching file; Python
orders them (naturally: Sem 2 before Sem 10), counts the groups and picks the
page, and only the page's documents are loaded in full. A deep page then
costs the same as the first.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import or_
from sqlmodel import Session, select

from contextos.agent.actions import ActionNotAllowed, LaunchFailed, open_path
from contextos.api.schemas import DocumentOut, documents_out
from contextos.config import get_settings
from contextos.db import get_session
from contextos.models import DocStatus, DocType, Document, Subject

router = APIRouter(prefix="/files", tags=["files"])

UNSORTED = "Unsorted"  # the subject filter for files without a subject


class FileGroup(BaseModel):
    semester: str | None
    subject: str | None
    subject_color: str | None
    count: int


class FilePage(BaseModel):
    items: list[DocumentOut]
    total: int
    offset: int
    limit: int
    groups: list[FileGroup]


_NUMBER = re.compile(r"\d+")


def _order(row) -> tuple:
    """Semester (by its number: Sem 10 after Sem 9; none last), subject (none last), title."""
    doc_id, semester, subject, _color, title, filename = row
    number = _NUMBER.search(semester) if semester else None
    return (semester is None, int(number.group()) if number else 10**9, (semester or "").lower(),
            subject is None, (subject or "").lower(), (title or filename).lower(), doc_id)


def _like(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _filters(q: str, subject: str, doc_type: DocType | None) -> list:
    conditions = [Document.status == DocStatus.organized]
    if subject == UNSORTED:
        conditions.append(Document.subject_id.is_(None))
    elif subject:
        conditions.append(Subject.name == subject)
    if doc_type is not None:
        conditions.append(Document.doc_type == doc_type)
    if q:
        # SQLite's LIKE already ignores case (for A-Z, as lower() would), and it can
        # read the titles and names straight from the listing index.
        like = _like(q)
        conditions.append(or_(Document.title.like(like, escape="\\"),
                              Document.filename.like(like, escape="\\"),
                              Subject.name.like(like, escape="\\")))
    return conditions


@router.get("", response_model=FilePage)
def list_files(q: str = Query("", max_length=200), subject: str = Query("", max_length=200),
               doc_type: DocType | None = None, offset: int = Query(0, ge=0),
               limit: int = Query(100, ge=0, le=500),
               session: Session = Depends(get_session)) -> FilePage:
    """Organised files matching the search, `limit` at a time (0: counts only)."""
    conditions = _filters(q.strip(), subject.strip(), doc_type)
    rows = sorted(session.exec(
        select(Document.id, Document.semester, Subject.name, Subject.color, Document.title,
               Document.filename)
        .outerjoin(Subject, Document.subject_id == Subject.id).where(*conditions)
    ).all(), key=_order)

    groups: list[FileGroup] = []
    for _id, semester, name, color, _title, _filename in rows:
        last = groups[-1] if groups else None
        if last and last.semester == semester and last.subject == name:
            last.count += 1
        else:
            groups.append(FileGroup(semester=semester, subject=name, subject_color=color,
                                    count=1))

    ids = [row[0] for row in rows[offset:offset + limit]]
    found = {}
    if ids:
        found = {d.id: d for d in session.exec(select(Document).where(Document.id.in_(ids)))}
    return FilePage(items=documents_out(session, [found[i] for i in ids]), total=len(rows),
                    offset=offset, limit=limit, groups=groups)


@router.post("/{doc_id}/open", status_code=204)
def open_file(doc_id: int, session: Session = Depends(get_session)) -> None:
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    settings = get_settings()
    try:
        open_path(Path(doc.current_path), [settings.library_root, *settings.watch_dirs])
    except ActionNotAllowed as e:
        raise HTTPException(403, str(e)) from e
    except LaunchFailed as e:
        raise HTTPException(502, f"couldn't open the file: {e}") from e
    except FileNotFoundError as e:
        raise HTTPException(404, "the file is no longer there") from e
