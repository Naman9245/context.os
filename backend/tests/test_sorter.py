"""Kubo's own sorter: words, names, kinds, and the evidence it weighs. No files, no AI."""

from __future__ import annotations

from collections import Counter
from datetime import date

import pytest

from contextos.ingest.classify import classify_rules, worth_asking
from contextos.ingest.extract import Extracted
from contextos.ingest.kinds import classify_type, folder_type, is_solved, looks_private
from contextos.ingest.names import clean_title, readable_name, says_little, smart_case
from contextos.ingest.sorter import CourseRef, Knowledge, Place, SubjectRef, Twin
from contextos.ingest.words import key, legible, plain, telling
from contextos.models import DocType

TODAY = date(2026, 12, 22)

COURSES = [
    CourseRef("BCS303", "Operating Systems", "Sem 3", ("process", "thread", "deadlock", "paging")),
    CourseRef("BCS304", "Data Structures and Applications", "Sem 3", ("stack", "queue", "tree")),
    CourseRef("BCS403", "Database Management Systems", "Sem 4", ("relation", "sql", "schema")),
    CourseRef("BMATS101", "Mathematics-I", "Sem 1", ("calculus", "matrix")),
    CourseRef("BMATS201", "Mathematics-II", "Sem 2", ("integral", "vector")),
]


def sort(name: str, text: str = "", knowledge: Knowledge | None = None, **kw):
    return classify_rules(name, Extracted(text, "pdf"), today=TODAY,
                          knowledge=knowledge or Knowledge(courses=COURSES), **kw)


# -- words -------------------------------------------------------------------------------


def test_a_pdfs_odd_letters_are_made_ordinary():
    assert plain("deﬁne memory allocaƟon") == "define memory allocation"
    assert key("Networks & Security") == key("network and security")


def test_words_of_every_exam_paper_tell_nothing():
    assert set(telling("Answer any five questions. Explain normalization with a neat diagram"
                       )) == {"normalization"}


@pytest.mark.parametrize("text, readable", [
    ("Lvaud)on P71vtuplg cdLlnJ 4QL ueqt rnfo tPu]a xz9 kLm wq} aVb bRt qqZ", False),
    ("A process is a program in execution. The operating system keeps a table.", True),
    ("", False),
])
def test_what_a_scan_reader_makes_of_handwriting_is_not_text(text, readable):
    assert legible(text) is readable


# -- names -------------------------------------------------------------------------------


@pytest.mark.parametrize("name, readable", [
    ("Module3_final(2).pdf", "Module 3"),
    ("unit_4_260214_093015.pdf", "unit 4"),
    ("notes-v1.2.pdf", "notes"),
])
def test_readable_name(name, readable):
    assert readable_name(name) == readable


@pytest.mark.parametrize("name, little", [
    ("scan0003.pdf", True), ("88-97.pdf", True), ("IMG_20261014_scan.jpg", True),
    ("Online+7(3)+410-418-(02).pdf", True), ("DBMS module 3.pdf", False),
])
def test_names_that_say_little(name, little):
    assert says_little(name) is little


def test_a_name_typed_in_capitals_is_not_shouted():
    assert smart_case("OPERATING SYSTEM NOTES") == "Operating System Notes"
    assert smart_case("DBMS module 2") == "DBMS Module 2"


def test_titles_from_the_text_and_from_photos():
    assert clean_title("scan0003.pdf", None, "XYZ College\nAssignment - II\n1. Explain",
                       subject_short="DBMS") == "DBMS Assignment II"
    assert clean_title("WhatsApp Image 2026-03-14 at 10.15.30.jpeg", None, "a line of writing",
                       subject_short="Maths", photo=True) == "Maths photo 2026-03-14 10.15.30"
    # Which exam's paper it is stays in the title.
    assert clean_title("Jan-2021 (3).pdf", None, "Question Paper\n1. a)", subject_short="OS"
                       ) == "OS Question Paper Jan 2021"


def test_long_titles_end_at_a_word():
    title = clean_title("A " + "very long name about sorting and searching " * 4 + ".pdf", None, "")
    assert len(title) <= 100 and not title.endswith((" and", " about", "sor"))


# -- kinds -------------------------------------------------------------------------------


@pytest.mark.parametrize("name, text, kind", [
    ("OS asignment 2.pdf", "", DocType.assignment),
    ("dbms qp 2024.pdf", "", DocType.question_paper),
    ("scan12.pdf", "Fourth Semester Degree Examination\nTime: 3 hrs. Max. Marks: 100",
     DocType.question_paper),
    ("OS Lab Manual.pdf", "List of programs", DocType.lab),
    ("hostel management report.docx", "A mini project submitted in partial fulfilment",
     DocType.project),
    ("410-418.pdf", "Journal of Farm Tools\nAbstract\nKeywords\nISSN 1234", DocType.research),
    ("3rd sem syllabus.pdf", "Course objectives", DocType.syllabus),
    ("Module 3.pdf", "", DocType.notes),
    ("unit 2.pptx", "", DocType.slides),
    ("xyz.pdf", "", DocType.other),
])
def test_kinds(name, text, kind):
    assert classify_type(name, text)[0] == kind


def test_a_folder_promises_a_kind():
    assert folder_type("asignment") == DocType.assignment
    assert folder_type("previous_year_papers") == DocType.question_paper
    assert folder_type("dbms") is None
    assert classify_type("a.pdf", "", ("sem 4", "Lab"))[0] == DocType.lab


def test_an_answered_copy_is_solved():
    assert is_solved("DBMS assignment answers.pdf", "")
    assert is_solved("Assignment 2.pdf", "Name: A Student   USN: 1XY23CS045")
    assert not is_solved("Assignment 2.pdf", "Name: ________  USN: ________\n1. Explain ACID")


@pytest.mark.parametrize("name, text, what", [
    ("invoice_41.pdf", "", "a bill, a receipt or a ticket"),
    ("train ticket.pdf", "", "a bill, a receipt or a ticket"),
    ("my resume.pdf", "", "a résumé or a letter"),
    ("scan 7.pdf", "This is to certify that", "a certificate or an official letter"),
    ("rent agreement.pdf", "", "a bank or money paper"),
    ("passport.pdf", "", "an identity paper"),
    ("blood report.pdf", "", "a medical paper"),
])
def test_private_papers_are_recognised(name, text, what):
    assert looks_private(name, text)[0] == what


def test_college_words_are_not_private():
    for name in ("DBMS Module 1.pdf", "Bill of materials.pdf", "OS assignment.pdf"):
        assert looks_private(name, "Explain the process table") is None


# -- which subject ------------------------------------------------------------------------


def test_a_course_code_from_the_syllabus_decides():
    r = sort("BCS303 unit 2.pdf", "stack and queue")
    assert (r.subject, r.semester, r.direct) == ("Operating Systems", "Sem 3", True)
    assert r.reason == "the code BCS303 in its name" and r.confidence > 0.7


def test_several_codes_in_one_text_are_a_list_not_a_subject():
    listed = "Monday BCS303\nTuesday BCS304\nWednesday BCS403"
    timetable = sort("timetable.pdf", listed)
    assert (timetable.subject, timetable.doc_type) == (None, DocType.notice)
    assert sort("week 6.pdf", listed).confidence < 0.6


def test_a_short_name_needs_capitals_in_ordinary_text():
    k = Knowledge(courses=COURSES)
    assert k.find("unit.pdf", "what to do if the os of a phone is old") is None
    assert k.find("OS unit.pdf", "").topic.name == "Operating Systems"


def test_what_something_is_made_with_is_not_its_subject():
    k = Knowledge(courses=COURSES)
    found = k.find("report.docx", "Library management using Python\nA mini project report",
                   project=True)
    assert found is None or found.confidence < 0.6


def test_department_of_mathematics_wrote_it_but_it_is_not_about_maths():
    r = sort("notes.pdf", "Department of Mathematics\nOperating Systems (BCS303)\nModule 1")
    assert r.subject == "Operating Systems"


def test_the_department_on_one_line_does_not_hide_the_course_on_the_next():
    r = sort("scan1.pdf", "XYZ College\nDepartment of Computer Science\n"
                          "Course: Operating Systems\nAssignment - II")
    assert (r.subject, r.title) == ("Operating Systems", "OS Assignment II")


def test_the_semester_of_mathematics_comes_from_the_file():
    """Taught in Sem 1 and Sem 2: the subject alone doesn't say which."""
    assert sort("Maths.pdf", "Mathematics").semester is None
    assert sort("BMATS201 module 3.pdf").semester == "Sem 2"
    assert sort("1st sem maths notes.pdf").semester == "Sem 1"


def test_words_alone_can_tell_a_subject():
    k = Knowledge([SubjectRef(1, "Torts")], examples=[
        (1, Counter({"negligence": 9, "duty": 6, "damage": 5, "plaintiff": 4, "nuisance": 3})),
        (1, Counter({"negligence": 5, "trespass": 4, "damage": 3, "defendant": 3, "duty": 2}))])
    topic, strength, shared = k.compare(Counter({"negligence": 3, "duty": 2, "plaintiff": 2,
                                                 "damage": 2, "defendant": 1}))
    assert topic.name == "Torts" and strength > 0.5 and "negligence" in shared
    assert k.check() == (2, 2) and k.learned_from == 2


def test_the_other_files_in_a_folder_and_its_name_are_evidence():
    k = Knowledge([SubjectRef(1, "Torts")], COURSES)
    beside = Place(("law", "week 3"), (Counter(), Counter({1: 4})), study=True)
    r = sort("scan0004.pdf", "", k, place=beside)
    assert (r.subject, r.reason) == ("Torts", "the other files in “week 3”") and not r.direct
    named = Place(("sem 3", "os"), (Counter(), Counter()), study=True)
    r = sort("scan0004.pdf", "", place=named)
    assert (r.subject, r.semester) == ("Operating Systems", "Sem 3")
    assert r.reason == "your folder “os”"


def test_a_folder_can_name_a_subject_kubo_never_heard_of():
    r = sort("week 1.pdf", "", place=Place(("sem 5", "Horology"), (Counter(), Counter()), True))
    assert (r.subject, r.semester) == ("Horology", "Sem 5")
    # But a folder that only says "assignments" names none.
    r = sort("week 1.pdf", "", place=Place(("sem 5", "assignments"), (Counter(), Counter()), True))
    assert r.subject is None


def test_another_version_of_a_known_file_goes_with_it():
    k = Knowledge([SubjectRef(1, "Torts")])
    r = sort("moot_court_final (2).docx", "", k,
             place=Place(twin=Twin(1, "project", "Moot Court.docx")))
    assert (r.subject, r.doc_type) == ("Torts", DocType.project)
    assert r.reason == "another version of “Moot Court.docx”"


def test_everyday_words_are_only_a_hint():
    """"Marketing" and "history" are courses, and also words in any file's name."""
    r = sort("browsing history.pdf", "")
    assert r.left == "nothing in it says college work"


def test_courses_the_syllabus_keeps_apart_stay_apart():
    k = Knowledge(courses=[CourseRef("EC501", "Signals and Systems", "Sem 5"),
                           CourseRef("EC502", "Digital Signal Processing", "Sem 5"),
                           CourseRef("EC503", "Digital Signal Processing Lab", "Sem 5")])
    assert k.by_code["EC501"] is not k.by_code["EC502"]
    assert k.by_code["EC502"] is k.by_code["EC503"]  # a course and its lab are one subject


def test_the_students_own_names_win():
    k = Knowledge([SubjectRef(7, "Databases", "BCS403", ("DBMS",), "Sem 4")], COURSES)
    r = sort("dbms unit 1.pdf", "", k)
    assert (r.subject, r.topic.subject_id, r.semester) == ("Databases", 7, "Sem 4")
    assert k.yours_in("dbms viva on friday") == 7
    assert k.yours_in("buy milk") is None


# -- what is left alone, and what the AI may see -------------------------------------------


def test_private_and_unknown_files_are_left_alone():
    bill = sort("hostel fees receipt.pdf", "Receipt no 88")
    assert bill.left == "looks like a bill, a receipt or a ticket" and bill.deadlines == []
    assert not worth_asking(bill, "hostel fees receipt.pdf", Extracted("Receipt no 88", "pdf"))
    holiday = sort("goa trip plan.pdf", "beach, food and a boat")
    assert holiday.left == "nothing in it says college work"


def test_a_college_notice_about_fees_is_not_a_bill():
    r = sort("Notice_exam_fee.pdf", "NOTICE\nAll students are hereby informed that the exam fee\n"
                                    "must be paid on or before 04/01/2027.\nRegistrar")
    assert r.left is None and r.doc_type == DocType.notice
    assert [d.due for d in r.deadlines] == [date(2027, 1, 4)]
    # A bank's notice is still private.
    assert sort("loan notice.pdf", "NOTICE\nThe borrower is hereby informed").left


def test_in_a_study_folder_nothing_is_left_alone():
    r = sort("fees.pdf", "", place=Place(("sem 4", "dbms"), (Counter(), Counter()), study=True))
    assert r.left is None and r.subject == "Database Management Systems"


def test_a_picture_needs_more_than_one_sign():
    poster = sort("poster.png", "Learn DBMS in 30 days! Offer ends soon")
    assert poster.left == "looks like a picture with no course in it"
    board = sort("DBMS board.jpg", "relation schema and sql relation schema with keys")
    assert board.left is None and board.subject == "Database Management Systems"


def test_the_ai_is_only_asked_when_there_is_something_to_ask():
    text = Extracted("some unclear words", "pdf")
    unsure = sort("week two.pdf", text.text)
    assert worth_asking(unsure, "week two.pdf", text)
    assert not worth_asking(unsure, "scan0003.pdf", Extracted("", "ocr"))
    assert not worth_asking(unsure, "IMG_1.jpg", Extracted("a few words", "image"))
    sure = sort("BCS303 notes.pdf")
    assert not worth_asking(sure, "BCS303 notes.pdf", text)
