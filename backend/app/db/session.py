"""PostgreSQL SQLAlchemy engine/session factory and connectivity checks."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from fastapi import Request
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import DatabaseNotConfiguredError, DatabaseUnavailableError
from app.schemas.system import DatabaseHealth


@lru_cache(maxsize=4)
def _build_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 3},
    )


def get_engine(settings: Settings | None = None) -> Engine | None:
    """Return SQLAlchemy Engine when DATABASE_URL is configured, else None."""
    cfg = settings or get_settings()
    if not cfg.database_url:
        return None
    return _build_engine(cfg.database_url)


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session] | None:
    """Return sessionmaker bound to PostgreSQL engine, or None if unconfigured."""
    engine = get_engine(settings)
    if engine is None:
        return None
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def check_database_health(settings: Settings | None = None) -> DatabaseHealth:
    """Actively probe PostgreSQL and return an honest connectivity report."""
    cfg = settings or get_settings()
    if not cfg.database_url:
        return DatabaseHealth(
            status="not_configured",
            configured=False,
            detail=(
                "DATABASE_URL is not set. Configure PostgreSQL in .env and run "
                "'alembic upgrade head' to enable persistent storage."
            ),
        )

    engine = get_engine(cfg)
    assert engine is not None
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return DatabaseHealth(
            status="connected",
            configured=True,
            detail="PostgreSQL connection verified.",
        )
    except SQLAlchemyError as exc:
        return DatabaseHealth(
            status="unreachable",
            configured=True,
            detail=f"PostgreSQL connection failed: {exc.__class__.__name__}",
        )


def get_db(request: Request) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a PostgreSQL session or raising explicit setup error."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    factory = get_session_factory(settings)
    if factory is None:
        raise DatabaseNotConfiguredError()

    session = factory()
    try:
        session.execute(text("SELECT 1"))
        yield session
    except SQLAlchemyError as exc:
        session.close()
        raise DatabaseUnavailableError(
            f"Unable to communicate with PostgreSQL ({exc.__class__.__name__})."
        ) from exc
    finally:
        session.close()
