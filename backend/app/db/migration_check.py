"""Alembic schema readiness, upgrade automation, and M1-M6 model completeness check."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

import app.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_engine
from app.schemas.system import SchemaMigrationStatus

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_DIR / "alembic.ini"


def _alembic_config() -> Config:
    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "app" / "db" / "migrations"))
    return cfg


def get_expected_migration_heads() -> list[str]:
    """Return expected Alembic script head revision IDs."""
    script = ScriptDirectory.from_config(_alembic_config())
    return sorted(script.get_heads())


def check_schema_migration_status(settings: Settings | None = None) -> SchemaMigrationStatus:
    """Compare live DB Alembic revision against script heads without mutating data."""
    cfg = settings or get_settings()
    try:
        expected = get_expected_migration_heads()
    except Exception as exc:
        return SchemaMigrationStatus(
            status="error",
            current_heads=[],
            expected_heads=[],
            detail=f"Failed to inspect Alembic migration scripts: {exc}",
        )

    if not cfg.database_url:
        return SchemaMigrationStatus(
            status="not_configured",
            current_heads=[],
            expected_heads=expected,
            detail="DATABASE_URL is not configured.",
        )

    engine = get_engine(cfg)
    assert engine is not None
    try:
        with engine.connect() as conn:
            mctx = MigrationContext.configure(conn)
            current = sorted(mctx.get_current_heads())
            existing_tables = set(inspect(conn).get_table_names())
    except SQLAlchemyError as exc:
        return SchemaMigrationStatus(
            status="unreachable",
            current_heads=[],
            expected_heads=expected,
            detail=f"Unable to inspect DB schema: {exc.__class__.__name__}",
        )

    expected_tables = set(Base.metadata.tables.keys())
    missing_tables = sorted(expected_tables - existing_tables)
    if not current and missing_tables:
        return SchemaMigrationStatus(
            status="not_initialized",
            current_heads=[],
            expected_heads=expected,
            missing_tables=missing_tables,
            detail="Database is empty or uninitialized. Run 'alembic upgrade head' before serving traffic.",
        )
    if current != expected or missing_tables:
        return SchemaMigrationStatus(
            status="pending_migrations",
            current_heads=current,
            expected_heads=expected,
            missing_tables=missing_tables,
            detail=f"Schema revision {current or ['<none>']} differs from expected head {expected}. Run 'alembic upgrade head'.",
        )

    return SchemaMigrationStatus(
        status="up_to_date",
        current_heads=current,
        expected_heads=expected,
        missing_tables=[],
        detail=f"Schema validated at Alembic head {', '.join(current)} ({len(expected_tables)} M1-M6 tables present).",
    )


def wait_for_database(*, timeout_seconds: int = 30, settings: Settings | None = None) -> None:
    """Wait until configured PostgreSQL responds to SELECT 1 or raise RuntimeError."""
    cfg = settings or get_settings()
    if not cfg.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")
    engine = get_engine(cfg)
    assert engine is not None
    deadline = time.monotonic() + max(1, timeout_seconds)
    last_err = ""
    while time.monotonic() <= deadline:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except SQLAlchemyError as exc:
            last_err = exc.__class__.__name__
            time.sleep(1.0)
    raise RuntimeError(f"Timed out waiting {timeout_seconds}s for PostgreSQL ({last_err}).")


def run_upgrade_and_validate(*, wait_timeout: int = 30, upgrade: bool = True) -> SchemaMigrationStatus:
    """Wait for DB readiness, optionally run 'alembic upgrade head', and assert full M1-M6 schema completeness."""
    settings = get_settings()
    wait_for_database(timeout_seconds=wait_timeout, settings=settings)
    if upgrade:
        command.upgrade(_alembic_config(), "head")
    status_res = check_schema_migration_status(settings)
    if status_res.status != "up_to_date":
        raise RuntimeError(status_res.detail)
    return status_res


def main() -> int:
    parser = argparse.ArgumentParser(description="LEGACYX Database Readiness & Alembic Migration Gate")
    parser.add_argument("--wait-timeout", type=int, default=30, help="Seconds to wait for PostgreSQL readiness.")
    parser.add_argument("--upgrade", action="store_true", help="Run non-destructive 'alembic upgrade head'.")
    parser.add_argument("--verify-only", action="store_true", help="Validate head revision without upgrading.")
    args = parser.parse_args()
    try:
        res = run_upgrade_and_validate(wait_timeout=args.wait_timeout, upgrade=args.upgrade and not args.verify_only)
        print(f"OK: {res.detail}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
