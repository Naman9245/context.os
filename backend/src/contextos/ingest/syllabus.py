"""Learn the student's courses from their own syllabus: code, name, semester, and its words.

Universities print a block like this at the start of each course, in some order:

    OPERATING SYSTEMS      Semester   3
    Course Code   BCS303   CIE Marks  50

or a scheme table with a code and a name on each row. Once "BCS303" is known to be
Operating Systems of Sem 3, every file that carries the code is sorted without guessing.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from contextos.ingest.names import find_semester
from contextos.ingest.words import plain, telling

# BCS303, CS3401, 18CS43, 22MATS11, BCS-515B, MA 101.
_CODE = r"\d{0,2}[A-Z]{2,7}[ \-]?\d{2,4}(?:[A-Z]{1,2}\d?)?"
CODE = re.compile(rf"(?<![A-Za-z0-9]){_CODE}(?![A-Za-z0-9])")
_ONLY_CODE = re.compile(rf"\s*({_CODE})\s*")
_CODE_LABEL = re.compile(
    r"\b(?:course|subject|sub|paper)\.?\s*(?:code|no|number)\b\.?\s*[:\-–]?\s*", re.I)
_NAME_LABEL = re.compile(
    r"^\s*(?:(?:course|subject|paper)\s*(?:title|name)|(?:title|name) of (?:the )?"
    r"(?:course|subject|paper))\s*[:\-–]?\s*", re.I)
# Lines around the name that aren't it.
_NOT_A_NAME = re.compile(
    r"^\W*$|^\W*\d+\W*$|\bsemester\b|\bsem\b|annexure|template|scheme|syllabus|credit|marks?\b|"
    r"\bhours?\b|teaching|pedagogy|examination|objectives|outcomes|category|university|college|"
    r"institute|\b(cie|see|ipcc|aec|l\s*[:\-]\s*t)\b|\b(course|subject|paper)\s*(code|title|name|"
    r"type)|effective from|academic year|choice based|\bpage\b|\bw\.?\s?e\.?\s?f\b", re.I)
_LEVEL = r"(?:\d{1,2}|[ivx]{1,4})"
_SEMESTER_AFTER = re.compile(rf"\s+semester\s*[-–:]*\s*{_LEVEL}\s*$", re.I)
MAX_COURSES = 200
WORDS_PER_COURSE = 80


@dataclass
class CourseInfo:
    code: str
    name: str
    semester: str | None = None
    words: list[str] = field(default_factory=list)  # what the course is about, commonest first


def tidy_code(code: str) -> str:
    """"BCS 515-B" -> "BCS515B"."""
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def tidy_name(name: str) -> str:
    """A course's printed name as a folder name: "OPERATING  SYSTEMS (Theory)" ->
    "Operating Systems", "Mathematics-I for Computer Science stream" -> "Mathematics-I"."""
    name = re.sub(r"\s+", " ", plain(name.replace("&", "\0")).replace("\0", "&")).strip(" .:;,-–*")
    name = re.sub(r"\s*\((?:theory|practical|integrated|ipcc|lab|elective)[^)]*\)?$", "", name,
                  flags=re.I)
    name = re.sub(r"\s+for\b.*\b(?:stream|branch|branches)$", "", name, flags=re.I)
    name = re.sub(r"\b(JAVA|PYTHON)\b", lambda m: m.group().capitalize(), name)
    letters = [c for c in name if c.isalpha()]
    if sum(c.isupper() for c in letters) > 0.6 * len(letters):  # printed in capitals
        small = {"and", "of", "with", "for", "in", "to", "the", "using", "on"}
        words = []
        for i, w in enumerate(name.split()):
            if re.fullmatch(r"[IVX]+|[A-Z]\+\+|[A-Z]|UI/UX|IT|AI|[A-Z][a-z]+", w.strip("-()")):
                words.append(w)  # a level, a language or a word that is right already
            else:
                words.append(w.lower() if i and w.lower() in small else w.capitalize())
        name = " ".join(words)
    return name[:60].strip()


def _name_like(line: str) -> bool:
    return (len(line) <= 90 and sum(c.isalpha() for c in line) >= 4
            and not _NOT_A_NAME.search(line) and not _ONLY_CODE.fullmatch(line))


def _name_near(lines: list[str], at: int) -> str | None:
    """The course's name: beside a "Course Title" label, else the nearest line above."""
    for i in range(max(0, at - 12), min(len(lines), at + 6)):
        label = _NAME_LABEL.match(lines[i])
        if not label:
            continue
        value = lines[i][label.end():].strip()
        rest = lines[i + 1:i + 4]
        if not value and rest:
            value, rest = rest[0], rest[1:]
        # A long name goes on for a line: "Mathematics-I for Computer Science and" / "stream".
        if rest and len(rest[0].split()) <= 4 and _name_like(rest[0]) \
                and not _CODE_LABEL.search(rest[0]):
            value = f"{value} {rest[0]}"
        if _name_like(value):
            return value
    for i in range(at - 1, max(-1, at - 13), -1):
        # "BSCK307 – Social Connect", "OPERATING SYSTEMS   Semester 3"
        line = _SEMESTER_AFTER.sub("", CODE.sub("", lines[i])).strip(" -–:")
        if _name_like(line):
            return line
    return None


def _semester_near(lines: list[str], at: int) -> str | None:
    near = " ".join(lines[max(0, at - 8):at + 8])
    return find_semester(re.sub(rf"(semester)\s*[-–:]*\s*({_LEVEL})\b", r"\1 \2", near,
                                flags=re.I))


def _labelled(lines: list[str]) -> list[tuple[int, str, str]]:
    """(line, code, name) for every "Course Code: X" on a page."""
    found = []
    for i, line in enumerate(lines):
        label = _CODE_LABEL.search(line)
        if not label:
            continue
        for text in (line[label.end():], *lines[i + 1:i + 3]):
            code = CODE.search(text)
            if code:
                name = _name_near(lines, i)
                if name:
                    found.append((i, code.group(), name))
                break
    return found


def _rows(lines: list[str]) -> list[tuple[int, str, str]]:
    """(line, code, name) for the rows of a scheme table: a cell that is only a code, then
    the course's name in the next one."""
    found = []
    for i, line in enumerate(lines[:-1]):
        code = _ONLY_CODE.fullmatch(line)
        if code and _name_like(lines[i + 1]) and len(lines[i + 1].split()) >= 2:
            found.append((i, code.group(1), lines[i + 1]))
    return found


def read_courses(pages: list[str]) -> list[CourseInfo]:
    """Every course a syllabus describes. `pages` is the text of each page."""
    courses: dict[str, CourseInfo] = {}
    words: dict[str, Counter[str]] = {}
    current: str | None = None  # the course the pages are about until the next one starts
    for page in pages:
        lines = [ln.strip() for ln in plain(page).splitlines() if ln.strip()]
        labelled = _labelled(lines)
        for at, raw, name in labelled or _rows(lines):
            code, name = tidy_code(raw), tidy_name(name)
            if len(name) < 3 or len(courses) >= MAX_COURSES:
                continue
            if code not in courses:
                courses[code] = CourseInfo(code, name, _semester_near(lines, at))
                words[code] = Counter()
        if labelled:
            current = tidy_code(labelled[-1][1])
        if current in words and len(labelled) <= 1:
            words[current] += telling(page)
    for code, course in courses.items():
        course.words = [w for w, _ in words[code].most_common(WORDS_PER_COURSE)]
    return list(courses.values())
