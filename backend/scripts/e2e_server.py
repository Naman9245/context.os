"""Run ContextOS on throwaway demo files: for the end-to-end tests, and for trying
things out without touching your real folders.

    .venv/bin/python scripts/e2e_server.py [PORT]

Each start makes a new folder in the system's temp folder with messy demo
downloads and a study folder (make_demo_files.py), an empty library and its
own database with the demo's four subjects, then serves the built app
(frontend/dist) on PORT (default 8765) with the AI off, no reminders and no
folder watching. Nothing it is asked to open really opens. Your ~/.contextos
and your own folders are never read or written: when it looks for study
folders to suggest, "home" is that same temporary folder. It is left behind
for a look afterwards.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv: list[str]) -> None:
    port = int(argv[0]) if argv else 8765
    root = Path(tempfile.mkdtemp(prefix=f"contextos-e2e-{port}-"))
    downloads, library, data = root / "Downloads", root / "Library", root / "data"
    for folder in (downloads, library, data):
        folder.mkdir()

    sys.path.insert(0, str(HERE))
    from make_demo_files import main as make_demo_files
    from make_demo_files import study_folder

    make_demo_files(downloads)
    study_folder(root / "Documents" / "sem 5")
    os.environ.update(
        DATA_DIR=str(data), LIBRARY_ROOT=str(library), WATCH_DIRS=str(downloads),
        WATCH_ENABLED="false", REMINDERS_ENABLED="false", LLM_PROVIDER="none",
        GEMINI_API_KEY="", GROQ_API_KEY="", SARVAM_API_KEY="",
    )
    os.chdir(root)  # so no .env in the current folder is read
    print(f"ContextOS demo in {root}", flush=True)

    from contextos.config import Settings, set_settings

    # backend/.env may hold real folders and keys: these settings never read it.
    settings = Settings(_env_file=None)
    set_settings(settings)
    from contextos.ingest import folders

    folders._home = lambda: root
    add_subjects()
    # A test voice and test ears next to the real ones, so the voice lab and the
    # voice settings can be tried end to end with no model and no mic. A model
    # downloaded here (into this temporary data folder) works too.
    from contextos.voice.fake import fake_service
    from contextos.voice.service import set_service

    set_service(fake_service(settings, real_engines=True))
    no_launches()
    orb_hears_everything()
    from contextos.cli import main as contextos

    contextos(["serve", "--port", str(port)])


def no_launches() -> None:
    """What the tests say to Kubo ("open spotify", from the test ears) must never
    open a real app or page: here every launch only pretends to work."""
    from contextos.agent import actions

    actions._spawn = lambda argv: None
    actions._open_with_system = lambda target: None


class _AllSpeech:
    """Counts every sound as speech."""

    def reset(self) -> None:
        pass

    def __call__(self, frame) -> float:
        return 1.0


def orb_hears_everything() -> None:
    """Chrome's fake microphone beeps, and Silero rightly hears no speech in a beep:
    here the orb's turns count all sound as speech, so a turn ends when the test
    lets go of the key (the test ears then "hear" their line)."""
    from contextos.talk.turns import TurnManager, set_manager

    set_manager(TurnManager(scorer=_AllSpeech))


# The courses the demo files belong to, as a student would add them in Settings.
SUBJECTS = [
    ("Database Management Systems", "BCS403", ["DBMS"], "Sem 4"),
    ("Operating Systems", "BCS303", ["OS"], "Sem 3"),
    ("Computer Networks", None, ["CN"], "Sem 5"),
    ("Design and Analysis of Algorithms", "BCS401", ["DAA"], "Sem 4"),
]


def add_subjects() -> None:
    from sqlmodel import Session

    from contextos.db import get_engine, init_db
    from contextos.ingest.pipeline import PALETTE
    from contextos.models import Subject

    init_db()
    with Session(get_engine()) as session:
        for i, (name, code, aliases, semester) in enumerate(SUBJECTS):
            session.add(Subject(name=name, code=code, aliases=aliases, semester=semester,
                                color=PALETTE[i % len(PALETTE)]))
        session.commit()
    get_engine().dispose()


if __name__ == "__main__":
    main(sys.argv[1:])
