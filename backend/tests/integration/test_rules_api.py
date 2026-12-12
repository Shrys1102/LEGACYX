"""Integration tests for M3 Business Rules API endpoints and human review workflow."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.llm_provider import LLMProvider, StructuredLLMResult
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import AuditEvent


class _FakeAPILLMProvider(LLMProvider):
    provider_name = "test-ai"
    model_name = "test-model"

    def is_available(self) -> bool:
        return True

    def complete_structured(self, *, system_prompt, user_prompt, response_model, timeout_seconds=20, max_retries=2):
        parsed = response_model.model_validate(
            {
                "business_meaning": "Interpreted business rule from COBOL IR.",
                "branch_explanation": "Evaluates threshold condition.",
                "migration_risks": [],
                "ambiguity_status": "CLEAR",
                "referenced_variables": [],
            }
        )
        return StructuredLLMResult(parsed=parsed, provider="test-ai", model="test-model", prompt_tokens=50, completion_tokens=20)


def _setup_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    settings = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        allowed_cobol_extensions=[".cbl", ".cob", ".cobol", ".cpy"],
    )
    app = create_app(settings)
    app.state.llm_provider_override = _FakeAPILLMProvider()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), SessionLocal


def test_rules_extraction_traceability_graph_and_human_validation_api(tmp_path: Path) -> None:
    client, SessionLocal = _setup_client(tmp_path)
    with client:
        # 1. Create project, upload PAYROLLTAX.cbl, run M2 analysis
        proj_id = client.post("/api/v1/projects", json={"name": "m3-payroll"}).json()["id"]
        cobol_src = (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. PAYROLLTAX.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       01  WS-SALARY  PIC 9(7)V99 VALUE 60000.00.\n"
            "       01  WS-TAX     PIC 9(7)V99 VALUE ZERO.\n"
            "       01  WS-NET-PAY PIC 9(7)V99 VALUE ZERO.\n"
            "       PROCEDURE DIVISION.\n"
            "       1000-MAIN.\n"
            "           COMPUTE WS-TAX = WS-SALARY * 0.18\n"
            "           COMPUTE WS-NET-PAY = WS-SALARY - WS-TAX\n"
            "           STOP RUN.\n"
        )
        up = client.post(
            f"/api/v1/projects/{proj_id}/source/upload",
            files=[("files", ("PAYROLLTAX.cbl", cobol_src.encode(), "text/plain"))],
        )
        assert up.status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/analysis", json={}).status_code == 201

        # 2. Extract business rules
        ext = client.post(
            f"/api/v1/projects/{proj_id}/rules/extract",
            json={"enable_ai_interpretation": True},
        )
        assert ext.status_code == 201
        ext_data = ext.json()
        assert ext_data["total_rules_extracted"] == 2
        assert ext_data["extraction_method"] == "HYBRID_AI"
        assert ext_data["llm_provider"] == "test-ai"

        # 3. Re-running extraction deduplicates by fingerprint instead of doubling rows
        ext2 = client.post(f"/api/v1/projects/{proj_id}/rules/extract", json={"enable_ai_interpretation": False})
        assert ext2.status_code == 201

        # 4. List rules + filter
        listed = client.get(f"/api/v1/projects/{proj_id}/rules?category=FINANCIAL")
        assert listed.status_code == 200
        assert listed.json()["total"] == 2
        first_rule = listed.json()["items"][0]
        rule_id = first_rule["rule_id"]

        # 5. Get detail & exact COBOL source snippet
        detail = client.get(f"/api/v1/projects/{proj_id}/rules/{rule_id}")
        assert detail.status_code == 200
        assert detail.json()["ai_interpretation"]["business_meaning"] == "Interpreted business rule from COBOL IR."

        trace = client.get(f"/api/v1/projects/{proj_id}/rules/{rule_id}/source")
        assert trace.status_code == 200
        assert len(trace.json()["source_snippets"]) == 1
        assert trace.json()["source_snippets"][0]["file"] == "PAYROLLTAX.cbl"

        # 6. Dependency graph & extraction runs
        graph = client.get(f"/api/v1/projects/{proj_id}/rules/graph")
        assert graph.status_code == 200
        assert any(e["relationship_type"] == "RULE_DEPENDS_ON_RULE" for e in graph.json()["edges"])

        runs = client.get(f"/api/v1/projects/{proj_id}/rules/extraction-runs")
        assert runs.status_code == 200
        assert len(runs.json()) == 2

        # 7. Human validation preserves deterministic evidence & records AuditEvent
        val = client.post(
            f"/api/v1/projects/{proj_id}/rules/{rule_id}/validate",
            json={"status": "VALIDATED", "comment": "Verified against payroll spec.", "reviewer": "lead@legacyx.dev"},
        )
        assert val.status_code == 200
        assert val.json()["validation_status"] == "VALIDATED"
        assert val.json()["review_comment"] == "Verified against payroll spec."
        assert val.json()["evidence"] == first_rule["evidence"]

        with SessionLocal() as db:
            audit_rows = db.scalars(
                select(AuditEvent).where(AuditEvent.event_type == "BUSINESS_RULE_REVIEWED")
            ).all()
            assert len(audit_rows) == 1
