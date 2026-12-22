"""Which folders Kubo looks in for files, chosen in the app.

The list lives in the database. Until the student chooses, it is WATCH_DIRS (Downloads).
Kubo suggests the folders whose names look like studies ("sem 4", "dbms", "question
papers"), and refuses the ones that would make it read a whole computer.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from sqlmodel import Session

from contextos.config import Settings
from contextos.ingest.kinds import looks_private
from contextos.ingest.names import find_semester
from contextos.ingest.scanner import SKIP_DIRS, walk
from contextos.ingest.sorter import Knowledge
from contextos.models import Setting

SETTING = "folders"
MOST = 40  # folders in the list
COUNT_TO = 500  # files counted in a folder before saying "500+"

_STUDY = re.compile(
    r"\b(?:college|university|stud(?:y|ies)|sem(?:ester)?s?|notes|syllabus|exams?|lectures?|"
    r"class(?:es)?|course(?:s|work)?|school|b\.?\s?tech|m\.?\s?tech|bca|mca|bba|mba|b\.?sc|m\.?sc|"
    r"b\.?com|mbbs|engineering|vtu|academics?|assignments?|question papers?|textbooks?|"
    r"lab (?:manuals?|records?)|practicals?|pyqs?|previous years?|research papers?)\b", re.I)
# What may stand next to a subject in the name of its folder: "os lab", "DBMS module 2".
_BESIDE = re.compile(
    r"(?:labs?|theory|units?|modules?|chapters?|papers?|books?|pdfs?|ppts?|slides|projects?|mini|"
    r"files?|folder|new|old|final|my|and|of|the|&|\d+\w{0,2}|[ivx]+|\s)*", re.I)


class FolderProblem(ValueError):
    """Why a folder can't be used, in words for the student."""


@dataclass
class Folder:
    path: str
    name: str
    files: int = 0
    watched: bool = False


# -- the list ------------------------------------------------------------------------------


def saved(session: Session) -> list[Path] | None:
    row = session.get(Setting, SETTING)
    if row is None:
        return None
    try:
        return [Path(p) for p in json.loads(row.value)]
    except (TypeError, ValueError):
        return None


def use_saved(session: Session, settings: Settings) -> None:
    """At start: the folders the student chose take the place of WATCH_DIRS."""
    chosen = saved(session)
    if chosen is not None:
        settings.watch_dirs = chosen


def choose(session: Session, settings: Settings, paths: Sequence[str]) -> list[Path]:
    """Make these the folders to look in. Raises FolderProblem for one that can't be."""
    chosen: list[Path] = []
    for raw in paths:
        path = Path(raw.strip().strip('"')).expanduser()
        # One that was fine before and is away for now (a USB stick) may stay.
        if path not in settings.watch_dirs:
            path = check(path, settings.library_root)
        if path not in chosen:
            chosen.append(path)
    if len(chosen) > MOST:
        raise FolderProblem(f"That is more than {MOST} folders. Choose the folder above them.")
    row = session.get(Setting, SETTING) or Setting(key=SETTING, value="")
    row.value = json.dumps([str(p) for p in chosen])
    session.add(row)
    session.commit()
    settings.watch_dirs = chosen
    return chosen


def check(path: Path, library: Path) -> Path:
    """The folder's real path, or FolderProblem when Kubo shouldn't look in it."""
    if not path.is_absolute() or not path.is_dir():
        raise FolderProblem(f"There is no folder at {path}.")
    path = path.resolve()
    home = _home().resolve()
    if path == path.parent or home.is_relative_to(path):
        raise FolderProblem(f"{path} is too much: choose a folder inside it.")
    if any(path.is_relative_to(s) for s in _system_folders()):
        raise FolderProblem(f"{path} belongs to the computer's own programs.")
    if path.is_relative_to(library.resolve()):
        raise FolderProblem("That is Kubo's library: files are moved there, not from there.")
    return path


def _system_folders() -> list[Path]:
    if os.name != "nt":
        return [Path(p) for p in ("/bin", "/etc", "/usr", "/lib", "/proc", "/sys", "/dev",
                                  "/boot", "/System", "/Library")]
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
    return [Path(os.environ[n]) for n in names if os.environ.get(n)]


def _home() -> Path:
    return Path.home()


# -- finding study folders --------------------------------------------------------------------


def _places(home: Path) -> list[Path]:
    """Where people keep folders. OneDrive moves Documents and Desktop inside itself."""
    places = []
    for base in (home, home / "OneDrive"):
        places += [base / "Documents", base / "Desktop"]
    places += [home / "OneDrive", home / "Downloads"]
    return [p for p in places if p.is_dir()]


def _subfolders(path: Path) -> list[Path]:
    try:
        with os.scandir(path) as entries:
            found = [Path(e.path) for e in entries
                     if not e.name.startswith((".", "$")) and e.name not in SKIP_DIRS
                     and e.is_dir(follow_symlinks=False)]
    except OSError:  # no permission: nothing to offer there
        return []
    return sorted(found, key=lambda p: p.name.lower())


def is_study_name(name: str, known: Knowledge) -> bool:
    """A semester, a word of studying, or a subject and nothing else: "Electronic Arts" is a
    maker of games, not Electronics."""
    plain = re.sub(r"[_\-.]+", " ", name)
    if looks_private(name, ""):
        return False
    if _STUDY.search(plain) or find_semester(plain):
        return True
    beside = known.beside_names(name)
    return beside is not None and _BESIDE.fullmatch(beside) is not None


def count_files(path: Path, library: Path, depth: int) -> int:
    found = walk([path], exclude=[library], max_depth=depth)
    return sum(1 for _ in islice(found, COUNT_TO))


def suggestions(settings: Settings, known: Knowledge) -> list[Folder]:
    """Folders that look like studies and aren't in the list yet, the fullest first."""
    places = _places(_home())
    skip = {p.resolve() for p in (*places, *settings.watch_dirs, settings.library_root)}
    found: list[Path] = []

    def look(folders: Iterable[Path], deeper: bool) -> None:
        for folder in folders:
            real = folder.resolve()
            if real in skip or any(real.is_relative_to(w.resolve()) for w in settings.watch_dirs
                                   if w.name.lower() != "downloads"):
                continue
            if is_study_name(folder.name, known):
                skip.add(real)
                found.append(real)
            elif deeper and not (folder / ".git").exists():
                look(_subfolders(folder), deeper=False)

    for place in places:
        look(_subfolders(place), deeper=True)
    out = [Folder(str(p), p.name, count_files(p, settings.library_root, settings.scan_max_depth))
           for p in found]
    return sorted((f for f in out if f.files), key=lambda f: (-f.files, f.name.lower()))[:MOST]


def inside(path: str | None, settings: Settings) -> list[Folder]:
    """The folders in a folder, for picking one by hand. None: where to start."""
    if not path:
        folders = [*_places(_home()), _home()]
    else:
        here = Path(path).expanduser()
        if not here.is_absolute() or not here.is_dir():
            raise FolderProblem(f"There is no folder at {path}.")
        folders = _subfolders(here)
    watched = {w.resolve() for w in settings.watch_dirs}
    return [Folder(str(f), f.name, watched=f.resolve() in watched) for f in folders]
