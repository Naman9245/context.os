"""What kind of file it is: notes, a question paper, a project... and whether it is
college work at all.

Each kind has signs. A sign in the file's name says most, then what its folder is
called, then a clear statement in the text ("Time: 3 hrs, Max. Marks: 100"). Words that
turn up anywhere ("submit", "marks") only add a little, so no single one decides.
"""

from __future__ import annotations

import difflib
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from contextos.ingest.names import readable_name
from contextos.ingest.words import plain
from contextos.models import DocType

IMAGES = {".jpg", ".jpeg", ".png"}

IN_NAME = 3.0
PART_IN_NAME = 2.0  # "Module 3": usually notes, but also "Module 3 Assignment"
IN_FOLDER = 1.5
CLEAR_IN_TEXT = 2.0
CLEAR_AGAIN = 0.75
WEAK_IN_TEXT = 0.5


@dataclass(frozen=True)
class Signs:
    name: str  # in the name of the file or its folder
    clear: tuple[str, ...] = ()  # in the text, and enough alone
    weak: tuple[str, ...] = ()  # in the text, and only a hint


SIGNS: dict[DocType, Signs] = {
    DocType.assignment: Signs(
        r"assignments?\b|\bassgn|\bassig\b|\bhomework\b|\bhw\s*\d|\btutorial sheets?\b|"
        r"\bproblem (?:sets?|sheets?)\b|\bpset\b",
        (r"\bassignments?\s*[-–:]*\s*(?:no\.?\s*)?(?:\d|[ivx]+\b|questions?\b)", r"\bhomework\b",
         r"last date (?:of|for) (?:the )?submission"),
        (r"\bassignment\b", r"\bsubmission\b", r"last date", r"due date", r"\bsubmit\b"),
    ),
    DocType.question_paper: Signs(
        r"question\s*(?:papers?|banks?)|\bqps?\b|\bqb\b|model\s+(?:question\s+)?papers?|"
        r"previous year|\bpyqs?\b|\w+year\s?qp\b|\bia\s*-?\s*\d|\b\d\s*ia\b|\bcie\s*\d|\btests?\b|"
        r"internal(?:s| (?:assessment|test|exam))|\bexams?\b|\bmid\s?(?:sem|term)\b|\bend\s?sem|"
        r"scheme (?:and|&) solution|\bquestions\b",
        (r"question (?:paper|bank)", r"degree examination", r"\banswer any\b",
         r"scheme\s*(?:&|and)\s*solution", r"max(?:imum)?\.?\s*marks\s*[:\-]?\s*\d",
         r"time\s*:?\s*\d+(?:\.\d+)?\s*(?:hrs?|hours)", r"tutorial questions",
         r"internal (?:assessment|test)"),
        (r"\busn\b", r"roll\s*no", r"max(?:imum)?\.?\s*marks", r"\bmid[\s-]?(?:sem|term)\b",
         r"end[\s-]?sem"),
    ),
    DocType.lab: Signs(
        r"\w*(?<!col)(?<!\bs)labs?\b|laboratory|\bpracticals?\b|\bviva\b",
        (r"lab(?:oratory)? (?:manual|record)", r"list of (?:experiments|programs)"),
        (r"\blab\b", r"laboratory", r"experiment\s*(?:no|\d)", r"\bprogram\s*\d", r"\bpractical\b",
         r"\bviva\b"),
    ),
    DocType.syllabus: Signs(
        r"syllabus|\w*syll\b|curriculum|scheme of (?:teaching|study|examination)",
        (r"scheme of (?:teaching|examination|studies)", r"teaching hours\s*/\s*week",
         r"course (?:learning )?objectives", r"\bsyllabus\b"),
        (r"course outcomes", r"\bcredits\b", r"\bcie marks\b", r"\bsee marks\b", r"curriculum",
         r"teaching hours", r"course (?:title|code)"),
    ),
    DocType.notice: Signs(
        r"\bnotice\b|\bcircular\b|time\s?table|academic calendar|exam(?:ination)? schedule",
        (r"\bhereby (?:informed|notified)\b", r"^\s*(?:notice|circular)\b", r"circular no"),
        (r"\bnotice\b", r"all (?:the )?students", r"\binformed\b", r"\bregistrar\b",
         r"\bprincipal\b", r"time\s*table"),
    ),
    DocType.slides: Signs(r"\bppts?\b|\bslides?\b|\bpresentation\b"),
    DocType.project: Signs(
        r"\b(?:mini|major|final year)?\s?projects?\b(?! management)|\bsynopsis\b|"
        r"(?<!lab )(?<!test )(?<!practical )(?<!medical )(?<!blood )\breports?\b|\w{6,}report\b",
        (r"\bproject report\b", r"\bmini[\s-]project\b",
         r"submitted in partial ful+fil+ment"),
        (r"\bproject work\b", r"\bbonafide\b", r"literature survey", r"system requirements?",
         r"future (?:scope|enhancement)"),
    ),
    DocType.research: Signs(
        r"research papers?|\bjournals?\b|\bieee\b|\bresearch\b",
        (r"\bdoi\b[\s:.]", r"\be?-?issn\b", r"\barxiv\b", r"\bjournal of\b",
         r"corresponding author", r"proceedings of the"),
        (r"\babstract\b", r"\bkeywords\b", r"\bet al\b", r"\breferences\b"),
    ),
    DocType.notes: Signs(
        r"\bnotes?\b|text\s?book|\bhand\s?book\b|\bbook\b|\bformul|\bhandwritten\b|\blectures?\b|"
        r"cheat\s?sheet|\brevision\b|\bstudy material\b",
        (),
        (r"\bnotes\b", r"\bmodule\s*[-:]?\s*\d", r"\bunit\s*[-:]?\s*\d", r"\bchapter\s*[-:]?\s*\d",
         r"introduction to", r"\bformulae?\b", r"handbook"),
    ),
}
_PART = re.compile(r"\b(?:mod(?:ule)?s?|units?|ch(?:ap(?:ter)?s?)?)\s*[-:]?\s*\d", re.I)
_NAME = {t: re.compile(s.name, re.I) for t, s in SIGNS.items()}
_CLEAR = {t: [re.compile(p, re.I | re.M) for p in s.clear] for t, s in SIGNS.items()}
_WEAK = {t: [re.compile(p, re.I) for p in s.weak] for t, s in SIGNS.items()}

# Long words people misspell in names: "asignment", "sylabus", "labortory".
_SPELLED = ("assignment", "assignments", "question", "questions", "syllabus", "laboratory",
            "previous", "textbook", "project", "projects", "notes")


def _spelled(name: str) -> str:
    out = []
    for word in name.split():
        if len(word) >= 6 and word.isalpha() and word.lower() not in _SPELLED:
            near = difflib.get_close_matches(word.lower(), _SPELLED, 1, 0.82)
            word = near[0] if near else word
        out.append(word)
    return " ".join(out)


def folder_type(folder: str) -> DocType | None:
    """The kind of files a folder's name promises: "asignment" -> assignments."""
    name = _spelled(re.sub(r"[_.\-]+", " ", plain(folder)))
    found = [t for t, p in _NAME.items() if p.search(name)]
    if re.fullmatch(r"\s*(?:papers|modules|units|chapters|books)\s*", name, re.I):
        return DocType.question_paper if "paper" in name.lower() else DocType.notes
    return found[0] if len(found) == 1 else None


def classify_type(filename: str, text: str, folders: tuple[str, ...] = (),
                  ) -> tuple[DocType, float]:
    """(kind, how sure: 0 to 1). `folders` run from the watched folder to the file's own."""
    suffix = Path(filename).suffix.lower()
    name = _spelled(plain(readable_name(filename)))
    head = plain(text[:3000])
    scores: dict[DocType, float] = defaultdict(float)
    for doc_type in SIGNS:
        if _NAME[doc_type].search(name):
            scores[doc_type] += IN_NAME
        clear = sum(1 for p in _CLEAR[doc_type] if p.search(head))
        if clear:
            scores[doc_type] += CLEAR_IN_TEXT + CLEAR_AGAIN * (clear - 1)
        scores[doc_type] += WEAK_IN_TEXT * min(3, sum(1 for p in _WEAK[doc_type] if p.search(head)))
    if _PART.search(name):
        scores[DocType.notes] = max(scores[DocType.notes], PART_IN_NAME)
    for folder in reversed(folders):
        promised = folder_type(folder)
        if promised is not None:
            scores[promised] += IN_FOLDER
            break
    if suffix == ".pptx":
        scores[DocType.slides] += 4
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    (best, top), (_, second) = ranked[0], ranked[1]
    if top < 1:
        return DocType.other, 0.1  # one weak word says nothing
    sure = top / (top + 1.5)
    if top - second < 1:  # two kinds look equally likely
        sure *= 0.65
    return best, round(sure, 2)


# -- a finished copy ------------------------------------------------------------------------

_SOLVED_NAME = re.compile(r"\b(?:answers?|ans|solutions?|solved|completed|submitted)\b", re.I)
_SOLVED_TEXT = re.compile(
    r"questions? (?:and|&) answers|\bsolutions?\s*:|"
    # "USN: 1XY23CS045": the student already wrote their number on it.
    r"\b(?:usn|roll\s*(?:no|number)|reg(?:istration|ister)?\s*(?:no|number)|"
    r"enrol?l?ment\s*(?:no|number))\b\W{0,4}(?=[A-Z0-9]{0,11}\d)[A-Z0-9]{5,12}\b", re.I)


def is_solved(filename: str, text: str) -> bool:
    """An assignment that is already answered: nobody needs to be asked when it is due."""
    return bool(_SOLVED_NAME.search(readable_name(filename))
                or _SOLVED_TEXT.search(plain(text[:1500])))


# -- not college work -----------------------------------------------------------------------

# (what it looks like, in its name, in its text). Kubo leaves these where they are, and
# never sends them to the AI.
_PRIVATE = [(what, re.compile(name, re.I), re.compile(text, re.I)) for what, name, text in (
    ("a résumé or a letter",
     r"\bresum[eé]s?\b|\bcurriculum vitae\b|\b(?:cover|offer|appointment|experience|relieving|"
     r"joining) letter\b|\bbio\s?data\b",
     r"curriculum vitae|\bwork experience\b|\bdear (?:hiring|recruit)|career objective"),
    ("a bill, a receipt or a ticket",
     r"\binvoice|\breceipts?\b|\bbills?\b(?! of)|"
     r"\b(?:e-?|train |bus |flight |air |movie )tickets?\b|boarding pass|\bitinerary\b|"
     r"\bbooking\b|\breservation\b|\bchallan\b|\bpayslip|\bsalary\b|\bfees?\b",
     r"\binvoice (?:no|number|date)|amount (?:due|paid|payable)|\bbill to\b|\bpnr\b|"
     r"receipt (?:no|number)|transaction id|\bpassenger\b|\bfee (?:receipt|structure|paid)\b"),
    ("a certificate or an official letter",
     r"\bcertificates?\b|\bbona\s?fide\b",
     r"certificate (?:code|no|number|id|of (?:completion|participation|achievement|"
     r"appreciation))\b|this is to certify that|to whom(?:so ?ever)? it may concern"),
    ("a bank or money paper",
     r"\b(?:bank|account) (?:statement|details|passbook)|\bstatement of account\b|\bloans?\b|"
     r"\bescrow\b|\bemi\b|\bmortgage\b|\binsurance\b|\bincome tax\b|\bitr\b|\bform\s?16\b|"
     r"\b(?:rent(?:al)?|lease|loan|sale) (?:agreement|deed)\b|\bagreement\b",
     r"\bifsc\b|account (?:no|number)\s*[:.]|\bescrow agent\b|\bborrower\b|"
     r"\bpolicy (?:no|number)\b|\bthis agreement is made\b"),
    ("an identity paper",
     r"\baadh?aar\b|\baadhar\b|\bpan\s?card\b|\bpassport\b|driving licen[cs]e|\bvoter\b|"
     r"\bid\s?card\b|birth certificate|\bhall ticket\b|\badmit card\b|marks?\s?cards?\b|"
     r"\bmarksheet",
     r"unique identification authority|permanent account number|\bpassport no\b"),
    ("a medical paper",
     r"\bprescription\b|discharge summary|\bmedical (?:report|bill|certificate|record)|"
     r"\bblood (?:test|report)|\bx-?ray\b|\bmri\b",
     r"\bpatient (?:name|id)\b|\bdiagnosis\b.*\bdoctor\b|\bdischarge summary\b"),
)]


_TO_STUDENTS = re.compile(r"\bstudents?\b|\bsemester\b|\bexaminations?\b|\bregistrar\b|"
                          r"\bprincipal\b|\bhod\b", re.I)


def is_college_notice(doc_type: DocType, sure: float, text: str) -> bool:
    """"All students must pay the exam fee by Friday" is no bill: it holds a deadline."""
    return doc_type == DocType.notice and sure >= 0.7 and bool(_TO_STUDENTS.search(text[:3000]))


def looks_private(filename: str, text: str) -> tuple[str, bool] | None:
    """(what a file that isn't college work seems to be, whether its own name says so):
    ("a bill, a receipt or a ticket", True)."""
    name, head = plain(readable_name(filename)), plain(text[:3000])
    for what, in_name, _ in _PRIVATE:
        if in_name.search(name):
            return what, True
    for what, _, in_text in _PRIVATE:
        if in_text.search(head):
            return what, False
    return None
