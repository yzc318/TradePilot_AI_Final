from collections.abc import Generator
from fastapi import Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Generator[Session, None, None]:
    # In public mode, never fall back to a shared database if middleware failed.
    if request.app.state.settings.cloud_demo_public:
        database = request.state.demo_database
    else:
        database = request.app.state.database
    with database.session_factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
