"""SQLAlchemy 2.0 database engine, session factory, and helpers."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Shared declarative base class for all ORM models."""


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-backed SQLite databases if missing."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    if not url.database or url.database == ":memory:":
        return
    db_path = Path(url.database)
    db_path.parent.mkdir(parents=True, exist_ok=True)


def build_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine with SQLite foreign keys enforced."""
    _ensure_sqlite_parent_dir(database_url)
    url = make_url(database_url)
    connect_args: dict[str, Any] = {}
    if url.get_backend_name() == "sqlite":
        connect_args["check_same_thread"] = False

    db_engine = create_engine(database_url, connect_args=connect_args, future=True)

    if url.get_backend_name() == "sqlite":
        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return db_engine


settings = get_settings()
engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _migrate_sqlite_audit_logs_nullable_user_id(target_engine: Engine) -> None:
    """Safely allow NULL user_id on existing SQLite audit_logs tables without losing data."""
    if target_engine.dialect.name != "sqlite":
        return
    with target_engine.begin() as conn:
        cols = conn.exec_driver_sql("PRAGMA table_info(audit_logs)").fetchall()
        if not cols:
            return
        user_id_col = next((c for c in cols if c[1] == "user_id"), None)
        if user_id_col is None or user_id_col[3] == 0:
            # Already nullable (notnull flag == 0)
            return
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql(
                """
                CREATE TABLE audit_logs_new (
                    id INTEGER NOT NULL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    user_email VARCHAR(255) NOT NULL,
                    action VARCHAR(64) NOT NULL,
                    entity_type VARCHAR(64) NOT NULL,
                    entity_id INTEGER NOT NULL,
                    event_brief_id INTEGER REFERENCES event_briefs(id) ON DELETE SET NULL,
                    summary TEXT NOT NULL,
                    details_json JSON NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
            conn.exec_driver_sql(
                """
                INSERT INTO audit_logs_new
                    (id, user_id, user_email, action, entity_type, entity_id, event_brief_id, summary, details_json, created_at)
                SELECT
                    id, user_id, user_email, action, entity_type, entity_id, event_brief_id, summary, details_json, created_at
                FROM audit_logs
                """
            )
            conn.exec_driver_sql("DROP TABLE audit_logs")
            conn.exec_driver_sql("ALTER TABLE audit_logs_new RENAME TO audit_logs")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_user_id ON audit_logs (user_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs (action)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_event_brief_id ON audit_logs (event_brief_id)")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs (created_at)")
        finally:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def init_db(target_engine: Engine | None = None) -> None:
    """Import all models and create tables if they do not exist yet."""
    import app.models  # noqa: F401  -- ensures metadata includes all models

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)
    _migrate_sqlite_audit_logs_nullable_user_id(active_engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and always close it cleanly."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
