"""scan -> read -> sort -> plan, for every new file in the watched folders.

The output is a dry-run plan: each new file becomes a Document with status
`planned` and a `planned_path`. Nothing on disk changes until the user
approves the plan (mover.apply_plan).

A scan decides in three rounds, so the AI is asked about as little as possible:
1. each file is read. One that says its subject and semester itself (by a course code,
   its name, its folder) is decided at once, and teaches Kubo its words. A syllabus is
   read first, for its codes;
2. the others are sorted by their words, and by the files around them and other versions
   of them, once every file has been read. Each one settled can settle another;
3. only what is still unclear is asked, if the AI is on. Its answer for one file can
   settle the others in the same folder.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from pathlib import Path

from sqlmodel import Session, func, select

from contextos.config import Settings
from contextos.ingest import learning
from contextos.ingest.classify import Classification, ask_ai, classify_rules, worth_asking
from contextos.ingest.extract import Extracted, extract
from contextos.ingest.kinds import classify_type
from contextos.ingest.learning import Folders, Versions, subject_refs
from contextos.ingest.planner import avoid_collision, target_path
from contextos.ingest.scanner import FoundFile, sha256_file, walk
from contextos.ingest.sorter import SURE, Topic
from contextos.llm import LLMProvider
from contextos.models import (
    Course,
    DocStatus,
    DocType,
    Document,
    DocWords,
    Subject,
    Task,
    TaskSource,
    TaskStatus,
    utcnow,
)
from contextos.tasks.service import (
    drop_unanswered_question,
    ensure_assignment_task,
    wants_a_date,
)

log = logging.getLogger(__name__)

PALETTE = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#a855f7", "#14b8a6",
           "#f97316", "#84cc16", "#ec4899"]

# Raise this when the sorter gets better: files still waiting in the plan are looked at again.
SORTER_VERSION = 1

# How often the undecided files are looked at again, with what the others settled.
ROUNDS = 3
LOOK_AGAIN_MOST = 60  # files looked at again while the student waits: under a second
AWAY = "its folder isn't one Kubo looks in now"

# (done, total, file name, what it is doing: "read" or "ai")
Progress = Callable[[int, int, str, str], None]
_COPY_MARK = re.compile(r"\(\d+\)|\bcopy\b", re.I)
_SYLLABUS = re.compile(r"syll|curriculum|scheme", re.I)


def _copy_rank(f: FoundFile) -> tuple[int, int, str]:
    """Sort key putting originals first: "a(2).pdf" before its copy "a(2) (1).pdf"."""
    return (len(_COPY_MARK.findall(f.path.stem)), len(f.path.name), str(f.path))


@dataclass
class ScanReport:
    found: int = 0
    new: int = 0
    unchanged: int = 0
    duplicates: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    used_llm: int = 0
    llm_errors: int = 0
    deadlines: int = 0
    left: int = 0  # nothing in them says college work: left where they are
    again: int = 0  # already in the plan, looked at again with what Kubo knows now
    courses: int = 0  # read in a syllabus


def same_file(f: FoundFile, doc: Document) -> bool:
    return doc.size_bytes == f.size and doc.mtime == f.mtime


def get_or_create_subject(session: Session, name: str, semester: str | None = None, *,
                          code: str | None = None, aliases: list[str] | None = None) -> Subject:
    key = name.strip().lower()
    for s in session.exec(select(Subject)).all():
        if s.name.lower() == key or (s.code and s.code.lower() == key) or \
                key in (a.lower() for a in s.aliases or ()):
            return s
    count = session.exec(select(func.count()).select_from(Subject)).one()
    subject = Subject(name=name.strip()[:60], semester=semester, code=code, aliases=aliases or [],
                      color=PALETTE[count % len(PALETTE)])
    session.add(subject)
    session.flush()
    return subject


def _learn_semester(session: Session, subject: Subject, semester: str, library_root: Path,
                    taken: set[Path]) -> None:
    """A subject with no semester takes the first one a file states, and files already
    planned for it without a semester follow - so they do not land in "General"."""
    subject.semester = semester
    session.add(subject)
    stragglers = session.exec(select(Document).where(
        Document.subject_id == subject.id, Document.semester == None,  # noqa: E711
        Document.status == DocStatus.planned)).all()
    for doc in stragglers:
        if doc.planned_path:
            taken.discard(Path(doc.planned_path))
        doc.semester = semester
        replan(session, doc, library_root, taken)
        session.add(doc)


def planned_paths(session: Session, exclude_id: int | None = None) -> set[Path]:
    rows = session.exec(
        select(Document.id, Document.planned_path).where(Document.status == DocStatus.planned)
    ).all()
    return {Path(p) for i, p in rows if p and i != exclude_id}


def replan(session: Session, doc: Document, library_root: Path,
           taken: set[Path] | None = None) -> None:
    """(Re)compute doc.planned_path from its current subject/type/title/semester."""
    subject = session.get(Subject, doc.subject_id) if doc.subject_id else None
    path = target_path(
        library_root,
        semester=doc.semester,
        subject=subject.name if subject else None,
        doc_type=doc.doc_type,
        title=doc.title,
        suffix=Path(doc.filename).suffix,
        fallback_title=Path(doc.filename).stem,
    )
    if taken is None:
        taken = planned_paths(session, exclude_id=doc.id)
    final = avoid_collision(path, taken)
    taken.add(final)
    doc.planned_path = str(final)


def _open(doc: Document) -> bool:
    """Not settled: in the plan or left alone, by Kubo's own judgement."""
    return ((doc.status == DocStatus.planned or doc.left_by_kubo)
            and doc.classified_by not in (None, "you"))


def _stale(doc: Document) -> bool:
    """Looked at by an older sorter than this one."""
    return _open(doc) and doc.sorter < SORTER_VERSION


@dataclass(eq=False)
class _Look:
    """A file as it was read, kept until it is decided."""

    found: FoundFile
    sha: str
    extracted: Extracted
    words: dict[str, int]
    reuse: Document | None = None  # the row it already has
    again: bool = False  # read before: only what is known about it can change
    codes: list[str] = field(default_factory=list)  # courses a syllabus describes
    courses: list[Course] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.found.path.name


class _Scan:
    """One scan's state: what Kubo knows, and what it has found so far."""

    def __init__(self, session: Session, settings: Settings, today: date):
        self.session, self.settings, self.today = session, settings, today
        self.report = ScanReport()
        self.taken = planned_paths(session)
        self.folders = Folders.load(session, settings.watch_dirs)
        self.versions = Versions.load(session)
        self.reading: dict[str, Path] = {}  # content -> the file waiting to be decided
        self.made: set[int] = set()  # subjects this scan created
        self.refresh()

    def refresh(self) -> None:
        self.subjects = subject_refs(self.session)
        self.known = learning.knowledge(self.session)

    # -- reading --

    def read(self, f: FoundFile, reuse: Document | None) -> _Look | None:
        """The file's text and words, or None when there is nothing to decide about it."""
        if reuse is not None and _stale(reuse) and same_file(f, reuse):
            look = self.recall(reuse)
            if look is not None:
                return look
        sha = sha256_file(f.path)
        if sha in self.reading:
            self.report.duplicates.append({"path": str(f.path), "same_as": str(self.reading[sha])})
            return None
        same = self.session.exec(select(Document).where(Document.sha256 == sha)).first()
        again = same is not None and same.current_path == str(f.path) and _stale(same)
        if same is not None and not again:
            self._seen_before(f, same)
            return None

        extracted = extract(f.path)
        look = _Look(f, sha, extracted, learning.words_of(f.path.name, extracted.text),
                     reuse=same or reuse, again=again)
        doc_type, sure = classify_type(f.path.name, extracted.text,
                                       self.folders.place(f.path).folders)
        if doc_type == DocType.syllabus and sure >= 0.5:
            look.codes, look.courses = learning.learn_syllabus(self.session, f.path)
            if look.courses:
                self.report.courses += len(look.courses)
                self.refresh()
        return look

    def recall(self, doc: Document) -> _Look | None:
        """A file still in the plan, as it was read before."""
        path = Path(doc.current_path)
        read = learning.recall(self.session, doc) if path.exists() else None
        if read is None:
            return None
        return _Look(FoundFile(path, doc.size_bytes, doc.mtime), doc.sha256, *read, reuse=doc,
                     again=True)

    def unsure_before(self, seen: set[int]) -> list[_Look]:
        """The files earlier scans weren't sure of: a syllabus read today may settle them."""
        rows = self.session.exec(select(Document).where(
            Document.confidence < SURE, Document.classified_by == "rules",
            Document.status.in_([DocStatus.planned, DocStatus.skipped]))).all()
        looks = (self.recall(doc) for doc in rows if doc.id not in seen and _open(doc))
        return [look for look in looks if look is not None]

    def _seen_before(self, f: FoundFile, same: Document) -> None:
        if same.current_path == str(f.path):
            # Touched but unchanged: just remember the new mtime.
            same.size_bytes, same.mtime = f.size, f.mtime
            self.report.unchanged += 1
        elif Path(same.current_path).exists():
            self.report.duplicates.append({"path": str(f.path), "same_as": same.current_path})
            return
        else:
            # Moved outside ContextOS: follow it, keep what we knew about it.
            same.current_path = str(f.path)
            same.size_bytes, same.mtime = f.size, f.mtime
            if same.status == DocStatus.organized:
                same.status = DocStatus.planned
                replan(self.session, same, self.settings.library_root, self.taken)
        self.session.add(same)
        self.session.commit()

    # -- deciding --

    def sort(self, look: _Look) -> Classification:
        place = replace(self.folders.place(look.found.path), twin=self.versions.of(look.name))
        return classify_rules(
            look.name, look.extracted, self.subjects, today=self.today,
            date_order=self.settings.date_order, knowledge=self.known, place=place,
            words=look.words, courses_inside=look.codes)

    def second_look(self) -> None:
        """Everything has been read. A subject this scan created can turn out to be taught
        in several semesters: Mathematics took Sem 1 from its first file."""
        self.refresh()
        for subject in self.session.exec(select(Subject).where(Subject.id.in_(self.made))).all():
            if self._several(self.known.by_id.get(subject.id)):
                subject.semester = None
                self.session.add(subject)
        self.session.commit()
        self.refresh()

    @staticmethod
    def _several(topic: Topic | None) -> bool:
        return topic is not None and len(topic.semesters()) > 1

    def should_ask(self, look: _Look, result: Classification) -> bool:
        """The AI is asked once about a file, not again each time Kubo looks at it."""
        asked = look.reuse is not None and look.again \
            and look.reuse.classified_by not in (None, "rules", "you")
        return not asked and worth_asking(result, look.name, look.extracted)

    def ask(self, look: _Look, result: Classification, llm: LLMProvider) -> Classification:
        return ask_ai(look.name, look.extracted, result, self.known, llm=llm, today=self.today,
                      date_order=self.settings.date_order,
                      snippet_chars=self.settings.llm_snippet_chars)

    def settle(self, waiting: list[_Look], llm: LLMProvider | None, progress: Progress) -> None:
        """Decide the files that don't say their subject themselves: each one that becomes
        sure may settle another, so they are gone through a few times. Then the AI."""
        for _ in range(ROUNDS):
            unsure: list[_Look] = []
            for look in waiting:
                try:
                    result = self.sort(look)
                    if result.private or result.confidence >= SURE:
                        self.save(look, result)
                    else:
                        unsure.append(look)
                except Exception as e:
                    self.failed(look.found.path, e)
            settled, waiting = len(waiting) - len(unsure), unsure
            if not settled or not waiting:
                break
        for i, look in enumerate(waiting):
            try:
                result = self.sort(look)  # an answer about its neighbour may have settled it
                if llm is not None and self.should_ask(look, result):
                    progress(i, len(waiting), look.name, "ai")
                    result = self.ask(look, result, llm)
                self.save(look, result)
            except Exception as e:
                self.failed(look.found.path, e)

    def back(self, doc: Document) -> None:
        """Its folder is in the list again: into the plan, and looked at again."""
        doc.status, doc.reason = DocStatus.planned, None
        if doc.classified_by not in (None, "you"):
            doc.sorter = 0
        replan(self.session, doc, self.settings.library_root, self.taken)
        self.session.add(doc)

    # -- writing it down --

    @staticmethod
    def _leaves(look: _Look, result: Classification) -> str | None:
        """Why the file stays where it is, unless the student said to take it."""
        return None if look.reuse is not None and look.reuse.wanted else result.left

    def _nothing_new(self, look: _Look, result: Classification) -> bool:
        """A second look that changes nothing worth telling."""
        doc, leave = look.reuse, self._leaves(look, result)
        if bool(leave) != doc.left_by_kubo:
            return False
        if result.confidence < SURE and doc.classified_by not in (None, "rules"):
            return True  # the AI's answer from before is still the best
        if doc.sorter < SORTER_VERSION:
            return False  # sorted by an older Kubo: write it all down again
        topic = result.topic if result.subject else None
        if result.subject and (topic is None or topic.subject_id is None):
            return False  # a subject that isn't one of the student's yet
        return ((topic.subject_id if topic else None) == doc.subject_id
                and result.doc_type == doc.doc_type
                and (result.confidence >= SURE) == (doc.confidence >= SURE))

    def _subject(self, result: Classification) -> Subject | None:
        if not result.subject:
            return None
        topic = result.topic
        # Mathematics is taught in several semesters: each file says which, not the subject.
        several = self._several(topic)
        if topic is not None and topic.subject_id is not None:
            subject = self.session.get(Subject, topic.subject_id)
        else:
            semester = None if several else \
                (topic.semester_of() if topic else None) or result.semester
            subject = get_or_create_subject(
                self.session, result.subject, semester,
                code=next(iter(topic.codes), None) if topic else None,
                aliases=topic.short_names() if topic else None)
            self.made.add(subject.id)
            if topic is not None:
                self.known.adopt(topic, subject.id, subject.semester)
                self.subjects = subject_refs(self.session)
            else:
                self.refresh()
        if subject.semester is None and result.semester and not several:
            _learn_semester(self.session, subject, result.semester, self.settings.library_root,
                            self.taken)
        return subject

    def save(self, look: _Look, result: Classification) -> None:
        session, f = self.session, look.found
        if look.again and self._nothing_new(look, result):
            look.reuse.sorter = SORTER_VERSION
            session.add(look.reuse)
            session.commit()
            return
        leave = self._leaves(look, result)
        by_ai = result.classified_by != "rules"
        self.report.used_llm += by_ai
        self.report.llm_errors += bool(result.llm_error)
        self.report.left += bool(leave)

        subject = None if leave else self._subject(result)
        doc = look.reuse or Document(sha256=look.sha, original_path=str(f.path),
                                     current_path=str(f.path), filename=f.path.name)
        if look.again and doc.planned_path:
            self.taken.discard(Path(doc.planned_path))
        doc.sha256 = look.sha
        doc.size_bytes, doc.mtime = f.size, f.mtime
        doc.doc_type = result.doc_type
        doc.subject_id = subject.id if subject else None
        doc.title = result.title
        doc.semester = result.semester or (subject.semester if subject else None)
        sure = result.confidence >= SURE
        doc.confidence = result.confidence
        doc.classified_by = result.classified_by
        doc.reason = leave or result.reason
        doc.solved = result.solved
        doc.extraction = look.extracted.method
        # Nothing is kept of a file that looks private, only that it was left alone.
        doc.text_snippet = "" if result.private else look.extracted.text[:500]
        doc.error = look.extracted.error or result.llm_error
        doc.status = DocStatus.skipped if leave else DocStatus.planned
        doc.sorter = SORTER_VERSION
        doc.updated_at = utcnow()
        session.add(doc)
        session.flush()
        if leave:
            doc.planned_path = None
        else:
            replan(session, doc, self.settings.library_root, self.taken)
        learning.keep_words(session, doc, {} if result.private else look.words, result.direct,
                            None if result.private else look.extracted)
        for course in look.courses:
            course.document_id = doc.id
            session.add(course)
        self._suggest_tasks(doc, result, again=look.again)
        session.commit()
        if subject is not None and (result.direct or by_ai):
            self.folders.add(f.path, subject.id)
        if subject is not None and sure:
            self.versions.add(f.path.name, subject.id, doc.doc_type)
        if look.again:
            self.report.again += 1
        else:
            self.report.new += 1

    def _suggest_tasks(self, doc: Document, result: Classification, *, again: bool) -> None:
        if again and not wants_a_date(doc):
            drop_unanswered_question(self.session, doc)
        # Deadlines are only suggestions - the user accepts them in Tasks.
        for d in result.deadlines:
            due_at = datetime.combine(d.due, time(23, 59))
            exists = self.session.exec(select(Task).where(
                Task.source_document_id == doc.id, Task.due_at == due_at)).first()
            if exists:
                continue
            self.session.add(Task(
                title=d.title, notes=d.line, subject_id=doc.subject_id, due_at=due_at,
                source=TaskSource.extracted, source_document_id=doc.id,
                status=TaskStatus.suggested,
            ))
            self.report.deadlines += 1
        # An assignment with no deadline in it becomes a question: "when is this due?"
        ensure_assignment_task(self.session, doc)

    def failed(self, path: Path, error: Exception) -> None:
        """One bad file must not stop the scan."""
        if not isinstance(error, OSError):
            log.error("failed to process %s", path, exc_info=error)
        self.session.rollback()
        self.report.errors.append({"path": str(path), "error": str(error)[:300]})


def scan(
    session: Session,
    settings: Settings,
    llm: LLMProvider | None,
    *,
    today: date | None = None,
    progress: Progress | None = None,
) -> ScanReport:
    progress = progress or (lambda done, total, current, doing: None)
    run = _Scan(session, settings, today or date.today())
    report = run.report

    files = list(walk(settings.watch_dirs, exclude=[settings.library_root],
                      max_depth=settings.scan_max_depth))
    report.found = len(files)

    # Originals before their copies, so "notes.pdf" is kept and "notes (1).pdf" is the
    # duplicate; and a syllabus before everything, for the codes in it.
    files.sort(key=lambda f: (not _SYLLABUS.search(f"{f.path.parent.name}/{f.path.stem}"),
                              _copy_rank(f)))
    by_path = {d.current_path: d for d in session.exec(select(Document)).all()}
    todo = []
    for f in files:
        known = by_path.get(str(f.path))
        if known and known.reason == AWAY:
            run.back(known)
        if known and same_file(f, known) and not _stale(known):
            report.unchanged += 1
        else:
            todo.append(f)

    waiting: list[_Look] = []
    seen: set[int] = {d.id for f in todo if (d := by_path.get(str(f.path)))}
    for i, f in enumerate(todo):
        progress(i, len(todo), f.path.name, "read")
        try:
            # A file at a known path whose content changed is re-read in place.
            look = run.read(f, by_path.get(str(f.path)))
            if look is None:
                continue
            result = run.sort(look)
            if result.private or (result.direct and result.dated):
                run.save(look, result)
            else:
                waiting.append(look)
                run.reading[look.sha] = f.path
        except Exception as e:
            run.failed(f.path, e)

    if report.courses or run.made:
        waiting += run.unsure_before(seen)
    if waiting:
        run.second_look()
    run.settle(waiting, llm, progress)

    if report.new or report.again:
        run.refresh()
        learning.save_card(session, run.known)
    learning.forget_read(session)
    progress(len(todo), len(todo), "", "read")
    return report


def look_again(session: Session, settings: Settings, near: Document, *,
               scanning: bool = False) -> tuple[int, bool]:
    """The student set `near` themself. What that teaches may settle other files in the
    plan: those Kubo wasn't sure of, and those in the same folder that don't say their
    subject. They are sorted again at once, without the AI. When there are many, or a scan
    is running (it has its own idea of the plan), they are left for the next scan.
    Returns how many changed, and whether that scan is needed."""
    folder = Path(near.original_path).parent
    rows = session.exec(
        select(Document, DocWords.direct)
        .join(DocWords, DocWords.document_id == Document.id, isouter=True)
        .where(Document.status == DocStatus.planned, Document.id != near.id)).all()
    may = [doc for doc, direct in rows if _open(doc) and not direct
           and (doc.confidence < SURE or Path(doc.original_path).is_relative_to(folder))]
    if not may:
        return 0, False
    if scanning or len(may) > LOOK_AGAIN_MOST:
        for doc in may:
            doc.sorter = 0
            session.add(doc)
        session.commit()
        return 0, True
    run = _Scan(session, settings, date.today())
    looks = [look for doc in may if (look := run.recall(doc)) is not None]
    run.settle(looks, None, lambda *_: None)
    return run.report.again, False


def leave_unwatched(session: Session, settings: Settings) -> int:
    """The list of folders changed: files from a folder that isn't in it any more leave the
    plan. They come back, as they were, if the folder does."""
    roots = [r.resolve() for r in settings.watch_dirs]
    n = 0
    for doc in session.exec(select(Document).where(
            Document.status.in_([DocStatus.planned, DocStatus.skipped]))).all():
        if doc.status == DocStatus.skipped and (not doc.left_by_kubo or doc.reason == AWAY):
            continue
        if not any(Path(doc.current_path).is_relative_to(r) for r in roots):
            doc.status, doc.reason = DocStatus.skipped, AWAY
            session.add(doc)
            n += 1
    session.commit()
    return n
