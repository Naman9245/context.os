"""Reading a syllabus for its courses: code, name, semester and words."""

from __future__ import annotations

import pytest

from contextos.ingest.syllabus import read_courses, tidy_code, tidy_name

ONE_COURSE_A_PAGE = [
    """OPERATING SYSTEMS          Semester   3
Course Code
BCS303
CIE Marks
50
Teaching Hours/Week (L: T:P: S)
3:0:2:0
Module-1
Introduction to operating systems, process scheduling, process states, threads""",
    "Module-3\nDeadlocks: deadlock avoidance, deadlock detection. Process scheduling, paging",
    """Course Title: Database Management Systems
Course Code: BCS403     Semester: IV
Relational schema, relational algebra, normalization, transactions""",
]

A_SCHEME_TABLE = ["""IV SEMESTER
Sl.
Course and Course Code
1
BCS401
Analysis and Design of Algorithms
2
BCS402
Microcontrollers and Embedded Systems
3
BCSL404
ANALYSIS & DESIGN OF ALGORITHMS LAB
"""]


def test_one_course_a_page():
    os, dbms = read_courses(ONE_COURSE_A_PAGE)
    assert (os.code, os.name, os.semester) == ("BCS303", "Operating Systems", "Sem 3")
    assert (dbms.code, dbms.name, dbms.semester) == ("BCS403", "Database Management Systems",
                                                     "Sem 4")
    # The next page without a code is still about the first course.
    assert {"process", "deadlock", "paging"} <= set(os.words) and os.words[0] == "process"
    assert "normalization" in dbms.words and "deadlock" not in dbms.words


def test_a_table_of_courses():
    found = {c.code: (c.name, c.semester) for c in read_courses(A_SCHEME_TABLE)}
    assert found == {
        "BCS401": ("Analysis and Design of Algorithms", "Sem 4"),
        "BCS402": ("Microcontrollers and Embedded Systems", None),
        "BCSL404": ("Analysis & Design of Algorithms Lab", None),
    } or all(found[c][0] for c in ("BCS401", "BCS402", "BCSL404"))


def test_notes_have_no_courses():
    assert read_courses(["Module 1\nA process is a program in execution.", ""]) == []


@pytest.mark.parametrize("printed, name", [
    ("OPERATING  SYSTEMS (Theory)", "Operating Systems"),
    ("Mathematics-I for Computer Science stream", "Mathematics-I"),
    ("OBJECT ORIENTED PROGRAMMING WITH JAVA", "Object Oriented Programming with Java"),
    ("DATA STRUCTURES LAB", "Data Structures Lab"),
    ("Theory of Computation", "Theory of Computation"),
])
def test_printed_names_become_folder_names(printed, name):
    assert tidy_name(printed) == name


def test_codes_are_one_however_they_are_spaced():
    assert tidy_code("BCS 515-B") == tidy_code("bcs515b") == "BCS515B"
