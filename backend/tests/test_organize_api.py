"""End to end through the HTTP API: scan -> review -> edit -> approve -> undo."""

from pathlib import Path

from sqlmodel import select

from contextos import llm
from contextos.models import Document, Task, TaskStatus
from tests.makefiles import make_pdf


def _plan_by_name(client) -> dict[str, dict]:
    return {d["filename"]: d for d in client.get("/api/organize/plan").json()}


def test_full_organise_flow(client, settings, session):
    inbox: Path = settings.watch_dirs[0]
    client.post("/api/subjects", json={"name": "Database Management Systems",
                                       "code": "BCS403", "aliases": ["DBMS"], "semester": "4"})
    make_pdf(inbox / "DBMS_Assignment_2.pdf",
             "Assignment 2: Transactions\nLast date of submission: 28/12/2099")
    make_pdf(inbox / "dbms_module1_notes.pdf", "Module 1 Introduction to databases")
    make_pdf(inbox / "random.pdf", "nothing recognisable here at all")

    status = client.post("/api/organize/scan?wait=true").json()
    assert status["report"]["new"] == 3 and status["report"]["left"] == 1
    assert status["pending"] == 2

    plan = _plan_by_name(client)
    a = plan["DBMS_Assignment_2.pdf"]
    assert a["destination"] == "Sem 4/Database Management Systems/Assignments/DBMS Assignment 2.pdf"
    assert a["reason"] == "“DBMS” in its name"
    assert a["deadlines"][0]["status"] == "suggested"

    # Nothing in the third one says college work: it stays where it is, and Kubo says so.
    left = client.get("/api/organize/plan?status=skipped").json()
    assert [(d["filename"], d["left_by"], d["reason"]) for d in left] == [
        ("random.pdf", "kubo", "nothing in it says college work")]

    # Nothing has moved yet - the plan is a dry run.
    assert (inbox / "DBMS_Assignment_2.pdf").exists()
    assert not settings.library_root.exists()

    # Saying what it is brings it into the plan; a new subject gets created on the fly.
    edited = client.patch(f"/api/organize/documents/{left[0]['id']}",
                          json={"subject": "Maths", "doc_type": "notes", "semester": "Sem 1"})
    assert edited.json()["destination"] == "Sem 1/Maths/Notes/Random.pdf"
    assert edited.json()["classified_by"] == "you" and edited.json()["status"] == "planned"

    ids = [d["id"] for d in client.get("/api/organize/plan").json()]
    assert len(ids) == 3
    moved = client.post("/api/organize/apply", json={"document_ids": ids}).json()
    assert sorted(moved["moved"]) == sorted(ids)
    assert list(inbox.iterdir()) == []
    assert (settings.library_root / "Sem 1" / "Maths" / "Notes" / "Random.pdf").exists()

    files = client.get("/api/files").json()
    assert files["total"] == 3 and len(files["items"]) == 3
    assert client.get("/api/organize/status").json()["pending"] == 0

    # A rescan must not pick the organised files up again.
    assert client.post("/api/organize/scan?wait=true").json()["report"]["new"] == 0

    batch = client.get("/api/organize/batches").json()[0]
    assert batch["count"] == 3 and not batch["undone"]
    client.post(f"/api/organize/undo/{batch['batch_id']}")
    assert sorted(p.name for p in inbox.iterdir()) == sorted(
        ["DBMS_Assignment_2.pdf", "dbms_module1_notes.pdf", "random.pdf"])
    assert client.get("/api/organize/batches").json()[0]["undone"] is True

    tasks = session.exec(select(Task)).all()
    assert len(tasks) == 1 and tasks[0].status == TaskStatus.suggested


def test_duplicates_are_reported_not_imported(client, settings):
    inbox = settings.watch_dirs[0]
    make_pdf(inbox / "notes.pdf", "same content")
    (inbox / "notes (1).pdf").write_bytes((inbox / "notes.pdf").read_bytes())
    report = client.post("/api/organize/scan?wait=true").json()["report"]
    assert report["new"] == 1
    assert [Path(d["path"]).name for d in report["duplicates"]] == ["notes (1).pdf"]


def test_original_is_kept_when_its_own_name_has_a_number(client, settings):
    inbox = settings.watch_dirs[0]
    make_pdf(inbox / "Module3_final(2).pdf", "same content")
    (inbox / "Module3_final(2) (1).pdf").write_bytes((inbox / "Module3_final(2).pdf").read_bytes())
    report = client.post("/api/organize/scan?wait=true").json()["report"]
    assert [Path(d["path"]).name for d in report["duplicates"]] == ["Module3_final(2) (1).pdf"]


def test_subject_learns_its_semester_and_earlier_files_follow(client, settings):
    from tests.test_classify import FakeLLM

    replies = iter([
        {"doc_type": "lab", "subject": "Computer Networks", "title": "CN Lab Manual"},
        {"doc_type": "question_paper", "subject": "Computer Networks", "title": "CN Test 1",
         "semester": "Sem 5"},
    ])

    class Sequenced(FakeLLM):
        def complete_json(self, prompt, schema, **kw):
            self.reply = next(replies)
            return super().complete_json(prompt, schema, **kw)

    llm.set_llm(Sequenced({}))
    inbox = settings.watch_dirs[0]
    make_pdf(inbox / "a_unclear.pdf", "experiment one, simulate a network")  # no semester
    make_pdf(inbox / "b_unclear.pdf", "internal test, semester five")          # says Sem 5
    client.post("/api/organize/scan?wait=true")
    destinations = sorted(d["destination"] for d in client.get("/api/organize/plan").json())
    assert destinations == ["Sem 5/Computer Networks/Lab/CN Lab Manual.pdf",
                            "Sem 5/Computer Networks/Question Papers/CN Test 1.pdf"]


def test_skip_and_unskip(client, settings):
    make_pdf(settings.watch_dirs[0] / "DBMS notes.pdf", "x")
    client.post("/api/organize/scan?wait=true")
    doc = client.get("/api/organize/plan").json()[0]
    client.post("/api/organize/skip", json={"document_ids": [doc["id"]]})
    assert client.get("/api/organize/plan").json() == []
    left = client.get("/api/organize/plan?status=skipped").json()
    assert [d["left_by"] for d in left] == ["you"]
    client.post("/api/organize/scan?wait=true")  # a later scan respects that
    assert client.get("/api/organize/plan").json() == []
    client.post("/api/organize/unskip", json={"document_ids": [doc["id"]]})
    back = client.get("/api/organize/plan").json()
    assert [d["destination"] for d in back] == [doc["destination"]]


def test_a_file_brought_back_stays_in_the_plan(client, settings, session):
    """Kubo left it alone and the student disagreed: the next scan doesn't argue."""
    make_pdf(settings.watch_dirs[0] / "invoice from the print shop.pdf", "Invoice no 41")
    client.post("/api/organize/scan?wait=true")
    left = client.get("/api/organize/plan?status=skipped").json()
    assert left[0]["reason"] == "looks like a bill, a receipt or a ticket"
    client.post("/api/organize/unskip", json={"document_ids": [left[0]["id"]]})
    doc = session.get(Document, left[0]["id"])
    doc.sorter = 0  # as if a newer Kubo looked at everything again
    session.add(doc)
    session.commit()
    client.post("/api/organize/scan?wait=true")
    plan = client.get("/api/organize/plan").json()
    assert [(d["filename"], d["left_by"]) for d in plan] == [(left[0]["filename"], None)]


def test_what_kubo_learned_and_the_switch_for_the_ai(client, settings):
    before = client.get("/api/organize/sorter").json()
    assert before == {"learned": None, "ask_ai": True, "ai": None}
    make_pdf(settings.watch_dirs[0] / "DBMS Module 1.pdf", "Introduction to databases")
    client.post("/api/organize/scan?wait=true")
    learned = client.get("/api/organize/sorter").json()["learned"]
    assert (learned["subjects"], learned["files"], learned["courses"]) == (1, 1, 0)

    from tests.test_classify import FakeLLM

    fake = FakeLLM({"doc_type": "notes", "subject": "Physics", "title": "Waves"})
    llm.set_llm(fake)
    assert client.put("/api/organize/sorter", json={"ask_ai": False}).json()["ask_ai"] is False
    make_pdf(settings.watch_dirs[0] / "week two.pdf", "some unclear text about waves, module 2")
    client.post("/api/organize/scan?wait=true")
    assert fake.prompts == []


def test_scan_uses_llm_for_unclear_files(client, settings):
    from tests.test_classify import FakeLLM

    fake = FakeLLM({"doc_type": "question_paper", "subject": "Physics", "title": "Physics 2024"})
    llm.set_llm(fake)
    make_pdf(settings.watch_dirs[0] / "scan0001.pdf", "some unclear text")
    report = client.post("/api/organize/scan?wait=true").json()["report"]
    assert report["used_llm"] == 1
    doc = client.get("/api/organize/plan").json()[0]
    assert doc["destination"] == "General/Physics/Question Papers/Physics 2024.pdf"
    assert doc["classified_by"] == "fake"


def test_subjects_crud(client):
    r = client.post("/api/subjects", json={"name": "OS", "aliases": [" Operating Systems ", ""]})
    assert r.status_code == 201 and r.json()["aliases"] == ["Operating Systems"]
    assert client.post("/api/subjects", json={"name": "os"}).status_code == 409
    sid = r.json()["id"]
    client.put(f"/api/subjects/{sid}", json={"name": "OS", "semester": "third"})
    assert client.get("/api/subjects").json()[0]["semester"] == "Sem 3"
    assert client.delete(f"/api/subjects/{sid}").status_code == 204
    assert client.get("/api/subjects").json() == []


def test_open_refuses_paths_outside_allowed_folders(client, session, tmp_path):
    from contextos.models import Document

    outside = make_pdf(tmp_path / "elsewhere" / "x.pdf", "x")
    doc = Document(sha256="z", original_path=str(outside), current_path=str(outside),
                   filename="x.pdf")
    session.add(doc)
    session.commit()
    assert client.post(f"/api/files/{doc.id}/open").status_code == 403


def test_requests_from_other_sites_are_refused(client):
    assert client.get("/api/health").status_code == 200
    evil_origin = client.post("/api/organize/scan", headers={"origin": "https://evil.example"})
    assert evil_origin.status_code == 403
    rebinding = client.get("/api/health", headers={"host": "evil.example"})
    assert rebinding.status_code == 403
    vite = client.get("/api/health", headers={"origin": "http://localhost:5173"})
    assert vite.status_code == 200
