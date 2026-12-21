"""Database tables.

One SQLite file holds everything. Paths are stored as strings; the
filesystem is the source of truth for file contents, the database only
remembers what ContextOS knows *about* each file.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import NaiveDatetime
from sqlalchemy import JSON, Column, Index
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class DocType(StrEnum):
    notes = "notes"
    slides = "slides"
    assignment = "assignment"
    question_paper = "question_paper"
    lab = "lab"
    project = "project"  # a mini or major project: its report, its screenshots
    syllabus = "syllabus"
    notice = "notice"
    research = "research"  # a published paper, not a question paper
    other = "other"


class DocStatus(StrEnum):
    new = "new"  # scanned, not yet classified
    planned = "planned"  # classified, has a proposed destination
    organized = "organized"  # moved into the library
    skipped = "skipped"  # stays where it is: the user, or Kubo (left_by_kubo), left it


class TaskSource(StrEnum):
    manual = "manual"
    chat = "chat"
    extracted = "extracted"


class TaskStatus(StrEnum):
    # Found in a document and waiting for the user: either a deadline to confirm,
    # or (due_at empty) an assignment Kubo could not find a deadline for.
    suggested = "suggested"
    todo = "todo"
    done = "done"
    # The user said "not a deadline" - kept so a rescan does not suggest it again.
    dismissed = "dismissed"


class ActivityKind(StrEnum):
    task_done = "task_done"
    session = "session"
    files_organized = "files_organized"


class Subject(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    code: str | None = None
    # Other names the subject shows up under in filenames, e.g. ["DBMS", "BCS403"].
    aliases: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    semester: str | None = None
    color: str | None = None


class Document(SQLModel, table=True):
    # The Files list reads this index instead of the table: with ten thousand files
    # that halves the time (F0.9). It also serves lookups by status.
    __table_args__ = (
        Index("ix_document_listing", "status", "semester", "subject_id", "title", "filename"),
    )

    id: int | None = Field(default=None, primary_key=True)
    sha256: str = Field(index=True, unique=True)
    original_path: str
    current_path: str = Field(index=True)
    filename: str
    # Size + mtime let a rescan skip re-hashing files it has already seen.
    size_bytes: int = 0
    mtime: float = 0.0
    doc_type: DocType = DocType.other
    subject_id: int | None = Field(default=None, foreign_key="subject.id", index=True)
    title: str | None = None
    semester: str | None = None
    confidence: float = 0.0
    # How the text was read: pdf | ocr | ocr_unavailable | docx | pptx | image | none
    extraction: str | None = None
    # Who decided subject/type: "rules" (Kubo's own sorter), the LLM provider's name, or "you".
    classified_by: str | None = None
    # Why it is sorted there, or left where it is: "the code BCS403 in its name".
    reason: str | None = None
    solved: bool = False  # an answered assignment: Kubo doesn't ask when it is due
    # Kubo had left it alone and the student brought it back: it stays in the plan.
    wanted: bool = False
    # Which version of the sorter looked at it last. An older or stale one (0) is looked
    # at again by the next scan while the file still waits in the plan.
    sorter: int = 0
    text_snippet: str = ""
    planned_path: str | None = None
    error: str | None = None
    status: DocStatus = DocStatus.new
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    @property
    def left_by_kubo(self) -> bool:
        """Kubo left it where it is. It gives such a file no place in the library; one the
        student left keeps the place it was offered."""
        return self.status == DocStatus.skipped and self.planned_path is None


class DocWords(SQLModel, table=True):
    """The words of one file, so Kubo can learn what each subject's files are about.

    Kept apart from Document, which the scans read whole.
    """

    document_id: int = Field(primary_key=True, foreign_key="document.id")
    # The file says its subject itself (a code, its name): sure enough to learn from.
    direct: bool = False
    words: dict[str, int] = Field(default_factory=dict, sa_column=Column(JSON))
    # What was read of it, while it waits in the plan: when Kubo learns something new it
    # looks at the file again without reading it again. Emptied once the file is moved.
    kept: dict | None = Field(default=None, sa_column=Column(JSON))


class Course(SQLModel, table=True):
    """A course found in one of the student's syllabus files: "BCS303" is Operating
    Systems, taught in Sem 3. It only becomes a Subject once a file belongs to it."""

    code: str = Field(primary_key=True)
    name: str
    semester: str | None = None
    words: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    document_id: int | None = Field(default=None, foreign_key="document.id")


class MoveLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    batch_id: str = Field(index=True)
    document_id: int = Field(foreign_key="document.id")
    from_path: str
    to_path: str
    moved_at: datetime = Field(default_factory=utcnow)
    undone: bool = False


class Task(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    notes: str | None = None
    subject_id: int | None = Field(default=None, foreign_key="subject.id")
    # Local wall-clock time, not UTC: a deadline is "23:59 on the 12th" wherever you are.
    # Every other timestamp in this file is a UTC instant.
    due_at: NaiveDatetime | None = Field(default=None, index=True)
    source: TaskSource = TaskSource.manual
    source_document_id: int | None = Field(default=None, foreign_key="document.id", index=True)
    status: TaskStatus = Field(default=TaskStatus.todo, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    completed_at: datetime | None = None
    # Reminder offsets (days before due) already sent, so each fires once.
    reminded_days: list[int] | None = Field(default=None, sa_column=Column(JSON))


class TaskStep(SQLModel, table=True):
    """One line of an assignment's to-do list."""

    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    text: str
    done: bool = False
    position: int = 0
    # Who wrote it: "you", "rules", or the LLM provider's name.
    written_by: str = "you"


class StudySession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    subject_id: int | None = Field(default=None, foreign_key="subject.id")
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    minutes: float = 0.0


class ActivityEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    kind: ActivityKind
    ref_id: int | None = None
    count: int = 1
    at: datetime = Field(default_factory=utcnow, index=True)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str


class ChatMessage(SQLModel, table=True):
    """One message in the conversation with Kubo."""

    id: int | None = Field(default=None, primary_key=True)
    role: str  # "user" | "kubo"
    text: str
    # Kubo's extras: actions taken, task/file ids to show as cards, suggestions.
    payload: dict | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Event(SQLModel, table=True):
    """One thing the student asked Kubo, and how it went: the event log.

    Kubo learns from these later (F5). They never leave the laptop, are kept
    EVENT_LOG_DAYS days and at most EVENT_LOG_MAX_ROWS rows, and Settings can
    export or delete them all.
    """

    id: int | None = Field(default=None, primary_key=True)
    at: datetime = Field(default_factory=utcnow, index=True)
    source: str = "typed"  # typed | voice | orb
    text: str  # what the student asked
    # Who understood it: "rules", or "ai" when the AI was asked (F5 adds "model").
    route: str = "rules"
    intent: str | None = None  # what Kubo took it to mean: "open", "play,search"...
    actions: list[dict] | None = Field(default=None, sa_column=Column(JSON))  # [{label, ok}]
    # ok | failed (an action failed, or the AI could not answer) | unclear (Kubo
    # couldn't help) | stopped (the student pressed Stop) | error (a bug: see error_id)
    outcome: str = "ok"
    total_ms: float = 0.0
    # Each stage of the turn: [{"stage": "rules" | "ai" | "act", "ms": ..., ...}]
    stages: list[dict] | None = Field(default=None, sa_column=Column(JSON))
    ai_requests: int = 0
    reply_id: int | None = Field(default=None, index=True)  # Kubo's ChatMessage
    feedback: str | None = None  # "up" | "down"
    correction: str | None = None  # "That's not what I meant": what they meant
    error_id: str | None = None


class ErrorRecord(SQLModel, table=True):
    """An unexpected error, kept so Diagnostics can list the latest after a restart.

    The full trace is in the log file under the same error id.
    """

    id: int | None = Field(default=None, primary_key=True)
    at: datetime = Field(default_factory=utcnow, index=True)
    error_id: str = Field(index=True)
    source: str = "server"  # server | app (the page in the browser)
    where: str = ""  # "GET /api/tasks", or the app's page
    kind: str = ""  # the exception's class
    message: str = ""  # short, with keys and the home folder removed


class VoiceClip(SQLModel, table=True):
    """A command the student recorded in the voice lab (F1.2).

    The audio is a 16 kHz WAV in DATA_DIR/voice/clips. Nothing here leaves the
    laptop, and "Delete all recordings" removes the clips with what was heard.
    """

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)
    said: str = ""  # the words, as the student would type them
    meant: str = ""  # what they wanted, in plain words: "open my DBMS notes"
    language: str = "hinglish"  # hinglish | english | hindi
    noisy: bool = False  # recorded with a fan, a corridor, people talking...
    duration_ms: float = 0.0
    speech_end_ms: float | None = None  # where the last word ends (found at upload)
    chrome_text: str | None = None  # what Chrome's recogniser heard while recording
    chrome_ms: float | None = None  # from the last word to Chrome's final text


class VoiceResult(SQLModel, table=True):
    """One engine's go at one clip (ears) or one line (voice) in the latest bake-off."""

    id: int | None = Field(default=None, primary_key=True)
    at: datetime = Field(default_factory=utcnow)
    kind: str = Field(index=True)  # ears | voice
    engine_id: str = Field(index=True)  # an ears or voice id
    clip_id: int | None = Field(default=None, index=True)
    line: int | None = None  # which comparison line a voice said
    text: str = ""  # what the ears heard
    ms: float = 0.0  # ears: time to text; voice: time to the first sound
    total_ms: float | None = None  # voice: time to make the whole line
    audio_ms: float | None = None  # voice: how long the line plays
    cpu: float | None = None  # share of the laptop's processor used meanwhile, 0 to 1
    error: str | None = None


class VoiceRating(SQLModel, table=True):
    """How natural a voice sounds to the student, 1 to 5, in English or Hinglish."""

    id: int | None = Field(default=None, primary_key=True)
    voice_id: str = Field(index=True)
    kind: str = "english"  # english | hinglish
    rating: int = 3
    at: datetime = Field(default_factory=utcnow)
