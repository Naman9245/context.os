"""Copies of the database in DATA_DIR/backups.

- One a day, the first time the server runs that day; BACKUP_KEEP of them are
  kept (seven by default).
- One just before the database's tables are changed by a new version.

SQLite's online backup copies a consistent snapshot while the app keeps using
the database, so nothing has to stop for it. Only ContextOS's own copies are
ever deleted here, never a student's files.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

log = logging.getLogger(__name__)

DAILY = "daily-"
BEFORE_UPDATE = "before-update-"
KEEP_BEFORE_UPDATE = 3


def copy_database(source: Path, dest: Path) -> Path:
    """Copy a live SQLite database to `dest`, which appears only once complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    partial.unlink(missing_ok=True)
    src = sqlite3.connect(str(source), timeout=30)
    try:
        dst = sqlite3.connect(str(partial))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    os.replace(partial, dest)
    return dest


def daily_backup(db_path: Path, folder: Path, keep: int, today: date | None = None) -> Path | None:
    """Today's copy, made if it is missing. Then only the newest `keep` copies stay."""
    if keep <= 0 or not db_path.is_file():
        return None
    dest = folder / f"{DAILY}{(today or date.today()).isoformat()}.db"
    made = None
    if not dest.exists():
        made = copy_database(db_path, dest)
        log.info("backed up the database to %s", dest.name)
    prune(folder, DAILY, keep)
    return made


def before_update(db_path: Path, folder: Path) -> Path | None:
    """A copy taken just before a new version changes the tables."""
    if not db_path.is_file():
        return None
    dest = folder / f"{BEFORE_UPDATE}{datetime.now():%Y%m%d-%H%M%S}.db"
    copy_database(db_path, dest)
    prune(folder, BEFORE_UPDATE, KEEP_BEFORE_UPDATE)
    log.info("copied the database to %s before updating its tables", dest.name)
    return dest


def prune(folder: Path, prefix: str, keep: int) -> None:
    """Keep the newest `keep` copies with this prefix (names sort by date)."""
    copies = sorted(folder.glob(f"{prefix}*.db"), key=lambda p: p.name, reverse=True)
    for old in copies[keep:]:
        old.unlink(missing_ok=True)


def list_backups(folder: Path) -> list[dict]:
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("*.db"), key=lambda p: p.name, reverse=True):
        st = path.stat()
        out.append({"name": path.name, "size_bytes": st.st_size,
                    "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")})
    return out
