"""The Organize page: scan, review the plan, approve, undo."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, func, select

from contextos.api.schemas import DocumentOut, documents_out
from contextos.config import get_settings
from contextos.db import get_session
from contextos.ingest import learning
from contextos.ingest.classify import normalise_semester
from contextos.ingest.jobs import scan_job
from contextos.ingest.mover import apply_plan, undo_batch
from contextos.ingest.pipeline import (
    AWAY,
    get_or_create_subject,
    look_again,
    replan,
)
from contextos.models import DocStatus, DocType, Document, MoveLog, utcnow
from contextos.tasks.service import drop_unanswered_question, ensure_assignment_task

router = APIRouter(prefix="/organize", tags=["organize"])


class ScanStatus(BaseModel):
    running: bool
    done: int
    total: int
    current: str
    doing: str = "read"
    started_at: datetime | None
    finished_at: datetime | None
    report: dict | None
    error: str | None
    pending: int


class Ids(BaseModel):
    document_ids: list[int]


class MoveResultOut(BaseModel):
    batch_id: str
    moved: list[int]
    failed: dict[int, str]


class Batch(BaseModel):
    batch_id: str
    count: int
    moved_at: datetime
    undone: bool


class EditedOut(DocumentOut):
    also: int = 0  # other files in the plan that Kubo sorted anew, having learned from it


class SorterOut(BaseModel):
    """What Kubo has learned to sort by, and whether it asks the AI about the rest."""

    learned: learning.Card | None  # None before the first scan
    ask_ai: bool
    ai: str | None  # the AI it would ask; None when it is off or not set up


class SorterEdit(BaseModel):
    ask_ai: bool


class DocumentEdit(BaseModel):
    subject: str | None = None  # a subject name; "" clears it; a new name creates it
    doc_type: DocType | None = None
    title: str | None = None
    semester: str | None = None  # "" clears it


def _pending(session: Session) -> int:
    return session.exec(
        select(func.count()).select_from(Document).where(Document.status == DocStatus.planned)
    ).one()


def _status(session: Session) -> ScanStatus:
    return ScanStatus(**scan_job.status(), pending=_pending(session))


@router.get("/status", response_model=ScanStatus)
def status(session: Session = Depends(get_session)) -> ScanStatus:
    return _status(session)


@router.post("/scan", response_model=ScanStatus)
def start_scan(wait: bool = False, session: Session = Depends(get_session)) -> ScanStatus:
    """Start a scan in the background (`wait=true` runs it inline - used by tests)."""
    scan_job.request(wait=wait)
    session.expire_all()
    return _status(session)


@router.get("/plan", response_model=list[DocumentOut])
def plan(status: DocStatus = DocStatus.planned,
         session: Session = Depends(get_session)) -> list[DocumentOut]:
    """The plan, or with status=skipped the files left where they are."""
    query = select(Document).where(Document.status == status)
    if status == DocStatus.skipped:  # not those of folders Kubo doesn't look in now
        query = query.where(func.coalesce(Document.reason, "") != AWAY)
    docs = session.exec(query.order_by(Document.updated_at.desc())).all()
    return documents_out(session, list(docs))


def _sorter(session: Session) -> SorterOut:
    provider, _ = get_settings().llm_in_use
    return SorterOut(learned=learning.load_card(session), ask_ai=learning.asks_ai(session),
                     ai=None if provider == "none" else provider)


@router.get("/sorter", response_model=SorterOut)
def sorter(session: Session = Depends(get_session)) -> SorterOut:
    return _sorter(session)


@router.put("/sorter", response_model=SorterOut)
def edit_sorter(edit: SorterEdit, session: Session = Depends(get_session)) -> SorterOut:
    learning.set_asks_ai(session, edit.ask_ai)
    return _sorter(session)


@router.patch("/documents/{doc_id}", response_model=EditedOut)
def edit_document(doc_id: int, edit: DocumentEdit,
                  session: Session = Depends(get_session)) -> EditedOut:
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "document not found")
    if doc.status == DocStatus.organized:
        raise HTTPException(409, "already organised - undo the move first")

    doc.status = DocStatus.planned  # saying what a file is brings it back
    if edit.subject is not None:
        doc.subject_id = get_or_create_subject(session, edit.subject).id \
            if edit.subject.strip() else None
    if edit.doc_type is not None and edit.doc_type != doc.doc_type:
        doc.doc_type = edit.doc_type
        if doc.doc_type == DocType.assignment:
            ensure_assignment_task(session, doc)
        else:
            drop_unanswered_question(session, doc)
    if edit.title is not None and edit.title.strip():
        doc.title = edit.title.strip()[:120]
    if edit.semester is not None:
        raw = edit.semester.strip()[:30]
        doc.semester = normalise_semester(raw) or raw or None
    doc.classified_by, doc.reason = "you", None
    doc.confidence = 1.0
    doc.updated_at = utcnow()
    replan(session, doc, get_settings().library_root)
    session.add(doc)
    session.commit()
    # What the student says about one file teaches Kubo about the ones like it.
    also, later = look_again(session, get_settings(), doc,
                             scanning=scan_job.status()["running"])
    if later:
        scan_job.request()
    session.refresh(doc)
    return EditedOut(**documents_out(session, [doc])[0].model_dump(), also=also)


@router.post("/apply", response_model=MoveResultOut)
def apply(ids: Ids, session: Session = Depends(get_session)) -> MoveResultOut:
    result = apply_plan(session, ids.document_ids, get_settings().library_root)
    return MoveResultOut(**result.__dict__)


def _with_status(session: Session, ids: Ids, status: DocStatus) -> list[Document]:
    return list(session.exec(select(Document).where(
        Document.id.in_(ids.document_ids), Document.status == status)).all())


@router.post("/skip")
def skip(ids: Ids, session: Session = Depends(get_session)) -> dict:
    docs = _with_status(session, ids, DocStatus.planned)
    for doc in docs:
        doc.status, doc.wanted, doc.updated_at = DocStatus.skipped, False, utcnow()
        session.add(doc)
    session.commit()
    return {"updated": len(docs)}


@router.post("/unskip")
def unskip(ids: Ids, session: Session = Depends(get_session)) -> dict:
    docs = _with_status(session, ids, DocStatus.skipped)
    for doc in docs:
        if doc.left_by_kubo:
            doc.wanted, doc.reason = True, None  # Kubo won't put it aside again
        doc.status, doc.updated_at = DocStatus.planned, utcnow()
        replan(session, doc, get_settings().library_root)
        session.add(doc)
    session.commit()
    return {"updated": len(docs)}


@router.get("/batches", response_model=list[Batch])
def batches(session: Session = Depends(get_session)) -> list[Batch]:
    rows = session.exec(
        select(MoveLog.batch_id, func.count(), func.min(MoveLog.moved_at),
               func.min(MoveLog.undone))
        .group_by(MoveLog.batch_id)
        .order_by(func.min(MoveLog.moved_at).desc())
        .limit(10)
    ).all()
    return [Batch(batch_id=b, count=c, moved_at=t, undone=bool(u)) for b, c, t, u in rows]


@router.post("/undo/{batch_id}", response_model=MoveResultOut)
def undo(batch_id: str, session: Session = Depends(get_session)) -> MoveResultOut:
    result = undo_batch(session, batch_id, get_settings().library_root)
    if not result.moved and not result.failed:
        raise HTTPException(404, "nothing to undo in that batch")
    return MoveResultOut(**result.__dict__)
