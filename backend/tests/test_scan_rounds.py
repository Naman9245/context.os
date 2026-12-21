"""How a scan decides: what files say themselves, then what the others teach, then the AI."""

from __future__ import annotations

import os
import time
from datetime import date

import pytest
from sqlmodel import select

from contextos.ingest import pipeline
from contextos.ingest.jobs import scan_job
from contextos.ingest.mover import apply_plan
from contextos.ingest.pipeline import look_again, scan
from contextos.models import Course, DocStatus, DocType, Document, DocWords, Subject, Task
from tests.makefiles import make_docx, make_pdf
from tests.test_classify import FakeLLM

SYLLABUS = """OPERATING SYSTEMS
Semester 3
Course Code
BCS303
Process scheduling, threads, deadlocks, paging, virtual memory, semaphores, file systems"""

# About a subject no course list has, so only the student's own files can teach it.
HOROLOGY = ("escapement balance wheel mainspring pallet pinion regulator chronometer bezel "
            "tourbillon hairspring barrel arbor")


@pytest.fixture
def college(settings, tmp_path):
    """A folder the student keeps for studies, next to the downloads."""
    folder = tmp_path / "college"
    folder.mkdir()
    settings.watch_dirs = [settings.watch_dirs[0], folder]
    return folder


def _scan(session, settings, llm=None):
    return scan(session, settings, llm, today=date(2026, 12, 22))


def _by_name(session) -> dict[str, Document]:
    session.expire_all()
    return {d.filename: d for d in session.exec(select(Document)).all()}


def _subject(session, doc: Document) -> str | None:
    return session.get(Subject, doc.subject_id).name if doc.subject_id else None


# -- one scan ------------------------------------------------------------------------------


def test_the_syllabus_is_read_first_and_names_the_codes(session, settings, college):
    make_pdf(college / "BCS303 unit 2.pdf", "Unit 2")
    make_pdf(college / "a" / "syllabus.pdf", SYLLABUS)
    report = _scan(session, settings)
    assert (report.courses, report.errors) == (1, [])
    unit = _by_name(session)["BCS303 unit 2.pdf"]
    assert (_subject(session, unit), unit.semester) == ("Operating Systems", "Sem 3")
    assert unit.reason == "the code BCS303 in its name"
    course = session.get(Course, "BCS303")
    assert course.document_id == _by_name(session)["syllabus.pdf"].id


def test_files_that_say_nothing_follow_the_ones_beside_them(session, settings, college):
    week = college / "sem 3" / "week"
    for i in range(1, 4):
        make_pdf(week / f"OS module {i}.pdf", f"Operating Systems unit {i}")
    make_pdf(week / "scan0004.pdf", "chapter four, continued from page nine " * 3)
    _scan(session, settings)
    scanned = _by_name(session)["scan0004.pdf"]
    assert _subject(session, scanned) == "Operating Systems" and scanned.confidence >= 0.6
    assert scanned.reason == "the other files in “week”" and scanned.semester == "Sem 3"


def test_another_version_of_a_file_goes_with_it(session, settings):
    session.add(Subject(name="Database Management Systems", code="BCS403"))
    session.commit()
    inbox = settings.watch_dirs[0]
    make_docx(inbox / "Hostel_Allocation_Report.docx",
              "Database Management Systems (BCS403)\nA mini project report\nHostel allocation")
    make_docx(inbox / "hostelallocationreport_final (2).docx", "x")
    _scan(session, settings)
    a, b = _by_name(session).values()
    assert _subject(session, a) == _subject(session, b) == "Database Management Systems"
    assert {a.doc_type, b.doc_type} == {DocType.project}


def test_the_ai_is_asked_only_about_what_is_left(session, settings, college):
    make_pdf(college / "DBMS module 1.pdf", "Introduction to databases")
    make_pdf(settings.watch_dirs[0] / "hall ticket.pdf", "Reg no 12, candidate name")
    make_pdf(settings.watch_dirs[0] / "week two.pdf", "some unclear words about waves")
    ai = FakeLLM({"doc_type": "notes", "subject": "Physics", "title": "Waves"})
    seen = []
    report = scan(session, settings, ai, today=date(2026, 12, 22),
                  progress=lambda done, total, name, doing: seen.append((name, doing)))
    assert report.used_llm == 1 and len(ai.prompts) == 1
    assert "week two.pdf" in ai.prompts[0] and "candidate" not in ai.prompts[0]
    assert ("week two.pdf", "ai") in seen and ("hall ticket.pdf", "read") in seen
    docs = _by_name(session)
    assert docs["week two.pdf"].reason == "the AI read its first lines"
    assert docs["hall ticket.pdf"].left_by_kubo
    # Asked once: looking again costs nothing.
    _scan(session, settings, ai)
    assert len(ai.prompts) == 1


def test_one_answer_of_the_ai_settles_the_files_beside_it(session, settings, college):
    for i in range(5):
        make_pdf(college / "tuesdays" / f"handout {i}.pdf", f"some unclear words, part {i}")
    ai = FakeLLM({"doc_type": "notes", "subject": "Physics", "title": "Waves"})
    _scan(session, settings, ai)
    docs = _by_name(session)
    assert {_subject(session, d) for d in docs.values()} == {"Physics"}
    assert len(ai.prompts) < 5


def test_mathematics_is_taught_in_several_semesters(session, settings, college):
    for n, name, code in ((1, "MATHEMATICS-I", "BMATS101"), (2, "MATHEMATICS-II", "BMATS201")):
        make_pdf(college / f"syllabus {n}.pdf", f"{name}\nSemester {n}\nCourse Code\n{code}\nx")
    make_pdf(college / "BMATS101 unit 1.pdf", "x")
    make_pdf(college / "BMATS201 unit 1.pdf", "x")
    make_pdf(college / "maths formulas.pdf", "x")
    _scan(session, settings)
    docs = _by_name(session)
    assert docs["BMATS101 unit 1.pdf"].semester == "Sem 1"
    assert docs["BMATS201 unit 1.pdf"].semester == "Sem 2"
    assert docs["maths formulas.pdf"].semester is None


def test_only_open_assignments_ask_when_they_are_due(session, settings, college):
    make_pdf(college / "OS assignment 1.pdf", "1. Explain paging")
    make_pdf(college / "OS assignment 2 answers.pdf", "1. Paging is")
    old = make_pdf(college / "OS assignment 3.pdf", "1. Explain threads")
    os.utime(old, (time.time() - 90 * 86400,) * 2)
    _scan(session, settings)
    assert [t.title for t in session.exec(select(Task)).all()] == ["OS Assignment 1"]


def test_one_bad_file_does_not_stop_the_scan(session, settings, college, monkeypatch):
    make_pdf(college / "DBMS module 1.pdf", "x")
    make_pdf(college / "OS module 1.pdf", "x")
    real = pipeline.extract

    def broken(path):
        if path.name.startswith("OS"):
            raise RuntimeError("boom")
        return real(path)

    monkeypatch.setattr(pipeline, "extract", broken)
    report = _scan(session, settings)
    assert report.new == 1 and [e["error"] for e in report.errors] == ["boom"]


# -- looking again ---------------------------------------------------------------------------


def _no_reading(monkeypatch):
    def refuse(path):
        raise AssertionError(f"{path.name} was read again")

    monkeypatch.setattr(pipeline, "extract", refuse)


def test_a_syllabus_that_comes_later_settles_older_files(session, settings, college, monkeypatch):
    make_pdf(college / "BXX777 unit 1.pdf", "first unit of the course")
    _scan(session, settings)
    assert _by_name(session)["BXX777 unit 1.pdf"].confidence < 0.6
    make_pdf(college / "syllabus.pdf", "HOROLOGY AND CLOCKS\nSemester 6\nCourse Code\nBXX777\n"
             + HOROLOGY)
    real = pipeline.extract
    monkeypatch.setattr(pipeline, "extract", lambda p: real(p) if "syll" in p.name else 1 / 0)
    report = _scan(session, settings)
    assert (report.new, report.again, report.errors) == (1, 1, [])
    doc = _by_name(session)["BXX777 unit 1.pdf"]
    assert (_subject(session, doc), doc.semester) == ("Horology and Clocks", "Sem 6")


def test_a_better_sorter_looks_at_the_plan_again_without_reading(session, settings, college,
                                                                 monkeypatch):
    make_pdf(college / "OS module 1.pdf", "Operating Systems")
    make_pdf(college / "DBMS module 1.pdf", "x")
    _scan(session, settings)
    docs = _by_name(session)
    mine, old = docs["DBMS module 1.pdf"], docs["OS module 1.pdf"]
    mine.classified_by, mine.title, mine.sorter = "you", "My title", 0
    old.title, old.sorter = "Something wrong", 0
    session.add_all([mine, old])
    session.commit()
    _no_reading(monkeypatch)
    report = _scan(session, settings)
    assert (report.new, report.again, report.unchanged) == (0, 1, 1)
    docs = _by_name(session)
    assert docs["OS module 1.pdf"].title == "OS Module 1"
    assert docs["DBMS module 1.pdf"].title == "My title"  # what the student set stays


def test_an_old_answer_of_the_ai_does_not_keep_a_private_paper_in_the_plan(session, settings):
    make_pdf(settings.watch_dirs[0] / "week two.pdf", "some unclear words about waves")
    _scan(session, settings, FakeLLM({"doc_type": "notes", "subject": "Physics", "title": "W"}))
    doc = _by_name(session)["week two.pdf"]
    # As an older Kubo left it: a bill the AI had put under Physics.
    doc.filename, doc.sorter = "invoice.pdf", 0
    renamed = settings.watch_dirs[0] / "invoice.pdf"
    os.replace(doc.current_path, renamed)
    doc.current_path = str(renamed)
    session.add(doc)
    session.commit()
    _scan(session, settings)
    doc = _by_name(session)["invoice.pdf"]
    assert doc.left_by_kubo and doc.reason == "looks like a bill, a receipt or a ticket"


def test_what_was_read_is_kept_only_while_it_is_needed(session, settings):
    inbox = settings.watch_dirs[0]
    make_pdf(inbox / "OS module 1.pdf", "Operating Systems, processes and threads")
    make_pdf(inbox / "invoice 9.pdf", "Invoice no 9, amount due 300 rupees")
    _scan(session, settings)
    docs = _by_name(session)
    notes, bill = docs["OS module 1.pdf"], docs["invoice 9.pdf"]
    assert "threads" in session.get(DocWords, notes.id).kept["text"]
    # Of a private-looking file nothing is kept, only that it was left alone.
    row = session.get(DocWords, bill.id)
    assert (row.kept, row.words, bill.text_snippet) == (None, {}, "")
    apply_plan(session, [notes.id], settings.library_root)
    _scan(session, settings)
    session.expire_all()
    assert session.get(DocWords, notes.id).kept is None


# -- learning from the student ------------------------------------------------------------------


def test_similar_files_follow_a_correction(client, session, settings):
    inbox = settings.watch_dirs[0]
    words = HOROLOGY.split()
    for i in range(4):
        make_pdf(inbox / f"module {i}.pdf", " ".join(words[i:] + words[:i]))
    make_pdf(inbox / "module 9.pdf", "bread flour yeast oven dough crust butter sugar rolling pin")
    client.post("/api/organize/scan?wait=true")
    plan = {d["filename"]: d for d in client.get("/api/organize/plan").json()}
    assert all(d["subject"] is None for d in plan.values()) and len(plan) == 5
    edited = client.patch(f"/api/organize/documents/{plan['module 0.pdf']['id']}",
                          json={"subject": "Horology"}).json()
    assert edited["also"] == 3 and edited["reason"] is None
    plan = {d["filename"]: d for d in client.get("/api/organize/plan").json()}
    assert [plan[f"module {i}.pdf"]["subject"] for i in range(4)] == ["Horology"] * 4
    assert plan["module 1.pdf"]["reason"].startswith("words like ")
    assert plan["module 9.pdf"]["subject"] is None  # nothing like it
    assert plan["module 0.pdf"]["classified_by"] == "you"


def test_a_correction_speaks_for_its_folder(client, session, settings, college):
    for i in range(3):
        make_pdf(college / "tuesdays" / f"handout {i}.pdf", f"some unclear words, part {i}")
    client.post("/api/organize/scan?wait=true")
    first = _by_name(session)["handout 0.pdf"]
    client.patch(f"/api/organize/documents/{first.id}", json={"subject": "Horology"})
    assert {_subject(session, d) for d in _by_name(session).values()} == {"Horology"}


def test_many_followers_or_a_running_scan_wait_for_the_next_scan(client, session, settings,
                                                                 monkeypatch):
    inbox = settings.watch_dirs[0]
    for i in range(3):
        make_pdf(inbox / f"module {i}.pdf", HOROLOGY + f" part{i}")
    client.post("/api/organize/scan?wait=true")
    ids = [d["id"] for d in client.get("/api/organize/plan").json()]
    asked = []
    monkeypatch.setattr(scan_job, "request", lambda **kw: asked.append(kw))
    monkeypatch.setattr(pipeline, "LOOK_AGAIN_MOST", 1)
    edited = client.patch(f"/api/organize/documents/{ids[0]}", json={"subject": "Horology"}).json()
    assert edited["also"] == 0 and asked == [{}]
    monkeypatch.undo()
    client.post("/api/organize/scan?wait=true")
    assert {_subject(session, d) for d in _by_name(session).values()} == {"Horology"}


def test_a_correction_never_moves_the_students_own_answers(session, settings):
    inbox = settings.watch_dirs[0]
    for i in range(3):
        make_pdf(inbox / f"module {i}.pdf", HOROLOGY + f" part{i}")
    _scan(session, settings)
    horology, baking = Subject(name="Horology"), Subject(name="Baking")
    session.add_all([horology, baking])
    session.commit()
    docs = _by_name(session)
    for name, subject in (("module 0.pdf", horology), ("module 1.pdf", baking)):
        docs[name].subject_id, docs[name].classified_by = subject.id, "you"
        docs[name].confidence = 1.0
        session.add(docs[name])
    session.commit()
    look_again(session, settings, docs["module 0.pdf"])
    assert _subject(session, _by_name(session)["module 1.pdf"]) == "Baking"
    assert all(d.status == DocStatus.planned for d in _by_name(session).values())
