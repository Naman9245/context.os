"""Build a big library to measure speed against (F0.9): four years of downloads.

    .venv/bin/python scripts/make_big_fixture.py /tmp/contextos-big

Writes DATA/contextos.db with 10,000 organised documents in 40 subjects and 8
semesters, 1,000 assignments (some with to-do steps), 5,000 chat messages and
2,000 event-log entries. Only the database is written: the files it lists do
not exist on disk, which is enough to measure lists and searches. Then run

    .venv/bin/python scripts/bench.py /tmp/contextos-big

or point a server at it: DATA_DIR=/tmp/contextos-big ... contextos serve
"""

from __future__ import annotations

import hashlib
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

COURSES = [
    "Engineering Mathematics", "Engineering Physics", "Engineering Chemistry",
    "Basic Electrical Engineering", "Programming in C", "Engineering Graphics",
    "Data Structures", "Digital Logic Design", "Discrete Mathematics",
    "Computer Organization", "Object Oriented Programming", "Operating Systems",
    "Database Management Systems", "Design and Analysis of Algorithms",
    "Computer Networks", "Theory of Computation", "Software Engineering",
    "Microprocessors", "Compiler Design", "Artificial Intelligence",
    "Machine Learning", "Web Technologies", "Cloud Computing", "Cryptography",
    "Computer Graphics", "Distributed Systems", "Data Mining", "Internet of Things",
    "Natural Language Processing", "Deep Learning", "Big Data Analytics",
    "Mobile Application Development", "Information Retrieval", "Blockchain",
    "Human Computer Interaction", "Embedded Systems", "Probability and Statistics",
    "Professional Ethics", "Environmental Studies", "Project Management",
]
TOPICS = ["Introduction", "Fundamentals", "Normalization", "Scheduling", "Paging", "Sorting",
          "Graphs", "Trees", "Hashing", "Recursion", "Transactions", "Concurrency",
          "Routing", "Security", "Testing", "Optimization", "Parsing", "Regression",
          "Clustering", "Neural Networks"]
TYPES = ["notes"] * 5 + ["slides"] * 3 + ["assignment", "question_paper", "lab", "syllabus",
                                          "notice", "other"]
KINDS = {"notes": "Notes", "slides": "Slides", "assignment": "Assignment",
         "question_paper": "Question Paper", "lab": "Lab Manual", "syllabus": "Syllabus",
         "notice": "Notice", "other": "Document"}
PALETTE = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#a855f7", "#14b8a6",
           "#ec4899"]
ASKS = ["what's due this week", "open spotify", "play lofi on youtube", "open my dbms notes",
        "search black holes on wikipedia", "what can you do", "mark the os assignment done",
        "explain deadlocks", "what time is it", "organise my files"]


def main(out: Path) -> None:
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty: give a new folder")
    out.mkdir(parents=True, exist_ok=True)
    library = out / "Library"

    from sqlalchemy import insert
    from sqlmodel import Session

    from contextos import db
    from contextos.config import Settings, set_settings
    from contextos.models import ChatMessage, Document, Event, Subject, Task, TaskStep

    set_settings(Settings(_env_file=None, data_dir=out, library_root=library,
                          watch_dirs=[out / "Downloads"], llm_provider="none"))
    engine = db.get_engine()
    db.init_db(engine)
    rng = random.Random(403)
    now = datetime.now(UTC)
    today = datetime.now().replace(hour=23, minute=59, second=0, microsecond=0)

    subjects = []
    for i, name in enumerate(COURSES):
        semester = f"Sem {i // 5 + 1}"
        subjects.append({"id": i + 1, "name": name, "code": f"BCS{100 + i * 7}",
                         "aliases": [], "semester": semester, "color": PALETTE[i % len(PALETTE)]})

    documents = []
    for n in range(10_000):
        s = subjects[n % len(subjects)]
        kind = rng.choice(TYPES)
        title = f"{s['name']} {KINDS[kind]} - {rng.choice(TOPICS)} {n // 40 + 1}"
        filename = f"{s['code']}_{KINDS[kind].replace(' ', '_')}_{n}.pdf"
        path = library / s["semester"] / s["name"] / KINDS[kind] / filename
        documents.append({
            "id": n + 1, "sha256": hashlib.sha256(f"doc-{n}".encode()).hexdigest(),
            "original_path": str(out / "Downloads" / filename), "current_path": str(path),
            "planned_path": str(path), "filename": filename, "size_bytes": 200_000 + n,
            "mtime": 0.0, "doc_type": kind, "subject_id": s["id"], "title": title,
            "semester": s["semester"], "confidence": 0.9, "extraction": "pdf",
            "classified_by": "rules", "text_snippet": "", "status": "organized",
            "created_at": now, "updated_at": now,
        })

    tasks, steps = [], []
    statuses = ["todo"] * 600 + ["done"] * 200 + ["suggested"] * 150 + ["dismissed"] * 50
    for n, status in enumerate(statuses):
        s = subjects[n % len(subjects)]
        due = today + timedelta(days=rng.randint(-20, 60))
        tasks.append({
            "id": n + 1, "title": f"{s['name']} Assignment {n // 40 + 1}", "notes": None,
            "subject_id": s["id"], "due_at": None if status == "suggested" and n % 3 == 0 else due,
            "source": "extracted", "source_document_id": None, "status": status,
            "created_at": now, "completed_at": now if status == "done" else None,
            "reminded_days": None,
        })
        if n % 3 == 0:
            steps += [{"task_id": n + 1, "text": f"Answer question {q}", "done": q == 1,
                       "position": q, "written_by": "rules"} for q in range(1, 4)]

    messages = []
    for n in range(5_000):
        user = n % 2 == 0
        messages.append({
            "role": "user" if user else "kubo",
            "text": ASKS[(n // 2) % len(ASKS)] if user else "Here you go! " * 3,
            "payload": None if user else {"actions": [], "task_ids": [], "doc_ids": [],
                                           "suggestions": [], "by": "rules"},
            "created_at": now - timedelta(minutes=5_000 - n),
        })

    events = [{
        "at": now - timedelta(hours=2_000 - n), "source": "typed", "text": ASKS[n % len(ASKS)],
        "route": "rules", "intent": "list_tasks", "actions": [], "outcome": "ok",
        "total_ms": 12.0, "stages": [{"stage": "rules", "ms": 0.4}], "ai_requests": 0,
    } for n in range(2_000)]

    with Session(engine) as session:
        for model, rows in ((Subject, subjects), (Document, documents), (Task, tasks),
                            (TaskStep, steps), (ChatMessage, messages), (Event, events)):
            session.execute(insert(model), rows)
        session.commit()
    engine.dispose()
    print(f"wrote {len(documents):,} documents in {len(subjects)} subjects, {len(tasks):,} "
          f"tasks, {len(messages):,} chat messages and {len(events):,} events to "
          f"{out / 'contextos.db'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).expanduser().resolve())
