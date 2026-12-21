"""What a file's name says, and what to call it: semesters and clean titles."""

from __future__ import annotations

import re
from pathlib import Path

# -- semesters ---------------------------------------------------------------------------

ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
    "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
_SEM_PATTERNS = [
    re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s*sem(?:ester)?\b", re.I),
    re.compile(r"\bsem(?:ester)?\s*[-:]?\s*(\d{1,2}|[ivx]{1,4})\b", re.I),
    re.compile(rf"\b({'|'.join(ORDINALS)})\s+sem(?:ester)?\b", re.I),
    re.compile(r"\b([ivx]{1,4})\s+sem(?:ester)?\b", re.I),
]


def normalise_semester(value: str | None) -> str | None:
    """"5", "V", "fifth", "5th sem", "Semester 5" -> "Sem 5"."""
    if not value:
        return None
    v = value.strip().lower()
    for pattern in _SEM_PATTERNS:
        m = pattern.search(v)
        if m:
            v = m.group(1).lower()
            break
    v = v.removeprefix("sem").removeprefix("ester").strip(" -:")
    n = ORDINALS.get(v) or ROMAN.get(v) or (int(v) if v.isdigit() else None)
    return f"Sem {n}" if n and 1 <= n <= 12 else None


def find_semester(*texts: str) -> str | None:
    for text in texts:
        for pattern in _SEM_PATTERNS:
            m = pattern.search(text)
            if m:
                sem = normalise_semester(m.group(1))
                if sem:
                    return sem
    return None


# -- names and titles ----------------------------------------------------------------------

_MONTHS = ("jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
           "sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?")
# Names made only of camera/scanner words and numbers say nothing about the content:
# "IMG_20261014_scan", "CamScanner 10-14-2026", "WhatsApp Image 2026-10-12 at 10.30".
_JUNK_NAME = re.compile(
    r"^(?:img|image|scanned|scanner|scan|document|docscanner|doc|file|download|untitled|"
    rf"camscanner|adobe|whatsapp|pdf|new|print|screenshot|photo|page|from|at|wa|am|pm|{_MONTHS}|"
    r"[\s\d\-_.()+,]|(?<=\d)[0-9a-f]+\b)*$", re.I)
# What apps add to a name: "_260214_093015" (a scanner's date and time), "_3fa9c27b"
# (WhatsApp's), "(2)" (a second download).
_ADDED = re.compile(r"(?:\s*\(\d+\)|[_\s-](?:20)?\d{6}[_-]\d{6}|"
                    r"(?<=\d)_(?=[0-9a-f]*\d)[0-9a-f]{8})+$", re.I)


def readable_name(filename: str) -> str:
    """"Module3_final(2).pdf" -> "Module 3"."""
    stem = _ADDED.sub("", Path(filename).stem)
    stem = re.sub(r"[\s_\-]*(?<![A-Za-z0-9])v\d+(?:\.\d+)*(?![A-Za-z0-9])[\s_\-]*", " ", stem,
                  flags=re.I)
    stem = re.sub(r"[_.]+|(?<=\S)-(?=\S)|\s-\s", " ", stem)
    stem = re.sub(r"\b(final|copy|latest|updated|edited)\b", " ", stem, flags=re.I)
    stem = re.sub(r"(?<=[a-z])(?=\d)", " ", stem)  # "module3" -> "module 3", keeps "BCS403"
    return re.sub(r"\s+", " ", stem).strip()


def says_little(filename: str) -> bool:
    """A camera's or a scanner's name, or only numbers: "scan0003.pdf", "88-97.pdf",
    a journal's "Online+7(3)+410-418-(02).pdf"."""
    name = readable_name(filename)
    if _JUNK_NAME.match(name):
        return True
    letters = sum(c.isalpha() for c in name)
    words = re.findall(r"[A-Za-z]{4,}", name)
    return len(words) == 1 and letters < 0.4 * len(name.replace(" ", ""))


SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to",
               "vs", "with"}
# Written in capitals, however the name was typed.
_ACRONYMS = {"ia", "cie", "vtu", "usn", "mcq", "mcqs", "qp", "pyq", "pyqs", "ppt", "pdf", "ieee",
             "ai", "ml", "sql", "html", "css", "uml", "api", "gate", "nptel"}


def smart_case(text: str) -> str:
    """Title Case, but leave acronyms and codes (DBMS, BCS403, iOS) alone. In a name typed
    all in capitals, only what can't be read as a word is an acronym."""
    words = []
    spoken = [w for w in text.split() if w.isalpha()]
    shouted = len(spoken) > 1 and all(w.isupper() for w in spoken)
    for i, w in enumerate(text.split()):
        if w.lower() in _ACRONYMS:
            words.append(w.upper())
        elif any(c.isdigit() for c in w) or (w.isupper() and len(w) <= 6 and not (
                shouted and re.search("[AEIOUY]", w) and len(w) > 1)):
            words.append(w)
        elif w.islower() or w.isupper():
            words.append(w.lower() if i and w.lower() in SMALL_WORDS else w.capitalize())
        else:
            words.append(w)  # deliberate mixed case: "McGraw", "iPhone"
    return " ".join(words)


def term_re(term: str, case_sensitive: bool) -> re.Pattern[str]:
    flags = 0 if case_sensitive else re.I
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", flags)


def _restore_terms(title: str, known_terms: list[str]) -> str:
    """Write the student's own codes and acronyms their way: "dbms" -> "DBMS"."""
    for term in sorted(known_terms, key=len, reverse=True):
        title = term_re(term, case_sensitive=False).sub(term, title)
    return title


# Lines that name the institution, not the document.
_LETTERHEAD = re.compile(
    r"\b(college|university|institute|institution|department|dept\b|school|academy|"
    r"affiliated|accredited|autonomous|campus|www\.|phone|tel\b|e-?mail)|@", re.I)
# Lines that say what the document is: "Assignment - II", "Lab Manual", "Module 3".
_DOC_LINE = re.compile(
    r"\b(?:assignment|tutorial|lab(?:oratory)? (?:manual|record)|experiment|question paper|"
    r"model paper|quiz|notes|syllabus|notice|circular|project report|"
    r"(?:module|unit|chapter)\s*[-–:]?\s*(?:\d+|[ivx]+))\b", re.I)


def _title_from_text(text: str, headings_only: bool = False) -> str | None:
    lines = [ln.strip() for ln in text.splitlines()[:15] if ln.strip()]
    lines = [ln for ln in lines if not _LETTERHEAD.search(ln)]
    for line in lines:
        if _DOC_LINE.search(line) and len(line) <= 60:
            return re.sub(r"\s*[-:–]+\s*", " ", line).strip()
    if headings_only:
        return None
    for line in lines:
        if 3 <= len(line.split()) <= 12 and len(line) <= 90:
            return line
    return None


_STAMP = re.compile(r"(20\d\d)[-_]?([01]\d)[-_]?([0-3]\d)(?:\D+(.*))?$")


def _photo_title(filename: str, about: str | None) -> str:
    """"WhatsApp Image 2026-03-14 at 10.15.30.jpeg" -> "DBMS photo 2026-03-14 10.15.30": its
    place in the order is all a photo's own name tells."""
    title = f"{about} photo" if about else "Photo"
    stem = _ADDED.sub("", Path(filename).stem)
    stamp = _STAMP.search(stem)
    if not stamp:
        numbers = re.sub(r"[^\d]+", " ", stem).strip()
        return f"{title} {numbers}".strip()
    rest = " ".join(re.findall(r"\d[\w.]*", stamp.group(4) or ""))
    return f"{title} {stamp[1]}-{stamp[2]}-{stamp[3]} {rest}".strip()


_WHEN = re.compile(rf"\b({_MONTHS})[\s\-_.]*(20\d\d)\b", re.I)


def _shorten(title: str, most: int = 100) -> str:
    """Cut at a word, and never end on "and"."""
    if len(title) <= most:
        return title
    words = title[:most].rsplit(" ", 1)[0].split()
    while len(words) > 1 and words[-1].lower() in SMALL_WORDS:
        words.pop()
    return " ".join(words)


def clean_title(filename: str, meta_title: str | None, text: str,
                known_terms: list[str] | None = None, subject_short: str | None = None,
                *, heading: str | None = None, photo: bool = False) -> str:
    """A human title. From the file name when it is meaningful, else metadata, else the text.

    Titles taken from the text get the subject's short name in front when they
    do not mention it, so "Assignment II" becomes "DAA Assignment II". `heading` is the
    biggest line of a PDF's first page. A photo is only named after its text when that
    has a heading: a line of someone's handwriting is no title.
    """
    terms = [t for t in known_terms or [] if len(t) <= 10]
    title = readable_name(filename)
    if title and not says_little(filename):
        return _shorten(_restore_terms(smart_case(title), terms))

    def finish(found: str) -> str:
        found = _restore_terms(smart_case(found), terms)
        if subject_short and subject_short.lower() not in found.lower() \
                and len(found.split()) <= 4:
            found = f"{subject_short} {found}"
        when = _WHEN.search(title)  # "Jan-2021 (3).pdf": which exam's paper it is
        if when and when[2] not in found:
            found = f"{found} {when[1].capitalize()} {when[2]}"
        return _shorten(found)

    if meta_title:
        meta = re.sub(r"^Microsoft (Word|PowerPoint) - ", "", meta_title).strip()
        meta = re.sub(r"\.(docx?|pptx?|pdf)$", "", meta, flags=re.I)
        citation = heading and sum(c.isdigit() for c in meta) >= 8  # "..., 2024, 7(3):410"
        if len(meta) >= 4 and not _JUNK_NAME.match(meta) and not citation:
            return finish(meta)
    from_text = _title_from_text(text, headings_only=photo or bool(heading))
    if from_text or (heading and not photo):
        return finish(from_text or heading)
    if photo:
        return _photo_title(filename, subject_short)[:100]
    # "DocScanner 09-Feb-2026 10-05 AM" -> "Scan 09 Feb 2026"
    title = re.sub(r"\b(?:doc|cam|adobe\s?)\s?(?=scan)", "", title, flags=re.I)
    title = re.sub(r"\bscanner\b", "Scan", title, flags=re.I)
    title = re.sub(r"\s+\d{1,2}\s\d{2}(?:\s\d{2})?\s?[ap]m$", "", title, flags=re.I)
    if title and subject_short:
        return _shorten(f"{subject_short} {smart_case(title)}")  # "DBMS Scan 0003"
    return smart_case(title) if title else Path(filename).stem
