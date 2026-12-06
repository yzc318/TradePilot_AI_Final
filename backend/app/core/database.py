from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool


def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def _validate_url(url: str) -> None:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("database URL must be a non-empty string")
    lowered = url.strip().lower()
    if not lowered.startswith("sqlite:"):
        raise ValueError("only SQLite database URLs are supported")
    if (
        lowered in ("sqlite:", "sqlite://", "sqlite:///")
        or ":memory:" in lowered
        or "mode=memory" in lowered
    ):
        raise ValueError("in-memory SQLite URLs are not supported")


class Database:
    def __init__(self, url: str) -> None:
        _validate_url(url)
        self.engine: Engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 10},
            poolclass=QueuePool,
            pool_size=5,
            max_overflow=5,
        )
        event.listen(self.engine, "connect", _enable_sqlite_foreign_keys)
        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )
        self.ready: bool = False

    def dispose(self) -> None:
        self.engine.dispose()
