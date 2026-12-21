"""Choosing the folders Kubo looks in: the list, the suggestions, and what is refused."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlmodel import select

from contextos.config import Settings
from contextos.ingest import folders
from contextos.ingest.jobs import scan_job
from contextos.ingest.sorter import Knowledge
from contextos.models import Document
from tests.makefiles import make_pdf


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made-up home folder with college folders between other things."""
    home = tmp_path / "home"
    documents = home / "Documents"
    make_pdf(documents / "sem 4" / "dbms" / "DBMS Module 1.pdf", "Introduction to databases")
    make_pdf(documents / "sem 4" / "DBMS assignment 1.pdf", "1. What is a schema?")
    make_pdf(documents / "Work" / "operating systems" / "OS notes.pdf", "Processes")
    make_pdf(documents / "bank" / "statement.pdf", "account no: 1")
    make_pdf(documents / "holiday" / "goa.pdf", "beach")
    (documents / "sem 6").mkdir()  # nothing in it yet
    make_pdf(home / "Downloads" / "x.pdf", "x")
    monkeypatch.setattr(folders, "_home", lambda: home)
    return home


@pytest.fixture
def scans(monkeypatch):
    """Scans run inline here, so what they did can be looked at."""
    asked = []
    real = scan_job.request
    monkeypatch.setattr(scan_job, "request", lambda **kw: asked.append(1) or real(wait=True))
    return asked


def _names(found) -> list[str]:
    return [f["name"] for f in found]


def test_the_list_starts_with_the_settings_folder(client, settings):
    out = client.get("/api/folders").json()
    assert [f["path"] for f in out["folders"]] == [str(settings.watch_dirs[0])]
    assert out["library"] == str(settings.library_root) and not out["chosen"]


def test_study_folders_are_suggested_and_private_ones_are_not(client, home):
    found = client.get("/api/folders/suggestions").json()
    assert _names(found) == ["sem 4", "operating systems"]  # the fullest first
    assert [f["files"] for f in found] == [2, 1]


@pytest.mark.parametrize(("name", "study"), [
    ("sem 4", True), ("3rd sem", True), ("OS", True), ("os_lab", True), ("DBMS module 2", True),
    ("dbms-notes", True), ("maths", True), ("question papers", True), ("research paper", True),
    ("Lab manuals", True), ("B.Tech", True),
    ("Electronic Arts", False), ("ai money manager", False), ("presentation", False),
    ("Photos", False), ("bank", False), ("fees receipts", False), ("chemistry memes", False),
])
def test_which_folder_names_look_like_studies(name, study):
    assert folders.is_study_name(name, Knowledge([])) is study


def test_choosing_folders_scans_them_and_moves_nothing(client, settings, home, scans, session):
    sem4 = home / "Documents" / "sem 4"
    r = client.put("/api/folders", json={"folders": [str(sem4)]})
    assert r.status_code == 200 and _names(r.json()["folders"]) == ["sem 4"]
    assert r.json()["chosen"]
    assert settings.watch_dirs == [sem4.resolve()] and scans == [1]
    plan = client.get("/api/organize/plan").json()
    assert {d["subject"] for d in plan} == {"Database Management Systems"}
    assert {d["semester"] for d in plan} == {"Sem 4"}
    assert (sem4 / "DBMS assignment 1.pdf").exists() and not settings.library_root.exists()
    # What is in the list isn't suggested again, nor is anything inside it.
    assert _names(client.get("/api/folders/suggestions").json()) == ["operating systems"]


def test_the_choice_outlives_a_restart(client, settings, home, scans, session):
    client.put("/api/folders", json={"folders": [str(home / "Documents" / "sem 4")]})
    fresh = Settings(_env_file=None, data_dir=settings.data_dir, watch_dirs=[home / "Downloads"])
    folders.use_saved(session, fresh)
    assert [p.name for p in fresh.watch_dirs] == ["sem 4"]


def test_a_folder_taken_off_the_list_leaves_the_plan_and_can_come_back(
        client, settings, home, scans, session):
    sem4, work = home / "Documents" / "sem 4", home / "Documents" / "Work"
    client.put("/api/folders", json={"folders": [str(sem4), str(work)]})
    before = client.get("/api/organize/plan").json()
    assert len(before) == 3
    client.put("/api/folders", json={"folders": [str(work)]})
    assert [d["filename"] for d in client.get("/api/organize/plan").json()] == ["OS notes.pdf"]
    assert client.get("/api/organize/plan?status=skipped").json() == []  # not "left alone"
    client.put("/api/folders", json={"folders": [str(work), str(sem4)]})
    after = client.get("/api/organize/plan").json()
    assert {d["destination"] for d in after} == {d["destination"] for d in before}
    assert len(session.exec(select(Document)).all()) == 3


def test_a_missing_folder_may_stay_in_the_list(client, settings, home, scans):
    """A USB stick that isn't in now: say so, and keep it."""
    gone = settings.watch_dirs[0]
    gone.rmdir()
    r = client.put("/api/folders", json={"folders": [str(gone), str(home / "Downloads")]})
    assert [(f["name"], f["missing"]) for f in r.json()["folders"]] == [
        ("inbox", True), ("Downloads", False)]


def test_folders_that_are_refused(client, settings, home, scans):
    library = settings.library_root
    (library / "Sem 4").mkdir(parents=True)
    root = Path(home.anchor)
    for path, why in [(root, "too much"), (home, "too much"), (home.parent, "too much"),
                      (library / "Sem 4", "library"), (home / "nowhere", "no folder"),
                      (Path("relative"), "no folder")]:
        r = client.put("/api/folders", json={"folders": [str(path)]})
        assert r.status_code == 422 and why in r.json()["detail"], path
    assert settings.watch_dirs[0].name == "inbox" and scans == []


def test_the_computers_own_folders_are_refused(tmp_path, monkeypatch):
    system = tmp_path / "Windows"
    (system / "System32").mkdir(parents=True)
    monkeypatch.setattr(folders, "_system_folders", lambda: [system])
    with pytest.raises(folders.FolderProblem, match="own programs"):
        folders.check(system / "System32", tmp_path / "library")


def test_picking_a_folder_by_hand(client, home):
    start = client.get("/api/folders/inside").json()
    assert _names(start) == ["Documents", "Downloads", "home"]
    inside = client.get("/api/folders/inside", params={"path": start[0]["path"]}).json()
    assert _names(inside) == ["bank", "holiday", "sem 4", "sem 6", "Work"]
    assert client.get("/api/folders/inside", params={"path": str(home / "no")}).status_code == 404


def test_too_many_folders(client, home, scans):
    many = []
    for i in range(folders.MOST + 1):
        path = home / "Documents" / f"unit {i}"
        path.mkdir()
        many.append(str(path))
    assert client.put("/api/folders", json={"folders": many}).status_code == 422
