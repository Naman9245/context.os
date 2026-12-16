"""F0.10: SQLite's check, all-or-nothing updates, daily backups; and trimming the AI cache."""

import os
import time
from datetime import date

import pytest
from sqlalchemy import inspect, text

from contextos import backup, db
from contextos.llm.cache import LLMCache


def old_database(path):
    """A database from before F0: an old document table, and no event table."""
    engine = db.make_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE document (id INTEGER PRIMARY KEY, sha256 VARCHAR NOT NULL, "
            "original_path VARCHAR NOT NULL, current_path VARCHAR NOT NULL, "
            "filename VARCHAR NOT NULL, doc_type VARCHAR, status VARCHAR, confidence FLOAT, "
            "text_snippet VARCHAR, created_at DATETIME, updated_at DATETIME)"))
        conn.execute(text("INSERT INTO document (sha256, original_path, current_path, filename) "
                          "VALUES ('h', '/a.pdf', '/a.pdf', 'a.pdf')"))
    return engine


def test_a_healthy_database_passes_the_check(engine):
    assert db.check_integrity(engine) == (True, "ok")


def test_a_damaged_file_fails_the_check(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"this is not a database at all, just text" * 200)
    engine = db.make_engine(f"sqlite:///{bad}")
    ok, detail = db.check_integrity(engine)
    assert ok is False and "not a database" in detail
    engine.dispose()


def test_an_update_that_fails_changes_nothing(tmp_path, monkeypatch):
    engine = old_database(tmp_path / "old.db")
    assert "table event" in db.pending_changes(engine)

    def broken(conn):
        raise RuntimeError("disk full")

    monkeypatch.setattr(db, "_rename_assistant", broken)  # the last step of the update
    with pytest.raises(db.MigrationError) as failed:
        db.init_db(engine, backups=tmp_path / "backups")
    message = str(failed.value)
    assert "Nothing in it was changed" in message and "disk full" in message

    insp = inspect(engine)
    assert not insp.has_table("event")  # created, then rolled back
    assert "size_bytes" not in {c["name"] for c in insp.get_columns("document")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT filename FROM document")).scalar() == "a.pdf"
    engine.dispose()


def test_an_update_copies_the_database_first(tmp_path):
    engine = old_database(tmp_path / "old.db")
    db.init_db(engine, backups=tmp_path / "backups")
    copies = list((tmp_path / "backups").glob("before-update-*.db"))
    assert len(copies) == 1
    assert db.pending_changes(engine) == []
    db.init_db(engine, backups=tmp_path / "backups")  # nothing to change: no new copy
    assert len(list((tmp_path / "backups").glob("before-update-*.db"))) == 1
    engine.dispose()


def test_a_new_database_is_not_copied(tmp_path):
    engine = db.make_engine(f"sqlite:///{tmp_path / 'new.db'}")
    db.init_db(engine, backups=tmp_path / "backups")
    assert not (tmp_path / "backups").exists()
    engine.dispose()


def test_daily_backups_keep_the_newest_seven(engine, tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 10):  # nine older copies
        (folder / f"daily-2026-11-{day:02d}.db").write_bytes(b"old")
    path = db.database_path(engine)
    made = backup.daily_backup(path, folder, keep=7, today=date(2026, 12, 1))
    assert made == folder / "daily-2026-12-01.db"
    names = sorted(p.name for p in folder.glob("daily-*.db"))
    assert len(names) == 7 and names[-1] == "daily-2026-12-01.db"
    assert names[0] == "daily-2026-11-04.db"
    # Once a day: a second call the same day copies nothing.
    assert backup.daily_backup(path, folder, keep=7, today=date(2026, 12, 1)) is None


def test_a_backup_is_a_working_database(engine, session, tmp_path):
    from contextos.models import Subject

    session.add(Subject(name="Operating Systems"))
    session.commit()
    copy = backup.copy_database(db.database_path(engine), tmp_path / "copy.db")
    other = db.make_engine(f"sqlite:///{copy}")
    with other.connect() as conn:
        assert conn.execute(text("SELECT name FROM subject")).scalar() == "Operating Systems"
    other.dispose()


def test_ai_cache_entries_older_than_90_days_are_trimmed(tmp_path):
    cache = LLMCache(tmp_path / "cache")
    cache.put(cache.key("p", "m", "", "old question", False), "old answer")
    cache.put(cache.key("p", "m", "", "new question", False), "new answer")
    old = cache._path(cache.key("p", "m", "", "old question", False))
    long_ago = time.time() - 91 * 86400
    os.utime(old, (long_ago, long_ago))
    assert cache.trim(90) == 1
    assert not old.exists()
    assert cache.get(cache.key("p", "m", "", "new question", False)) == "new answer"
    assert LLMCache(tmp_path / "missing").trim(90) == 0
