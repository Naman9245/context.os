"""What Kubo has learned about the student's subjects, kept in the database.

Three things teach it, all on this laptop:
- the student's syllabus: codes, names, semesters and what each course is about;
- files that say their subject themselves, and those the student approved or corrected:
  their words teach Kubo to know the ones that say nothing;
- folders: what most files in "maths" are about, the unnamed photos in it are too.

`Knowledge` (sorter.py) is built from these at the start of each scan. There is no model
file to go stale: changing a file's subject changes what is learned from it.
"""

from __future__ import annotations

import json
import logging
import os
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, or_, select, update

from contextos.ingest.extract import Extracted, read_pages
from contextos.ingest.kinds import folder_type
from contextos.ingest.names import find_semester, readable_name
from contextos.ingest.sorter import (
    HEAD,
    SURE,
    CourseRef,
    Knowledge,
    Place,
    SubjectRef,
    Twin,
    says_nothing,
)
from contextos.ingest.syllabus import read_courses
from contextos.ingest.words import _COMMON, stem, telling, tokens
from contextos.models import (
    Course,
    DocStatus,
    DocType,
    Document,
    DocWords,
    Setting,
    Subject,
    utcnow,
)

log = logging.getLogger(__name__)

WORDS_KEPT = 120  # of each file: its commonest telling words
EXAMPLES_PER_SUBJECT = 60  # the newest ones teach
SETTING = "sorter"
ASK_AI = "ask_ai"  # may the AI be asked about files the sorter can't place?

# Folders everything lands in: being there says nothing about a file.
_CATCH_ALL = {"downloads", "desktop", "documents", "onedrive", "pictures", "inbox",
              "telegram desktop", "whatsapp images", "whatsapp documents"}


# -- what is known -------------------------------------------------------------------------


def subject_refs(session: Session) -> list[SubjectRef]:
    return [
        SubjectRef(id=s.id, name=s.name, code=s.code, aliases=tuple(s.aliases or ()),
                   semester=s.semester)
        for s in session.exec(select(Subject).order_by(Subject.name)).all()
    ]


def course_refs(session: Session) -> list[CourseRef]:
    return [CourseRef(c.code, c.name, c.semester, tuple(c.words or ()))
            for c in session.exec(select(Course).order_by(Course.code)).all()]


def examples(session: Session) -> list[tuple[int, dict[str, int]]]:
    """(subject id, words) of the files whose subject is certain, the newest first."""
    rows = session.exec(
        select(Document.subject_id, DocWords.words)
        .join(DocWords, DocWords.document_id == Document.id)
        .where(Document.subject_id.is_not(None),
               or_(DocWords.direct, Document.classified_by == "you",
                   Document.status == DocStatus.organized))
        .order_by(Document.updated_at.desc())).all()
    taken: Counter[int] = Counter()
    out = []
    for subject_id, words in rows:
        if words and taken[subject_id] < EXAMPLES_PER_SUBJECT:
            taken[subject_id] += 1
            out.append((subject_id, words))
    return out


def knowledge(session: Session) -> Knowledge:
    return Knowledge(subject_refs(session), course_refs(session), examples(session))


# -- learning ------------------------------------------------------------------------------


def words_of(filename: str, text: str) -> dict[str, int]:
    """What a file is about, to compare with others: its commonest telling words."""
    counts = telling(text)
    counts.update(telling(readable_name(filename)))
    return dict(counts.most_common(WORDS_KEPT))


def keep_words(session: Session, doc: Document, words: dict[str, int], direct: bool,
               read: Extracted | None) -> None:
    """Remember a file's words, and (`read`) its first page while it waits in the plan."""
    row = session.get(DocWords, doc.id) or DocWords(document_id=doc.id)
    row.words, row.direct = words, direct
    row.kept = None if read is None else {
        "text": read.text[:HEAD], "method": read.method, "meta_title": read.meta_title,
        "error": read.error, "heading": read.heading}
    session.add(row)


def recall(session: Session, doc: Document) -> tuple[Extracted, dict[str, int]] | None:
    """What was read of a file still waiting in the plan, or None: it must be read again."""
    row = session.get(DocWords, doc.id)
    if row is None or row.kept is None:
        return None
    return Extracted(**row.kept), dict(row.words)


def forget_read(session: Session) -> None:
    """Moved files, and those the student left where they are, need no second look."""
    done = select(Document.id).where(or_(
        Document.status == DocStatus.organized,
        (Document.status == DocStatus.skipped) & Document.planned_path.is_not(None)))
    session.exec(update(DocWords).where(DocWords.document_id.in_(done),
                                        DocWords.kept.is_not(None)).values(kept=None))
    session.commit()


def learn_syllabus(session: Session, path: Path) -> tuple[list[str], list[Course]]:
    """Read a syllabus file for its courses. Returns their codes and the new rows, which
    the caller links to the document once it has an id."""
    try:
        found = read_courses(read_pages(path))
    except Exception:  # a syllabus Kubo can't take apart is still a file to sort
        log.exception("couldn't read the courses in a syllabus")
        return [], []
    rows = []
    for c in found:
        row = session.get(Course, c.code) or Course(code=c.code, name=c.name)
        row.name, row.semester, row.words = c.name, c.semester or row.semester, c.words
        session.add(row)
        rows.append(row)
    return [c.code for c in found], rows


# -- where files were found ----------------------------------------------------------------


class Folders:
    """What the files in each of the student's folders are surely about."""

    def __init__(self, roots: list[Path]):
        self.roots = sorted((r.resolve() for r in roots), key=lambda r: -len(r.parts))
        self._about: dict[Path, Counter[int]] = defaultdict(Counter)

    @classmethod
    def load(cls, session: Session, roots: list[Path]) -> Folders:
        folders = cls(roots)
        for path, subject_id in session.exec(
                select(Document.original_path, Document.subject_id)
                .join(DocWords, DocWords.document_id == Document.id, isouter=True)
                .where(Document.subject_id.is_not(None),
                       or_(DocWords.direct, Document.classified_by == "you"))).all():
            folders.add(Path(path), subject_id)
        return folders

    def _root(self, path: Path) -> Path | None:
        return next((r for r in self.roots if path.is_relative_to(r)), None)

    def add(self, path: Path, subject_id: int) -> None:
        """A file whose subject is certain speaks for its folder and those above it."""
        root = self._root(path)
        if root is None:
            return
        folder = path.parent
        while True:
            self._about[folder][subject_id] += 1
            if folder == root:
                return
            folder = folder.parent

    def place(self, path: Path) -> Place:
        root = self._root(path)
        if root is None:
            return Place()
        chain = [root]
        for part in path.parent.relative_to(root).parts:
            chain.append(chain[-1] / part)
        near = tuple(self._about.get(f, Counter()) if self._tells(f.name) else Counter()
                     for f in chain)
        return Place(tuple(f.name for f in chain), near, _kept_for_studies(root))

    @staticmethod
    def _tells(name: str) -> bool:
        """Do the files of a folder share a subject? Not in "Downloads", "sem 5" or
        "Assignments": those hold every subject's."""
        if says_nothing(name) or folder_type(name) is not None and len(name.split()) <= 1:
            return False
        rest = name.lower()
        return not (find_semester(rest.replace("_", " ")) and len(rest.split()) <= 2)


# Words any file's name can start with: two files that share only these aren't versions
# of each other.
_ANY_NAME = frozenset("""
test lab manual report project mini textbook handbook book slide ppt answer internal quiz tutorial
practical record notice image photo scan scanned document exercise sheet problem homework worksheet
lecture class part topic reading handout summary important imp revision sample practice draft old
new new final copy previous university format template untitled scanner camscanner whatsapp
""".split())


class Versions:
    """Finds a file that is another version of one Kubo is sure about, by their names:
    "Library_Management_Report.docx" and "librarymanagementreport_final (2).docx"."""

    LEAST = 7  # letters in common, at the start

    def __init__(self) -> None:
        self._by_start: dict[str, list[tuple[str, int, DocType, str]]] = defaultdict(list)

    @classmethod
    def load(cls, session: Session) -> Versions:
        versions = cls()
        for name, subject_id, doc_type in session.exec(
                select(Document.filename, Document.subject_id, Document.doc_type)
                .where(Document.subject_id.is_not(None), Document.confidence >= SURE)).all():
            versions.add(name, subject_id, doc_type)
        return versions

    @staticmethod
    def _letters(filename: str) -> str:
        words = (t.lower() for t in tokens(readable_name(filename)) if t.isalpha())
        return "".join(w for w in words if stem(w) not in _ANY_NAME and stem(w) not in _COMMON)

    def add(self, filename: str, subject_id: int, doc_type: DocType) -> None:
        letters = self._letters(filename)
        if len(letters) >= self.LEAST:
            self._by_start[letters[:self.LEAST]].append((letters, subject_id, doc_type, filename))

    def of(self, filename: str) -> Twin | None:
        """The file this is another version of."""
        letters = self._letters(filename)
        near = []
        for other, *about in self._by_start.get(letters[:self.LEAST], ()):
            same = len(os.path.commonprefix([letters, other]))
            if same >= 0.6 * min(len(letters), len(other)):
                near.append(about)
        if not near or len({subject_id for subject_id, _, _ in near}) > 1:
            return None
        kinds = Counter(kind for _, kind, _ in near)
        return Twin(near[0][0], kinds.most_common(1)[0][0], near[0][2])


def _kept_for_studies(root: Path) -> bool:
    return root.name.lower() not in _CATCH_ALL and root != Path.home() and len(root.parts) > 1


# -- how it is doing -----------------------------------------------------------------------


@dataclass
class Card:
    """What the last scan taught Kubo, for the Organize page."""

    at: str = ""
    subjects: int = 0
    courses: int = 0
    files: int = 0  # it learned from
    tried: int = 0  # when tested on those files by their words alone
    right: int = 0


def save_card(session: Session, known: Knowledge) -> Card:
    right, tried = known.check()
    card = Card(at=utcnow().isoformat(), tried=tried, right=right,
                subjects=sum(t.source == "yours" for t in known.topics),
                courses=len(session.exec(select(Course.code)).all()),
                files=known.learned_from)
    row = session.get(Setting, SETTING) or Setting(key=SETTING, value="")
    row.value = json.dumps(asdict(card))
    session.add(row)
    session.commit()
    return card


def asks_ai(session: Session) -> bool:
    row = session.get(Setting, ASK_AI)
    return row is None or row.value != "no"


def set_asks_ai(session: Session, on: bool) -> None:
    row = session.get(Setting, ASK_AI) or Setting(key=ASK_AI, value="")
    row.value = "yes" if on else "no"
    session.add(row)
    session.commit()


def load_card(session: Session) -> Card | None:
    row = session.get(Setting, SETTING)
    if row is None:
        return None
    try:
        card = Card(**json.loads(row.value))
        datetime.fromisoformat(card.at)
        return card
    except (TypeError, ValueError):
        return None
