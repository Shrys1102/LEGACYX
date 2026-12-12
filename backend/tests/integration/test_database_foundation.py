"""Integration tests verifying ORM metadata and Alembic migration configuration."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.db.base import Base
import app.models  # noqa: F401


def test_all_required_tables_registered_on_sqlalchemy_metadata() -> None:
    expected_tables = {
        "users",
        "auth_tokens",
        "projects",
        "source_files",
        "migration_jobs",
        "analysis_results",
        "business_rules",
        "rule_extraction_runs",
        "rule_evidence",
        "rule_dependencies",
        "rule_validations",
        "migration_runs",
        "migration_traceability",
        "generated_artifacts",
        "test_suites",
        "test_cases",
        "verification_runs",
        "test_executions",
        "execution_artifacts",
        "comparison_results",
        "verification_reports",
        "failure_diagnoses",
        "repair_proposals",
        "repair_patches",
        "repair_approvals",
        "repair_executions",
        "repair_regression_runs",
        "regression_runs",
        "dependency_inventories",
        "dependency_modernization_plans",
        "dependency_adapter_runs",
        "equivalence_reports",
        "audit_events",
    }
    registered = set(Base.metadata.tables.keys())
    assert expected_tables.issubset(registered)

    for table_name in expected_tables:
        table = Base.metadata.tables[table_name]
        assert "id" in table.columns
        assert table.columns["id"].primary_key is True
        assert "created_at" in table.columns


def test_alembic_script_directory_loads_migration_chain() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "app" / "db" / "migrations"))

    script = ScriptDirectory.from_config(alembic_cfg)
    heads = script.get_heads()
    assert heads == ["0007_m8_audit_auth_traceability"]
    revs = {rev.revision for rev in script.walk_revisions()}
    assert {
        "0001_initial_schema",
        "0002_source_ingestion_meta",
        "0003_business_rule_engine",
        "0004_migration_engine",
        "0005_equivalence_verification",
        "0006_self_healing_dependencies",
        "0007_m8_audit_auth_traceability",
    }.issubset(revs)
