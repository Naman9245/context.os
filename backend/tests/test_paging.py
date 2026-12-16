"""F0.9: the Files list is paged, searched and ordered on the server."""

from contextos.models import DocStatus, DocType, Document, Subject


def add_docs(session):
    os_ = Subject(name="Operating Systems", color="#111111")
    cn = Subject(name="Computer Networks", color="#222222")
    session.add_all([os_, cn])
    session.commit()
    rows = [
        ("Sem 10", os_, "Paging notes", DocType.notes),
        ("Sem 2", cn, "TCP slides", DocType.slides),
        ("Sem 2", os_, "Deadlock 50% done", DocType.notes),
        ("Sem 2", os_, "Scheduling", DocType.assignment),
        (None, None, "Random scan", DocType.other),
        ("Sem 2", None, "Loose handout", DocType.notes),
    ]
    for i, (sem, subject, title, kind) in enumerate(rows):
        session.add(Document(sha256=f"h{i}", original_path=f"/in/{i}.pdf",
                             current_path=f"/lib/{i}.pdf", filename=f"file_{i}.pdf",
                             title=title, semester=sem, doc_type=kind,
                             subject_id=subject.id if subject else None,
                             status=DocStatus.organized))
    session.add(Document(sha256="planned", original_path="/in/p.pdf", current_path="/in/p.pdf",
                         filename="planned.pdf", title="Not organised yet",
                         status=DocStatus.planned))
    session.commit()


def titles(page):
    return [d["title"] for d in page["items"]]


def test_sem_2_comes_before_sem_10_and_general_last(client, session):
    add_docs(session)
    page = client.get("/api/files").json()
    assert page["total"] == 6
    assert titles(page) == ["TCP slides", "Deadlock 50% done", "Scheduling", "Loose handout",
                            "Paging notes", "Random scan"]
    assert [(g["semester"], g["subject"], g["count"]) for g in page["groups"]] == [
        ("Sem 2", "Computer Networks", 1), ("Sem 2", "Operating Systems", 2),
        ("Sem 2", None, 1), ("Sem 10", "Operating Systems", 1), (None, None, 1)]


def test_pages_with_offset_and_limit(client, session):
    add_docs(session)
    first = client.get("/api/files?limit=4").json()
    rest = client.get("/api/files?limit=4&offset=4").json()
    assert len(first["items"]) == 4 and titles(rest) == ["Paging notes", "Random scan"]
    assert first["total"] == rest["total"] == 6
    counts_only = client.get("/api/files?limit=0").json()
    assert counts_only["items"] == [] and counts_only["total"] == 6


def test_search_titles_file_names_and_subjects(client, session):
    add_docs(session)
    assert titles(client.get("/api/files?q=tcp").json()) == ["TCP slides"]
    assert titles(client.get("/api/files?q=file_5").json()) == ["Loose handout"]
    assert client.get("/api/files?q=networks").json()["total"] == 1
    # % and _ are searched for, not wildcards.
    assert titles(client.get("/api/files?q=50%25").json()) == ["Deadlock 50% done"]
    assert client.get("/api/files?q=e_s").json()["total"] == 0


def test_filter_by_subject_type_and_unsorted(client, session):
    add_docs(session)
    page = client.get("/api/files?subject=Operating Systems").json()
    assert titles(page) == ["Deadlock 50% done", "Scheduling", "Paging notes"]
    assert titles(client.get("/api/files?subject=Unsorted").json()) == [
        "Loose handout", "Random scan"]
    assert titles(client.get("/api/files?doc_type=slides").json()) == ["TCP slides"]
    assert client.get("/api/files?doc_type=nonsense").status_code == 422
