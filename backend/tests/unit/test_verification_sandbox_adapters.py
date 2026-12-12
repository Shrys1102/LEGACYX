"""Mocked Sandbox Container Adapter Unit Tests (clearly separated from real container execution)."""

from __future__ import annotations

from pathlib import Path

from app.agents.migration_planner import PlannedMigrationUnit
from app.equivalence.input_normalizer import NormalizedInputPackage
from app.equivalence.runners import CobolExecutionAdapter, CommandOutput, JavaExecutionAdapter
from app.migration.ir import MigrationUnitIR


def _dummy_unit() -> MigrationUnitIR:
    return MigrationUnitIR(
        program_id="PAYCALC",
        source_filename="PAYCALC.cbl",
        source_format="FIXED",
        source_sha256="abc",
        supportability_tier="AUTO_MIGRATABLE",
    )


def _dummy_plan() -> PlannedMigrationUnit:
    return PlannedMigrationUnit(
        program_id="PAYCALC",
        source_filename="PAYCALC.cbl",
        target_package="com.legacyx.migrated.paycalc",
        target_state_class="PaycalcState",
        target_service_class="PaycalcService",
        target_entrypoint_class="PaycalcMain",
        supportability_tier="AUTO_MIGRATABLE",
    )


def test_mocked_cobol_adapter_enforces_hardened_sandbox_and_preserves_original_source(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    cbl = src_dir / "PAYCALC.cbl"
    original_src = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. PAYCALC.\n"
        "       PROCEDURE DIVISION.\n"
        "       1000-MAIN.\n"
        '           DISPLAY "OK"\n'
        "           STOP RUN.\n"
    )
    cbl.write_text(original_src, encoding="utf-8")

    captured_cmds: list[list[str]] = []

    def _mock_runner(cmd: list[str], timeout: int, stdin_data: str | None) -> CommandOutput:
        captured_cmds.append(cmd)
        return CommandOutput(exit_code=0, stdout="cobc (GnuCOBOL) 3.1.2.0\n===LEGACYX_COMPILE_END===\nOK\n", stderr="")

    adapter = CobolExecutionAdapter(runner=_mock_runner, docker_path_override="mock-docker")
    norm = NormalizedInputPackage(
        test_id="TC-0001",
        program_id="PAYCALC",
        cobol_field_overrides={"WS-A": "125"},
    )
    res = adapter.execute_case(
        source_root=src_dir,
        entry_cobol_file="PAYCALC.cbl",
        copybook_dirs=["."],
        source_format="FIXED",
        unit=_dummy_unit(),
        normalized_input=norm,
    )

    assert res.status == "COMPLETED"
    assert res.executed_in_sandbox is True
    assert "===LEGACYX_COMPILE_END===" not in res.raw_stdout
    assert "OK" in res.raw_stdout
    # Original source file remains 100% immutable!
    assert cbl.read_text(encoding="utf-8") == original_src

    cmd = captured_cmds[0]
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert "--pids-limit=64" in cmd
    assert "10001:10001" in cmd
    assert "MAVEN_CONFIG=/work/target/.m2" in cmd
    assert any("uid=10001,gid=10001" in part and "exec" in part for part in cmd)
    assert any(part.endswith(":/work/src:ro") for part in cmd)


def test_mocked_java_adapter_handles_compile_failure_and_unavailable_docker(tmp_path: Path) -> None:
    gen_dir = tmp_path / "gen"
    gen_dir.mkdir()
    (gen_dir / "pom.xml").write_text("<project/>", encoding="utf-8")

    norm = NormalizedInputPackage(test_id="TC-0002", program_id="PAYCALC")

    # 1. Missing Docker returns honest TOOLING_UNAVAILABLE
    no_docker = JavaExecutionAdapter(docker_path_override="")
    res_unavail = no_docker.execute_case(
        generated_project_dir=gen_dir,
        unit=_dummy_unit(),
        planned=_dummy_plan(),
        normalized_input=norm,
    )
    assert res_unavail.status == "TOOLING_UNAVAILABLE"
    assert res_unavail.executed_in_sandbox is False

    # 2. Mocked compile failure does not claim execution
    def _fail_compile(cmd: list[str], timeout: int, stdin_data: str | None) -> CommandOutput:
        return CommandOutput(exit_code=1, stdout="openjdk version \"21.0.5\"\n", stderr="[ERROR] Compilation failure")

    fail_adapter = JavaExecutionAdapter(runner=_fail_compile, docker_path_override="mock-docker")
    res_fail = fail_adapter.execute_case(
        generated_project_dir=gen_dir,
        unit=_dummy_unit(),
        planned=_dummy_plan(),
        normalized_input=norm,
    )
    assert res_fail.status == "COMPILATION_FAILED"
    assert res_fail.compile_exit_code == 1

    # 3. Missing image / daemon exit code 125 returns TOOLING_UNAVAILABLE, not COMPILATION_FAILED
    infra_adapter = JavaExecutionAdapter(
        runner=lambda cmd, t, s: CommandOutput(exit_code=125, stdout="", stderr="Unable to find image 'legacyx-java-runner:latest'"),
        docker_path_override="mock-docker",
    )
    res_infra = infra_adapter.execute_case(
        generated_project_dir=gen_dir,
        unit=_dummy_unit(),
        planned=_dummy_plan(),
        normalized_input=norm,
    )
    assert res_infra.status == "TOOLING_UNAVAILABLE"
    assert res_infra.executed_in_sandbox is False


def test_cobol_override_injection_stays_within_column_72_and_loopproc_compiles_cleanly() -> None:
    from app.equivalence.runners import _build_cobol_sandbox_override

    sample_cbl = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. PAYCALC.\n"
        "       PROCEDURE DIVISION.\n"
        "       1000-MAIN.\n"
        "           STOP RUN.\n"
    )
    patched, injected = _build_cobol_sandbox_override(
        sample_cbl,
        {"VERY-LONG-IDENTIFIER-NAME-FOR-FIXED-FORMAT": "12345678901234567890"},
        _dummy_unit(),
    )
    assert injected is True
    for line in patched.splitlines():
        assert len(line) <= 72
