"""Database engine and sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from move.config import get_settings

# PostGIS functions carry high cost estimates, so PostgreSQL JIT-compiles even the map
# queries, which costs more than the query itself (docs/performance.md).
CONNECTION_OPTIONS = {"options": "-c jit=off"}


@lru_cache
def get_engine() -> Engine:
    """Return the engine for the configured database, created once per process."""
    return create_engine(
        get_settings().database_url, pool_pre_ping=True, connect_args=CONNECTION_OPTIONS
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return a factory for database sessions."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Yield a session and close it afterwards (for use as a FastAPI dependency)."""
    with get_session_factory()() as session:
        yield session
