"""SQLAlchemy engine, session factory, and lightweight query counter."""

from collections.abc import Generator
from contextvars import ContextVar
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# Mutable single-element counter so sync FastAPI threadpool workers update the
# same list object observed by the async middleware.
db_query_counter: ContextVar[list[int] | None] = ContextVar("db_query_counter", default=None)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_pre_ping=True,
    future=True,
)


@event.listens_for(engine, "before_cursor_execute")
def _count_queries(
    conn: Any,
    cursor: Any,
    statement: str,
    parameters: Any,
    context: Any,
    executemany: bool,
) -> None:
    current = db_query_counter.get()
    if current is not None:
        current[0] += 1


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
