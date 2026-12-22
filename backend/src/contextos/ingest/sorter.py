"""Kubo's own sorter: which subject a file belongs to, worked out on this laptop.

It weighs four kinds of evidence, strongest first:

1. a course code ("BCS403"), known from your subjects or read in your syllabus;
2. the subject's name, or a short name like DBMS, in the file's name or as a title at the
   top of its text;
3. what the text is about: the words that subject's files use. They come from courses.py,
   from your syllabus, and from your own files that say their subject themselves, that you
   approved, or that you corrected. This is the part that learns;
4. where the file is: what its folder is called, and what the other files in it are about.

Every answer comes with its reason, so the student can see why. Nothing here reads or
moves a file, and nothing leaves the laptop: the AI is only asked (by the pipeline) about
files this can't place.
"""

from __future__ import annotations

import functools
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from contextos.ingest.courses import COURSES, EVERYDAY
from contextos.ingest.syllabus import CODE, tidy_code
from contextos.ingest.words import key, plain, stem, telling

HEAD = 3000  # characters of a file's text that are looked at
TOP = 700  # of which this many are its title block
LONGEST_NAME = 8  # words
MIN_WORDS = 4  # telling words in common before the words say anything
SURE = 0.6

# "Department of Mathematics" names who wrote a sheet, not what it is about.
_OWNER = re.compile(
    r"\b(department|dept|school|faculty|branch|bachelor|b\.?\s?e|b\.?\s?tech|m\.?\s?tech|degree|"
    r"diploma|stream|professor|prof|hod|programme|students?)\b(?:\s+of\b)?\s*[^.|\n]{0,30}$", re.I)
# "Using Python", "a Java program": what something is made with, not what it is about.
_TOOL = re.compile(r"\b(?:using|with|via|an?)\s+$", re.I)
_NUMBERED = re.compile(r"\b([A-Z]{3,5})[ -]?\d{3}\b")
_MARKS = re.compile(r"[A-Z]\d")  # "M3" is Maths 3 in a name, but any mark or module in a text
_IN_EVERY_TEXT = {"AI", "ML", "DL", "IT"}  # "an AI-powered app" isn't a file of the AI course
_PROJECT = re.compile(r"\bproject (?:report|presentation|work)\b|\bmini[\s-]project\b", re.I)
_LEVEL_AFTER = re.compile(r"\s*[-–]?\s*(?:[IVX]{1,3}|[1-6])\b")
_LOOSE = re.compile(r"\b(?:lab|labs|laboratory|practical|theory|integrated)\b|"
                    r"[\s\-–]+(?:\d|[IVX]{1,3})\s*$", re.I)
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#]*")


@dataclass(frozen=True)
class SubjectRef:
    """One of the student's subjects."""

    id: int | None
    name: str
    code: str | None = None
    aliases: tuple[str, ...] = ()
    semester: str | None = None

    def terms(self) -> list[str]:
        return [t for t in (self.name, self.code, *self.aliases) if t and t.strip()]


@dataclass(frozen=True)
class CourseRef:
    """A course named in the student's syllabus."""

    code: str
    name: str
    semester: str | None = None
    words: tuple[str, ...] = ()


@dataclass(eq=False)
class Topic:
    """Something a file can be about: a subject the student has, a course of the syllabus,
    or a common course neither has mentioned yet."""

    name: str
    source: str = "common"  # yours | syllabus | common | folder
    subject_id: int | None = None
    semester: str | None = None  # as set on the student's subject
    codes: dict[str, str | None] = field(default_factory=dict)  # code -> its semester
    taught: list[str] = field(default_factory=list)  # what the syllabus calls it
    aliases: list[str] = field(default_factory=list)
    typical: dict[str, float] = field(default_factory=dict)

    def semesters(self) -> set[str]:
        return {s for s in self.codes.values() if s}

    def semester_of(self, code: str | None = None) -> str | None:
        """When it is taught: by its code, else as the student set it, else if there is
        only one answer (Mathematics is taught in several)."""
        if code and self.codes.get(code):
            return self.codes[code]
        taught = self.semesters()
        if self.semester and len(taught) <= 1:
            return self.semester
        return next(iter(taught)) if len(taught) == 1 else None

    def short_names(self) -> list[str]:
        """What the student calls it, for a subject Kubo creates: ["DBMS"]."""
        return [a for a in self.aliases if a.isupper() and 2 <= len(a) <= 5][:2]

    @property
    def label(self) -> str:
        """A few letters to put in front of a title: "DBMS", or the name if it is short."""
        short = self.short_names()
        return short[0] if short and len(self.name) > 12 else self.name


@dataclass
class Clue:
    topic: Topic
    kind: str  # code | name | title | mention | words | near | folder | twin
    strength: float  # 0 to 1
    why: str
    code: str | None = None


# The file itself says its subject: such files teach Kubo, and speak for their folder.
DIRECT = {"code", "name", "title"}


@dataclass
class Verdict:
    topic: Topic
    confidence: float
    why: str
    kinds: frozenset[str] = frozenset()
    code: str | None = None

    @property
    def direct(self) -> bool:
        return self.confidence >= SURE and bool(self.kinds & DIRECT)

    @property
    def semester(self) -> str | None:
        return self.topic.semester_of(self.code)


@dataclass(frozen=True)
class Twin:
    """A surely sorted file with nearly the same name: another version of this one."""

    subject_id: int
    kind: str  # its DocType
    name: str


@dataclass(frozen=True)
class Place:
    """Where a file was found: the names of its folders, from the watched folder down to
    its own, and what the other files in each are surely about (subject id -> how many)."""

    folders: tuple[str, ...] = ()
    neighbours: tuple[Mapping[int, int], ...] = ()
    study: bool = False  # the watched folder is one the student keeps for studies
    twin: Twin | None = None


NOWHERE = Place()


# -- folder names -----------------------------------------------------------------------

# Names that say nothing about what is inside.
_ANYWHERE = frozenset(key(n) for n in (
    "Downloads", "Documents", "Desktop", "Download", "Document", "OneDrive", "New folder", "Files",
    "File", "Misc", "Miscellaneous", "Other", "Others", "Stuff", "Pdf", "Docs", "Doc", "Images",
    "Image", "Photos", "Pictures", "WhatsApp Images", "WhatsApp Documents", "Study", "Studies",
    "College", "University", "Engineering", "Final", "Old", "New", "Backup", "Data", "Material",
    "Study material", "Materials", "Important", "Imp", "Exam", "Exams", "Work", "Personal", "Media",
    "inbox", "Telegram Desktop", "My files", "Resources", "Semester", "All subjects", "Subjects",
))


def says_nothing(folder: str) -> bool:
    return key(folder) in _ANYWHERE or not re.search(r"[A-Za-z]{2}", folder)


# -- what Kubo knows --------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def _common_words() -> dict[str, dict[str, float]]:
    return {c.name: dict.fromkeys(telling(c.words), 1.0) for c in COURSES}


class Knowledge:
    """The subjects Kubo can sort into, and how to recognise each.

    Built fresh for a scan: a few dozen subjects take a few milliseconds.
    `examples` are (subject id, {word: count}) of files whose subject is certain.
    """

    def __init__(self, subjects: Sequence[SubjectRef] = (), courses: Sequence[CourseRef] = (),
                 examples: Iterable[tuple[int, Mapping[str, int]]] = ()):
        self.topics = [Topic(c.name, aliases=list(c.aliases), typical=dict(_common_words()[c.name]))
                       for c in COURSES]
        self._named: dict[str, Topic] = {}
        for topic in self.topics:
            for term in (topic.name, *topic.aliases):
                self._named.setdefault(key(term), topic)
        for course in courses:
            self._add_course(course)
        for subject in subjects:
            self._add_subject(subject)
        self.by_id = {t.subject_id: t for t in self.topics if t.subject_id is not None}
        self.by_code = {code: t for t in self.topics for code in t.codes}
        self._terms: dict[str, list[Topic]] = defaultdict(list)
        self._short: set[str] = set()  # names that need capitals in ordinary text
        for topic in self.topics:
            for term in dict.fromkeys((topic.name, *topic.aliases)):
                k = key(term)
                if k and topic not in self._terms[k]:
                    self._terms[k].append(topic)
                if len(term) <= 3 or (term.isupper() and len(term) <= 5):
                    self._short.add(k)
        self._examples: dict[Topic, list[Mapping[str, int]]] = defaultdict(list)
        for subject_id, words in examples:
            if subject_id in self.by_id:
                self._examples[self.by_id[subject_id]].append(words)
        self.learned_from = sum(len(files) for files in self._examples.values())
        self._learn()

    # -- building --

    def _same(self, name: str) -> tuple[Topic | None, bool]:
        """The topic with this name, and whether that is exactly its name: a "Data
        Structures Laboratory" belongs to Data Structures but doesn't rename it."""
        found = self._named.get(key(name))
        if found is not None:
            return found, True
        return self._named.get(key(_LOOSE.sub(" ", name))), False

    def _new(self, name: str, source: str) -> Topic:
        """A topic of its own, so its name stops meaning any other."""
        k = key(name)
        for other in self.topics:
            other.aliases = [a for a in other.aliases if key(a) != k]
        topic = Topic(name, source)
        self.topics.append(topic)
        self._named[k] = topic
        return topic

    def _add_course(self, course: CourseRef) -> None:
        topic, exact = self._same(course.name)
        core = key(_LOOSE.sub(" ", course.name))
        if topic is not None and topic.taught and core not in topic.taught:
            topic = None  # the syllabus has both: two courses, however alike to Kubo
        if topic is None:
            topic = self._new(course.name, "syllabus")
        elif topic.source == "common":
            topic.source = "syllabus"
            if exact and not _LOOSE.search(course.name):
                topic.aliases.append(topic.name)
                topic.name = course.name  # call it what the student's university does
        topic.taught.append(core)
        topic.codes[course.code] = course.semester
        for i, word in enumerate(course.words):
            weight = 1.0 - 0.7 * i / len(course.words)  # the words come commonest first
            topic.typical[word] = max(topic.typical.get(word, 0.0), weight)

    def _add_subject(self, subject: SubjectRef) -> None:
        topic = None
        for term in subject.terms():
            found = self._same(term)[0] or next(
                (t for t in self.topics if tidy_code(term) in t.codes), None)
            if found is not None and found.source != "yours":
                topic = found
                break
        if topic is None:
            topic = self._new(subject.name, "yours")
        elif topic.name != subject.name:
            topic.aliases.append(topic.name)
            topic.name = subject.name
        topic.source, topic.subject_id = "yours", subject.id
        topic.semester = subject.semester
        codes = [a for a in subject.aliases if CODE.fullmatch(a.strip().upper())]
        for code in (*codes, *([subject.code] if subject.code else ())):
            topic.codes.setdefault(tidy_code(code), subject.semester)
        # The student's own short names come first.
        topic.aliases[:0] = [a for a in subject.aliases if a not in codes]

    def _learn(self) -> None:
        """Turn each topic's typical words, and the words of its own files, into weights."""
        self._weights: dict[Topic, dict[str, float]] = {
            t: self._with_examples(t, self._examples.get(t, ())) for t in self.topics}
        spread = Counter(w for weights in self._weights.values() for w in weights)
        n = len(self.topics)
        # A word many subjects use ("system") tells less than one that only one uses.
        self._idf = {w: math.log((1 + n) / (1 + c)) + 0.1 for w, c in spread.items()}
        self._length = {t: self._norm(w) for t, w in self._weights.items()}
        self._where: dict[str, list[Topic]] = defaultdict(list)
        for topic, weights in self._weights.items():
            for word in weights:
                self._where[word].append(topic)

    @staticmethod
    def _with_examples(topic: Topic, files: Sequence[Mapping[str, int]]) -> dict[str, float]:
        weights = dict(topic.typical)
        if files:
            seen = Counter(w for words in files for w in words)
            for word, n in seen.items():
                # A word from one file alone may be a teacher's name: it counts for less.
                share = n / len(files) * (1.0 if n > 1 else 0.6)
                weights[word] = weights.get(word, 0.0) + share
        return weights

    def _norm(self, weights: Mapping[str, float]) -> float:
        return math.sqrt(sum((v * self._idf.get(w, 0.1)) ** 2 for w, v in weights.items())) or 1.0

    # -- the four kinds of evidence --

    def _prefer(self, topics: Sequence[Topic], semester: str | None) -> Topic:
        """"DS" can be Data Structures or Distributed Systems: the student's own, or the
        one taught in that semester, comes first."""
        rank = {"yours": 0, "syllabus": 1, "folder": 1, "common": 2}
        return min(topics, key=lambda t: (semester is None or semester not in t.semesters(),
                                          rank[t.source]))

    def _mentions(self, text: str) -> Iterable[tuple[str, int, int]]:
        """(name, start, end) of every subject name in a text, longest first at each word."""
        found = [(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(text)]
        stems = [stem(t.lower()) for t, _, _ in found]
        i = 0
        while i < len(found):
            for n in range(min(LONGEST_NAME, len(found) - i), 0, -1):
                k = " ".join(stems[i:i + n])
                if k in self._terms:
                    yield k, found[i][1], found[i + n - 1][2]
                    i += n
                    break
            else:
                i += 1

    def _from_name(self, filename: str, semester: str | None) -> list[Clue]:
        name = plain(filename.rsplit(".", 1)[0])
        spaced = re.sub(r"[_.]+", " ", name)
        clues = []
        for m in CODE.finditer(spaced.upper()):
            code = tidy_code(m.group())
            if code in self.by_code:
                clues.append(Clue(self.by_code[code], "code", 0.97, f"the code {code} in its name",
                                  code))
        spaced = re.sub(r"(?<=[a-z])(?=\d)", " ", spaced)  # "dbms2" -> "dbms 2"
        for k, start, end in self._mentions(spaced):
            said = spaced[start:end]
            strength = 0.9 if len(said) > 3 else 0.8 if said.isupper() else 0.65
            topic = self._prefer(self._terms[k], semester)
            if k in EVERYDAY and topic.source == "common":
                clues.append(Clue(topic, "mention", 0.55, f"“{said}” in its name"))
            else:
                clues.append(Clue(topic, "name", strength, f"“{said}” in its name"))
        for m in _NUMBERED.finditer(spaced):  # "PHY101": a code Kubo doesn't know, but can read
            k = key(m[1])
            if tidy_code(m[0]) not in self.by_code and len(m[1]) >= 3 and k in self._terms:
                clues.append(Clue(self._prefer(self._terms[k], semester), "name", 0.75,
                                  f"the code {m[0]} in its name"))
        return clues

    def _from_text(self, text: str, semester: str | None, project: bool) -> list[Clue]:
        head = plain(text[:HEAD])
        # The title of a project says what it does and is made with, not whose course it is.
        project = project or bool(_PROJECT.search(head[:TOP]))
        doubt = 0.5 if project else 1.0
        clues = []
        codes: dict[str, int] = {}
        for m in CODE.finditer(head):
            code = tidy_code(m.group())
            if code in self.by_code:
                codes.setdefault(code, m.start())
        about = {self.by_code[c] for c in codes}
        for code, at in codes.items():
            # Several courses' codes in one text: a list of subjects, not a file about one.
            strength = (0.95 if at < TOP else 0.8) / len(about)
            clues.append(Clue(self.by_code[code], "code", strength, f"the code {code} in it",
                              code))
        later: Counter[Topic] = Counter()
        said_as: dict[Topic, str] = {}
        for k, start, end in self._mentions(head):
            said = head[start:end]
            if k in self._short and (not said.isupper() or _MARKS.fullmatch(said)):
                continue  # "os" in ordinary words isn't Operating Systems
            before = head[max(0, start - 60):start]
            if _OWNER.search(before) or _TOOL.search(before):
                continue
            topic = self._prefer(self._terms[k], semester)
            said = " ".join(said.split())
            title = all(w[0].isupper() for w in re.findall(r"[A-Za-z]{4,}", said)) \
                if len(said) > 3 else True
            long_name = " " in k or bool(_LEVEL_AFTER.match(head[end:]))
            if said in _IN_EVERY_TEXT:
                clues.append(Clue(topic, "mention", 0.4 * doubt, f"“{said}” in it"))
            elif start < TOP and title and (long_name or k in self._short):
                clues.append(Clue(topic, "mention" if project else "title",
                                  (0.85 if long_name else 0.7) * doubt, f"“{said}” at the top"))
            elif start < TOP and title:  # one ordinary word: "Networks", "Software"
                clues.append(Clue(topic, "mention", 0.55 * doubt, f"“{said}” at the top"))
            elif " " in k or k in self._short:
                later[topic] += 1
                said_as.setdefault(topic, said)
        for topic, n in later.items():
            clues.append(Clue(topic, "mention", min(0.6, 0.35 + 0.06 * n) * doubt,
                              f"“{said_as[topic]}” in it"))
        return clues

    def compare(self, words: Mapping[str, int], without: Topic | None = None,
                ) -> tuple[Topic, float, list[str]] | None:
        """The topic whose words these are most like, how sure that is, and the words that
        told. `without`: leave this file's own words out of that topic (for testing)."""
        asked = {w: 1 + math.log(n) for w, n in words.items() if w in self._idf and n > 0}
        if len(asked) < MIN_WORDS:
            return None
        weights, length = self._weights, self._length
        if without is not None:
            left = list(self._examples[without])
            left.remove(words)
            mine = self._with_examples(without, left)
            weights = {**weights, without: mine}
            length = {**length, without: self._norm(mine)}
        scores: dict[Topic, float] = defaultdict(float)
        for word, v in asked.items():
            for topic in self._where[word]:
                w = weights[topic].get(word)
                if w:
                    scores[topic] += v * w * self._idf[word] ** 2
        if not scores:
            return None
        size = self._norm(asked)
        ranked = sorted(((s / (length[t] * size), t) for t, s in scores.items()),
                        key=lambda st: st[0], reverse=True)
        top, best = ranked[0]
        second = ranked[1][0] if len(ranked) > 1 else 0.0
        shared = sorted((w for w in asked if w in weights[best]), reverse=True,
                        key=lambda w: asked[w] * weights[best][w] * self._idf[w] ** 2)
        if len(shared) < MIN_WORDS:
            return None
        strength = min(0.75, 0.15 + 1.3 * top) * min(1.0, 2 * (1 - second / top))
        return best, strength, shared[:3]

    def _from_words(self, words: Mapping[str, int], semester: str | None, project: bool,
                    ) -> list[Clue]:
        found = self.compare(words)
        if found is None:
            return []
        topic, strength, shared = found
        if not self._could_be(topic, semester):
            strength *= 0.6
        if project:  # its words are about what it does: a hostel, a library, a shop
            strength *= 0.6
        if strength < 0.2:
            return []
        return [Clue(topic, "words", strength, f"words like {', '.join(shared)}")]

    def _from_place(self, place: Place, semester: str | None) -> list[Clue]:
        clues = []
        if place.twin and place.twin.subject_id in self.by_id:
            clues.append(Clue(self.by_id[place.twin.subject_id], "twin", 0.75,
                              f"another version of “{place.twin.name}”"))
        # What the other files around it are about: the nearest folder that has any.
        for folder, near in zip(reversed(place.folders), reversed(place.neighbours), strict=False):
            total = sum(near.values())
            if not total:
                continue
            subject_id, n = max(near.items(), key=lambda kv: kv[1])
            if n / total >= 0.7 and subject_id in self.by_id:
                clues.append(Clue(self.by_id[subject_id], "near", 0.6 + 0.05 * min(n, 4),
                                  f"the other files in “{folder}”"))
            break
        # What its folders are called, the nearest first.
        for folder in reversed(place.folders):
            topics = {self._prefer(self._terms[k], semester)
                      for k, _, _ in self._mentions(plain(re.sub(r"[_.\-]+", " ", folder)))}
            if len(topics) == 1:
                topic = self._this_semester(topics.pop(), folder, semester)
                clues.append(Clue(topic, "folder", 0.7, f"your folder “{folder}”"))
                break
        return clues

    def _could_be(self, topic: Topic, semester: str | None) -> bool:
        """False when the syllabus of that semester is known and doesn't have it."""
        if semester is None or topic.source == "yours" or semester in topic.semesters():
            return True
        return sum(semester in t.semesters() for t in self.topics) < 3

    def _this_semester(self, topic: Topic, folder: str, semester: str | None) -> Topic:
        """A folder called "maths" in Sem 4 means Sem 4's maths course: the only one of
        that semester whose name starts the same way."""
        if self._could_be(topic, semester) and topic.source != "common":
            return topic
        starts = {w[:4] for w in key(folder).split() if len(w) >= 4}
        same = [t for t in self.topics if semester and semester in t.semesters()
                and any(w[:4] in starts for w in key(t.name).split())]
        return same[0] if len(same) == 1 else topic

    # -- the answer --

    def find(self, filename: str, text: str, *, words: Mapping[str, int] | None = None,
             place: Place = NOWHERE, semester: str | None = None,
             project: bool = False) -> Verdict | None:
        """What a file is about, or None. `semester` is what its name or folder says,
        `project` whether it is a project's report."""
        clues = [*self._from_name(filename, semester), *self._from_text(text, semester, project),
                 *self._from_words(telling(text[:HEAD]) if words is None else words, semester,
                                   project),
                 *self._from_place(place, semester)]
        if not clues:
            return None
        by_topic: dict[Topic, list[Clue]] = defaultdict(list)
        for clue in clues:
            by_topic[clue.topic].append(clue)
        ranked = sorted(((self._add_up(c), t) for t, c in by_topic.items()),
                        key=lambda st: st[0], reverse=True)
        confidence, topic = ranked[0]
        mine = by_topic[topic]
        best = max(mine, key=lambda c: c.strength)
        by_code = next((c for c in mine if c.code), None)
        if len(ranked) > 1 and not (by_code and by_code.strength >= 0.9):
            # Another subject is nearly as likely: say it is less sure.
            confidence *= 1 - 0.5 * (ranked[1][0] / confidence) ** 2
        return Verdict(topic, round(confidence, 2), best.why, frozenset(c.kind for c in mine),
                       by_code.code if by_code else None)

    @staticmethod
    def _add_up(clues: Sequence[Clue]) -> float:
        """Clues of different kinds that agree are surer together than each alone."""
        best: dict[str, float] = {}
        for c in clues:
            best[c.kind] = max(best.get(c.kind, 0.0), c.strength)
        return 1 - math.prod(1 - s for s in best.values())

    def named(self, name: str | None) -> Topic | None:
        """The topic someone means by a name, a short name or a code (the AI's answer)."""
        if not name or not name.strip():
            return None
        exact = self._terms.get(key(name))
        if exact:
            return self._prefer(exact, None)
        return self.by_code.get(tidy_code(name))

    def adopt(self, topic: Topic, subject_id: int, semester: str | None) -> None:
        """A file was sorted into this topic: it is one of the student's subjects now."""
        topic.source, topic.subject_id, topic.semester = "yours", subject_id, semester
        self.by_id[subject_id] = topic

    def topic_in(self, folder: str) -> Topic | None:
        """The one subject a folder's name is about: "dbms lab"."""
        topics = {self._prefer(self._terms[k], None)
                  for k, _, _ in self._mentions(plain(re.sub(r"[_.\-]+", " ", folder)))}
        return topics.pop() if len(topics) == 1 else None

    def beside_names(self, folder: str) -> str | None:
        """What a folder's name says besides the subjects in it: "os lab" -> "lab". None when
        there is no subject in it."""
        text = plain(re.sub(r"[_.\-]+", " ", folder))
        named = list(self._mentions(text))
        for _, start, end in reversed(named):
            text = text[:start] + " " + text[end:]
        return " ".join(text.split()) if named else None

    def yours_in(self, sentence: str) -> int | None:
        """The student's subject named in what they typed: "dbms viva on friday"."""
        for k, _, _ in self._mentions(plain(sentence)):
            topic = next((t for t in self._terms[k] if t.subject_id is not None), None)
            if topic is not None:
                return topic.subject_id
        codes = (tidy_code(m.group()) for m in CODE.finditer(sentence.upper()))
        return next((self.by_code[c].subject_id for c in codes
                     if c in self.by_code and self.by_code[c].subject_id is not None), None)

    # -- how well it does --

    def check(self, limit: int = 300) -> tuple[int, int]:
        """(right, tried): each of the student's own files is looked at as if it were new,
        by its words alone, with what was learned from that very file left out."""
        files = [(t, words) for t, all_words in self._examples.items() for words in all_words
                 if len(all_words) > 1]
        step = max(1, len(files) // limit)
        right = tried = 0
        for topic, words in files[::step]:
            found = self.compare(words, without=topic)
            if found is not None:
                tried += 1
                right += found[0] is topic
        return right, tried
