"""SQLite engine and session helpers, and keeping the database safe.

- Every connection waits up to BUSY_TIMEOUT_MS for a lock instead of failing
  at once ("database is locked") while the organiser writes.
- `check_integrity` runs SQLite's own check of the file at start.
- `init_db` brings the tables up to date in ONE transaction: either every
  change lands or none does, and a copy of the database is taken first. A
  failure raises MigrationError with a plain message and leaves the database
  as it was.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Connection, Engine, event, inspect, text
from sqlalchemy.pool import NullPool
from sqlmodel import Session, SQLModel, create_engine

from contextos import models  # also registers the tables on SQLModel.metadata
from contextos.config import Settings, get_settings

log = logging.getLogger(__name__)

BUSY_TIMEOUT_MS = 10_000

_engine: Engine | None = None


class MigrationError(RuntimeError):
    """The tables could not be brought up to date. Nothing in the database changed."""


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:  # pragma: no cover - driver hook
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        cur.close()

    return engine


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine
    if _engine is None:
        settings = settings or get_settings()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        _engine = make_engine(settings.database_url)
    return _engine


def set_engine(engine: Engine | None) -> None:
    """Swap the engine - used by tests to point at a throwaway database."""
    global _engine
    _engine = engine


def database_path(engine: Engine) -> Path | None:
    """The database file, or None for an in-memory database."""
    name = engine.url.database
    return Path(name) if name and name != ":memory:" else None


def check_integrity(engine: Engine) -> tuple[bool, str]:
    """SQLite's own check of the whole file: (True, "ok") or (False, what is wrong)."""
    try:
        with engine.connect() as conn:
            rows = [r[0] for r in conn.exec_driver_sql("PRAGMA quick_check").fetchmany(5)]
    except Exception as e:  # not even readable
        return False, f"{type(e).__name__}: {e}"
    return (True, "ok") if rows == ["ok"] else (False, "; ".join(map(str, rows)))


def pending_changes(engine: Engine) -> list[str]:
    """Tables, columns and indexes this version has that the database does not yet."""
    insp = inspect(engine)
    missing = []
    for table in SQLModel.metadata.sorted_tables:
        if not insp.has_table(table.name):
            missing.append(f"table {table.name}")
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        missing += [f"column {table.name}.{c.name}" for c in table.columns if c.name not in have]
        indexed = {i["name"] for i in insp.get_indexes(table.name)}
        missing += [f"index {i.name}" for i in table.indexes if i.name not in indexed]
    return missing


def init_db(engine: Engine | None = None, *, backups: Path | None = None) -> None:
    """Create or update the tables. With `backups`, copy an existing database
    there before changing it."""
    engine = engine or get_engine()
    changes = pending_changes(engine)
    path = database_path(engine)
    # A brand-new database has none of the tables yet: nothing worth copying.
    missing_tables = sum(c.startswith("table ") for c in changes)
    has_data = missing_tables < len(SQLModel.metadata.sorted_tables)
    if changes and has_data and backups is not None and path is not None:
        from contextos.backup import before_update

        before_update(path, backups)
    try:
        _migrate(engine)
    except Exception as e:
        where = f" at {path}" if path else ""
        raise MigrationError(
            f"Couldn't update the database{where} for this version of ContextOS "
            f"({type(e).__name__}: {e}). Nothing in it was changed, and older copies are in "
            f"{backups or 'the backups folder'}.") from e


def _migrate(engine: Engine) -> None:
    if database_path(engine) is None:  # in memory: one connection, nothing to protect
        with engine.begin() as conn:
            _apply(conn)
        return
    # A connection of its own in autocommit mode, so the BEGIN below really opens
    # one transaction around everything (the sqlite3 module would otherwise commit
    # before each CREATE or ALTER). SQLite can roll back both.
    migrator = create_engine(engine.url, poolclass=NullPool, isolation_level="AUTOCOMMIT",
                             connect_args={"check_same_thread": False, "timeout": 30})
    try:
        with migrator.connect() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                _apply(conn)
            except BaseException:
                conn.exec_driver_sql("ROLLBACK")
                raise
            conn.exec_driver_sql("COMMIT")
    finally:
        migrator.dispose()


def _apply(conn: Connection) -> None:
    SQLModel.metadata.create_all(conn)
    _add_missing_columns(conn)
    _add_missing_indexes(conn)
    _rename_assistant(conn)


def _add_missing_indexes(conn: Connection) -> None:
    """create_all skips tables that exist, so indexes added later (to keep a big
    library fast) are created here."""
    for table in SQLModel.metadata.sorted_tables:
        for index in table.indexes:
            index.create(conn, checkfirst=True)


def _rename_assistant(conn: Connection) -> None:
    """The assistant was renamed from Khushi to Kubo (Nov 2026). Older chat rows
    still say role "khushi"; relabel them so the history keeps showing. A no-op
    once done."""
    table = models.ChatMessage.__tablename__
    conn.execute(text(f'UPDATE "{table}" SET role = :new WHERE role = :old'),
                 {"new": "kubo", "old": "khushi"})


def _add_missing_columns(conn: Connection) -> None:
    """create_all never alters an existing table, so add columns new phases introduce.

    Only additive changes are handled - enough for a single-user local app
    whose schema grows phase by phase. New columns must be nullable or have a
    default.
    """
    insp = inspect(conn)
    for table in SQLModel.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            ddl_type = column.type.compile(dialect=conn.dialect)
            default = column.default.arg if column.default is not None else None
            clause = ""
            if isinstance(default, bool):
                clause = f" DEFAULT {int(default)}"
            elif isinstance(default, int | float):
                clause = f" DEFAULT {default}"
            elif isinstance(default, str):
                clause = " DEFAULT '{}'".format(default.replace("'", "''"))
            conn.execute(text(
                f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl_type}{clause}'))


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with Session(get_engine()) as session:
        yield session
