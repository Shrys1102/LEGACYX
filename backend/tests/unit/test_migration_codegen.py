"""Unit tests for Migration IR, Java 21 Codegen, Validator, AI Planner, and Compiler isolation."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from app.agents.llm_provider import LLMProvider, NoOpLLMProvider, StructuredLLMResult
from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.business_rules.orchestrator import run_rule_extraction
from app.ingestion.format_detector import SourceFormat, detect_cobol_format
from app.ingestion.service import classify_cobol_source
from app.migration.compiler import CommandOutput, CompilationService
from app.migration.java_generator import GeneratedFileRecord
from app.migration.orchestrator import run_migration_pipeline
from app.migration.validator import GeneratedCodeValidator

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


class _MockPlannerLLM(LLMProvider):
    provider_name = "mock-planner"
    model_name = "mock-1"

    def is_available(self) -> bool:
        return True

    def complete_structured(self, *, system_prompt, user_prompt, response_model, timeout_seconds=20, max_retries=2):
        parsed = response_model.model_validate(
            {
                "transformation_strategy": "Use BigDecimal fixed-point helpers and isolate unsupported subsystems.",
                "potential_risks": ["Verify ROUNDED vs truncation on division."],
                "human_review_requirements": ["Confirm payroll overtime scale=2."],
            }
        )
        return StructuredLLMResult(parsed=parsed, provider="mock-planner", model="mock-1", prompt_tokens=40, completion_tokens=20)


def _run_fixture_migration(tmp_path: Path, rel_paths: list[str], *, copybook_dirs=None, llm=None, compiler=None):
    project_id = uuid.uuid4()
    sources: list[ProjectSourceInput] = []
    texts: dict[str, str] = {}
    hashes: dict[str, str] = {}
    for rel in rel_paths:
        p = SAMPLES_DIR / rel
        raw = p.read_bytes()
        text = raw.decode("utf-8")
        sha = hashlib.sha256(raw).hexdigest()
        fmt = detect_cobol_format(text, "auto").source_format
        cls, is_main, _ = classify_cobol_source(rel, text)
        sources.append(ProjectSourceInput(rel, cls, is_main, fmt, sha, text))
        texts[rel] = text
        hashes[rel] = sha

    analysis = analyze_cobol_project(sources=sources, copybook_dirs=copybook_dirs)
    rules_bundle = run_rule_extraction(
        project_id=project_id,
        analysis_bundle=analysis,
        source_texts_by_file=texts,
        source_hashes=hashes,
        enable_ai_interpretation=False,
    )
    return run_migration_pipeline(
        migration_id=uuid.uuid4(),
        project_id=project_id,
        analysis_bundle=analysis,
        rules=rules_bundle.rules,
        output_root=tmp_path / "generated",
        version_tag="v1",
        llm_provider=llm or NoOpLLMProvider(),
        enable_ai_planner=True,
        compilation_service=compiler or CompilationService(docker_path_override=""),
    )


def test_deterministic_migration_across_supported_cobol_fixtures(tmp_path: Path) -> None:
    res = _run_fixture_migration(
        tmp_path,
        [
            "arithmetic/ARITH01.cbl",
            "payroll/PAYCALC.cbl",
            "payroll/PAYREC.cpy",
            "payroll/PAYROLLTAX.cbl",
            "nested/NESTEDIF.cbl",
            "loops/LOOPPROC.cbl",
            "banking/BANKINT.cbl",
            "inventory/INVUPD.cbl",
            "branching/EVALBR.cbl",
            "copybook_demo/COPYMAIN.cbl",
            "copybook_demo/CUSTREC.cpy",
            "copybook_demo/ADDR.cpy",
        ],
        copybook_dirs=["payroll", "copybook_demo"],
    )

    assert res.plan.planning_mode == "DETERMINISTIC"
    assert res.validation.is_valid is True
    assert res.compilation.status == "TOOLING_UNAVAILABLE"
    assert res.report.approval_status == "PENDING_APPROVAL"
    assert res.report.verification_status == "NOT_VERIFIED_M5_PENDING"

    paths = {f.relative_path for f in res.generation.files}
    assert "pom.xml" in paths
    assert any(p.endswith("CobolDecimal.java") for p in paths)
    assert any(p.endswith("PaycalcService.java") for p in paths)
    assert any(p.endswith("PayrolltaxService.java") for p in paths)
    assert any(p.endswith("Arith01Service.java") for p in paths)

    # Verify BigDecimal + ROUNDED semantics emitted in PAYCALC
    paycalc_svc = next(f for f in res.generation.files if f.relative_path.endswith("PaycalcService.java"))
    assert "CobolDecimal.assign" in paycalc_svc.content
    assert "15, 9, 2" not in paycalc_svc.content  # real scale/digits used
    assert ", true, " in paycalc_svc.content  # ROUNDED=true flag present
    assert "double " not in paycalc_svc.content
    assert "float " not in paycalc_svc.content

    # Verify traceability & metadata files persisted under legacyx/
    out_dir = Path(res.generation.output_dir)
    assert (out_dir / "legacyx" / "migration-plan.json").is_file()
    assert (out_dir / "legacyx" / "traceability.json").is_file()
    assert (out_dir / "legacyx" / "migration-report.json").is_file()
    assert len(res.generation.traceability) >= 20


def test_unsupported_constructs_and_file_io_reported_explicitly(tmp_path: Path) -> None:
    res = _run_fixture_migration(
        tmp_path,
        ["fileio/FILEPROC.cbl", "unsupported/CICSTEST.cbl", "multipara/MULTIPARA.cbl"],
    )
    assert res.report.unsupported_constructs_count >= 3
    assert len(res.report.warnings) >= 3
    cics_svc = next(f for f in res.generation.files if f.relative_path.endswith("CicstestService.java"))
    assert "UnsupportedOperationException" in cics_svc.content
    assert "LEGACYX_UNSUPPORTED" in cics_svc.content


def test_validator_blocks_float_double_and_unsafe_apis() -> None:
    validator = GeneratedCodeValidator()
    bad_files = [
        GeneratedFileRecord(
            relative_path="pom.xml",
            artifact_type="POM",
            sha256="a" * 64,
            line_count=1,
            content="<project/>",
        ),
        GeneratedFileRecord(
            relative_path="src/main/java/com/test/Bad.java",
            artifact_type="JAVA_SERVICE",
            sha256="b" * 64,
            line_count=5,
            content="package com.test;\npublic class Bad {\n  double rate = 0.1;\n  void f() { Runtime.getRuntime(); }\n}\n",
        ),
    ]
    res = validator.validate(bad_files)
    assert res.is_valid is False
    codes = {d.code for d in res.diagnostics}
    assert "FLOATING_POINT_PROHIBITED" in codes
    assert "FORBIDDEN_RUNTIME_EXEC" in codes


def test_isolated_docker_compiler_enforces_sandbox_flags_and_links_errors(tmp_path: Path) -> None:
    captured_cmds: list[list[str]] = []

    def _mock_docker_fail(cmd: list[str], timeout: int) -> CommandOutput:
        captured_cmds.append(cmd)
        return CommandOutput(
            exit_code=1,
            stdout="",
            stderr="[ERROR] /work/target/build/src/main/java/com/legacyx/migrated/arith01/Arith01Service.java:[42,15] cannot find symbol\n",
        )

    compiler = CompilationService(
        docker_image="legacyx-java-runner:latest",
        timeout_seconds=30,
        runner=_mock_docker_fail,
        docker_path_override="/usr/bin/docker",
    )
    res = _run_fixture_migration(
        tmp_path,
        ["arithmetic/ARITH01.cbl"],
        llm=_MockPlannerLLM(),
        compiler=compiler,
    )
    assert res.plan.planning_mode == "HYBRID_AI"
    assert res.compilation.status == "COMPILE_FAILED"
    assert res.compilation.executed_in_sandbox is True
    assert len(res.compilation.diagnostics) == 1
    assert res.compilation.diagnostics[0].line == 42

    cmd = captured_cmds[0]
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
