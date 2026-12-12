"""Isolated Docker-only Execution Adapters for GnuCOBOL and Generated Java 21."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel, Field

from app.agents.migration_planner import PlannedMigrationUnit, to_camel_case
from app.core.config import get_settings
from app.equivalence.input_normalizer import NormalizedInputPackage
from app.migration.ir import MigrationUnitIR


@dataclass(frozen=True)
class CommandOutput:
    """Captured output from an isolated container invocation."""

    exit_code: int
    stdout: str
    stderr: str


RunnerFn = Callable[[list[str], int, str | None], CommandOutput]


def _default_docker_runner(cmd: list[str], timeout_seconds: int, stdin_data: str | None = None) -> CommandOutput:
    proc = subprocess.run(
        cmd,
        input=stdin_data,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    return CommandOutput(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


class SandboxExecutionResult(BaseModel):
    """Execution metadata and raw channels from running either COBOL or Java in isolation."""

    runtime_target: Literal["COBOL", "JAVA"]
    test_id: str
    program_id: str
    status: Literal[
        "COMPLETED",
        "TOOLING_UNAVAILABLE",
        "COMPILATION_FAILED",
        "EXECUTION_FAILED",
        "TIMEOUT",
    ]
    executed_in_sandbox: bool = False
    docker_image: str
    compiler_version: str | None = None
    runtime_version: str | None = None
    compile_exit_code: int | None = None
    compile_stdout: str = ""
    compile_stderr: str = ""
    exit_code: int | None = None
    raw_stdout: str = ""
    raw_stderr: str = ""
    output_files: dict[str, str] = Field(default_factory=dict)
    input_representation: dict[str, object] = Field(default_factory=dict)
    duration_ms: int = 0
    detail: str = ""


def _hardened_docker_base(
    *,
    docker_bin: str,
    src_mount: str,
    work_tmpfs_size: str = "128m",
    memory_limit: str | None = None,
    cpus: str | None = None,
    pids_limit: int | None = None,
) -> list[str]:
    cfg = get_settings()
    mem = memory_limit or cfg.execution_memory_limit
    cpu_val = cpus or cfg.execution_cpus
    pids = pids_limit or cfg.execution_pids_limit
    return [
        docker_bin,
        "run",
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--pids-limit={pids}",
        f"--memory={mem}",
        f"--cpus={cpu_val}",
        "--user",
        "10001:10001",
        "-e",
        "MAVEN_CONFIG=/work/target/.m2",
        "-v",
        f"{src_mount}:/work/src:ro",
        "--tmpfs",
        f"/work/target:rw,nosuid,nodev,exec,uid=10001,gid=10001,size={work_tmpfs_size}",
    ]


def _split_compile_and_run_stdout(raw: str) -> tuple[str, str, dict[str, str]]:
    """Split driver markers LEGACYX_COMPILE_END, LEGACYX_RUN_END, LEGACYX_OUT_FILE."""
    compile_out = ""
    run_out = raw
    if "===LEGACYX_COMPILE_END===" in raw:
        compile_out, run_out = raw.split("===LEGACYX_COMPILE_END===", 1)

    files: dict[str, str] = {}
    cleaned_lines: list[str] = []
    for line in run_out.splitlines():
        if line.startswith("LEGACYX_OUTPUT_FILE:"):
            try:
                payload = json.loads(line[len("LEGACYX_OUTPUT_FILE:") :])
                files[str(payload["name"])] = str(payload["content"])
                continue
            except Exception:
                pass
        cleaned_lines.append(line)
    return compile_out.strip(), "\n".join(cleaned_lines), files


def _build_cobol_sandbox_override(
    original_cobol_text: str,
    overrides: dict[str, str],
    unit: MigrationUnitIR | None,
) -> tuple[str, bool]:
    """Produce an immutable-safe sandbox copy injecting test vector MOVE initializers before PROCEDURE body."""
    if not overrides:
        return original_cobol_text, False

    var_types = {v.name: v for v in unit.variables} if unit else {}
    lines = original_cobol_text.splitlines()
    proc_idx = next((i for i, l in enumerate(lines) if "PROCEDURE DIVISION" in l.upper()), None)
    if proc_idx is None:
        return original_cobol_text, False

    # Insert deterministic MOVE statements right after first paragraph header (or right after PROCEDURE DIVISION)
    insert_at = proc_idx + 1
    while insert_at < len(lines) and (not lines[insert_at].strip() or lines[insert_at].lstrip().startswith("*")):
        insert_at += 1
    if insert_at < len(lines) and re.match(r"^[A-Z0-9-]+\.\s*$", lines[insert_at].strip(), re.IGNORECASE):
        insert_at += 1

    injected: list[str] = []
    for name, val in overrides.items():
        v = var_types.get(name.upper())
        if v and v.canonical_type in ("ALPHANUMERIC", "ALPHABETIC", "EDITED"):
            esc = str(val).replace('"', '""')
            stmt = f'           MOVE SPACES TO {name.upper()}' if esc == "" else f'           MOVE "{esc}" TO {name.upper()}'
            if len(stmt) <= 72:
                injected.append(stmt)
            else:
                injected.append(f'           MOVE "{esc[:50]}"')
                injected.append(f"               TO {name.upper()}")
        else:
            stmt = f"           MOVE {val} TO {name.upper()}"
            if len(stmt) <= 72:
                injected.append(stmt)
            else:
                injected.append(f"           MOVE {val}")
                injected.append(f"               TO {name.upper()}")

    rebuilt = [*lines[:insert_at], *injected, *lines[insert_at:]]
    return "\n".join(rebuilt) + "\n", True


class CobolExecutionAdapter:
    """Compiles & executes original COBOL programs via GnuCOBOL inside isolated Docker containers."""

    def __init__(
        self,
        *,
        docker_image: str = "legacyx-cobol-runner:latest",
        timeout_seconds: int = 15,
        runner: RunnerFn | None = None,
        docker_path_override: str | None = None,
    ) -> None:
        self.docker_image = docker_image
        self.timeout_seconds = timeout_seconds
        self._runner = runner or _default_docker_runner
        self._docker_path_override = docker_path_override

    def execute_case(
        self,
        *,
        source_root: Path,
        entry_cobol_file: str,
        copybook_dirs: list[str],
        source_format: str,
        unit: MigrationUnitIR | None,
        normalized_input: NormalizedInputPackage,
    ) -> SandboxExecutionResult:
        docker_bin = self._docker_path_override if self._docker_path_override is not None else shutil.which("docker")
        if not docker_bin:
            return SandboxExecutionResult(
                runtime_target="COBOL",
                test_id=normalized_input.test_id,
                program_id=normalized_input.program_id,
                status="TOOLING_UNAVAILABLE",
                executed_in_sandbox=False,
                docker_image=self.docker_image,
                input_representation={
                    "cobol_stdin": normalized_input.cobol_stdin,
                    "cobol_field_overrides": normalized_input.cobol_field_overrides,
                    "transformations": normalized_input.transformations_applied,
                },
                detail="Docker Engine is unavailable; GnuCOBOL sandbox execution blocked to protect host.",
            )

        with tempfile.TemporaryDirectory(prefix="legacyx_cobol_harness_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            orig_path = source_root / entry_cobol_file
            orig_text = orig_path.read_text(encoding="utf-8", errors="replace") if orig_path.is_file() else ""
            patched_text, was_injected = _build_cobol_sandbox_override(
                orig_text,
                normalized_input.cobol_field_overrides,
                unit,
            )

            # Write read-only staging mirror preserving original copybooks and patched harness copy
            for p in source_root.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(source_root)
                    dest = tmp_path / "src" / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(p.read_bytes())

            entry_dest = tmp_path / "src" / entry_cobol_file
            entry_dest.parent.mkdir(parents=True, exist_ok=True)
            entry_dest.write_text(patched_text, encoding="utf-8")

            for fname, fcontent in normalized_input.cobol_file_inputs.items():
                fdest = tmp_path / "src" / "inputs" / fname
                fdest.parent.mkdir(parents=True, exist_ok=True)
                fdest.write_text(fcontent, encoding="utf-8")

            abs_src = str((tmp_path / "src").resolve())
            free_flag = "-free" if str(source_format).upper() == "FREE" else ""
            inc_flags = " ".join(f"-I /work/target/build/{d}" for d in copybook_dirs)
            compile_cmd = (
                f"mkdir -p /work/target/tmp /work/target/home && "
                f"export TMPDIR=/work/target/tmp HOME=/work/target/home && "
                f"cp -r /work/src /work/target/build && "
                f"cd /work/target/build && "
                f"cobc --version | head -n 1 && "
                f"cobc -x {free_flag} {inc_flags} -o /work/target/prog /work/target/build/{entry_cobol_file} && "
                f"echo '===LEGACYX_COMPILE_END===' && "
                f"/work/target/prog"
            )

            cmd = [
                *_hardened_docker_base(docker_bin=docker_bin, src_mount=abs_src),
                self.docker_image,
                "sh",
                "-c",
                compile_cmd,
            ]

            t0 = time.perf_counter()
            try:
                out = self._runner(cmd, self.timeout_seconds, normalized_input.cobol_stdin or None)
            except subprocess.TimeoutExpired:
                return SandboxExecutionResult(
                    runtime_target="COBOL",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="TIMEOUT",
                    executed_in_sandbox=True,
                    docker_image=self.docker_image,
                    input_representation={
                        "cobol_stdin": normalized_input.cobol_stdin,
                        "cobol_field_overrides": normalized_input.cobol_field_overrides,
                        "driver_injected": was_injected,
                        "transformations": normalized_input.transformations_applied,
                    },
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    detail=f"GnuCOBOL sandbox exceeded timeout of {self.timeout_seconds}s.",
                )

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if out.exit_code in (125, 126, 127) or any(
                m in out.stderr.lower()
                for m in ("cannot connect to the docker daemon", "unable to find image", "no such image", "error during connect")
            ):
                return SandboxExecutionResult(
                    runtime_target="COBOL",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="TOOLING_UNAVAILABLE",
                    executed_in_sandbox=False,
                    docker_image=self.docker_image,
                    exit_code=out.exit_code,
                    raw_stderr=out.stderr,
                    duration_ms=elapsed_ms,
                    detail="Docker daemon or legacyx-cobol-runner container image is unavailable.",
                )

            has_compile_marker = "===LEGACYX_COMPILE_END===" in out.stdout
            compile_out, run_out, files = _split_compile_and_run_stdout(out.stdout)
            compiler_ver = compile_out.splitlines()[0] if compile_out else None

            if out.exit_code != 0 and not has_compile_marker:
                return SandboxExecutionResult(
                    runtime_target="COBOL",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="COMPILATION_FAILED",
                    executed_in_sandbox=True,
                    docker_image=self.docker_image,
                    compiler_version=compiler_ver,
                    compile_exit_code=out.exit_code,
                    compile_stdout=compile_out,
                    compile_stderr=out.stderr,
                    raw_stdout="",
                    raw_stderr=out.stderr,
                    input_representation={
                        "cobol_stdin": normalized_input.cobol_stdin,
                        "cobol_field_overrides": normalized_input.cobol_field_overrides,
                        "driver_injected": was_injected,
                        "transformations": normalized_input.transformations_applied,
                    },
                    duration_ms=elapsed_ms,
                    detail="GnuCOBOL compilation failed inside isolated container.",
                )

            status_val: Literal["COMPLETED", "EXECUTION_FAILED"] = (
                "COMPLETED" if out.exit_code == 0 else "EXECUTION_FAILED"
            )
            return SandboxExecutionResult(
                runtime_target="COBOL",
                test_id=normalized_input.test_id,
                program_id=normalized_input.program_id,
                status=status_val,
                executed_in_sandbox=True,
                docker_image=self.docker_image,
                compiler_version=compiler_ver or "gnucobol",
                runtime_version=compiler_ver or "libcob",
                compile_exit_code=0,
                compile_stdout=compile_out,
                compile_stderr="",
                exit_code=out.exit_code,
                raw_stdout=run_out,
                raw_stderr=out.stderr,
                output_files=files,
                input_representation={
                    "cobol_stdin": normalized_input.cobol_stdin,
                    "cobol_field_overrides": normalized_input.cobol_field_overrides,
                    "driver_injected": was_injected,
                    "transformations": normalized_input.transformations_applied,
                },
                duration_ms=elapsed_ms,
                detail="GnuCOBOL sandbox run finished." if out.exit_code == 0 else f"COBOL exited with code {out.exit_code}.",
            )


def _generate_java_diff_driver(
    *,
    unit: MigrationUnitIR,
    planned: PlannedMigrationUnit,
    overrides: dict[str, str],
) -> str:
    var_by_name = {v.name: v for v in unit.variables}
    pkg = planned.target_package
    state_cls = planned.target_state_class
    svc_cls = planned.target_service_class

    assign_lines: list[str] = []
    for raw_name, raw_val in overrides.items():
        up = raw_name.strip().upper()
        v = var_by_name.get(up)
        if v is None or v.is_group or v.level in (66, 88) or v.occurs_max:
            continue
        field_name = to_camel_case(up)
        if v.canonical_type == "NUMERIC_DECIMAL":
            digits = v.digits or 9
            scale = v.scale or 2
            signed = "true" if v.signed else "false"
            assign_lines.append(
                f'        state.{field_name} = CobolDecimal.of("{raw_val}", {digits}, {scale}, {signed});'
            )
        elif v.canonical_type == "NUMERIC_INTEGER":
            digits = v.digits or 5
            signed = "true" if v.signed else "false"
            cast_t = "long" if digits >= 10 else "int"
            assign_lines.append(
                f'        state.{field_name} = ({cast_t}) CobolDecimal.assignInt(Long.parseLong("{raw_val.split(".")[0]}"), {digits}, {signed}, null);'
            )
        else:
            ln = v.length or max(1, len(raw_val))
            esc = raw_val.replace('"', '\\"')
            assign_lines.append(f'        state.{field_name} = CobolString.fixedWidth("{esc}", {ln});')

    lines = [
        f"package {pkg};",
        "",
        "import com.legacyx.migrated.runtime.CobolDecimal;",
        "import com.legacyx.migrated.runtime.CobolString;",
        "",
        "public final class LegacyxDiffDriver {",
        "    public static void main(String[] args) {",
        f"        {state_cls} state = new {state_cls}();",
        *assign_lines,
        f"        {svc_cls} service = new {svc_cls}(state);",
        "        for (String line : service.execute()) {",
        "            System.out.println(line);",
        "        }",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


class JavaExecutionAdapter:
    """Compiles & executes generated Java 21 Maven projects strictly inside isolated Docker containers."""

    def __init__(
        self,
        *,
        docker_image: str = "legacyx-java-runner:latest",
        timeout_seconds: int = 30,
        runner: RunnerFn | None = None,
        docker_path_override: str | None = None,
    ) -> None:
        self.docker_image = docker_image
        self.timeout_seconds = timeout_seconds
        self._runner = runner or _default_docker_runner
        self._docker_path_override = docker_path_override

    def execute_case(
        self,
        *,
        generated_project_dir: Path,
        unit: MigrationUnitIR,
        planned: PlannedMigrationUnit,
        normalized_input: NormalizedInputPackage,
    ) -> SandboxExecutionResult:
        docker_bin = self._docker_path_override if self._docker_path_override is not None else shutil.which("docker")
        if not docker_bin:
            return SandboxExecutionResult(
                runtime_target="JAVA",
                test_id=normalized_input.test_id,
                program_id=normalized_input.program_id,
                status="TOOLING_UNAVAILABLE",
                executed_in_sandbox=False,
                docker_image=self.docker_image,
                input_representation={
                    "java_stdin": normalized_input.java_stdin,
                    "java_field_overrides": normalized_input.java_field_overrides,
                    "transformations": normalized_input.transformations_applied,
                },
                detail="Docker Engine is unavailable; Java 21 sandbox execution blocked to protect host.",
            )

        if not (generated_project_dir / "pom.xml").is_file() and self._docker_path_override is None:
            return SandboxExecutionResult(
                runtime_target="JAVA",
                test_id=normalized_input.test_id,
                program_id=normalized_input.program_id,
                status="COMPILATION_FAILED",
                executed_in_sandbox=False,
                docker_image=self.docker_image,
                detail=f"Missing Maven pom.xml inside {generated_project_dir}.",
            )

        with tempfile.TemporaryDirectory(prefix="legacyx_java_harness_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            stage_src = tmp_path / "src"
            stage_src.mkdir(parents=True, exist_ok=True)
            if generated_project_dir.exists():
                for p in generated_project_dir.rglob("*"):
                    if p.is_file():
                        dest = stage_src / p.relative_to(generated_project_dir)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(p.read_bytes())

            pkg_path = planned.target_package.replace(".", "/")
            driver_code = _generate_java_diff_driver(
                unit=unit,
                planned=planned,
                overrides=normalized_input.java_field_overrides,
            )
            driver_path = stage_src / "src" / "main" / "java" / pkg_path / "LegacyxDiffDriver.java"
            driver_path.parent.mkdir(parents=True, exist_ok=True)
            driver_path.write_text(driver_code, encoding="utf-8")

            abs_src = str(stage_src.resolve())
            fqcn = f"{planned.target_package}.LegacyxDiffDriver"
            script = (
                "mkdir -p /work/target/tmp /work/target/home /work/target/.m2 && "
                "export TMPDIR=/work/target/tmp HOME=/work/target/home && "
                "cp -r /work/src /work/target/build && "
                "cd /work/target/build && "
                "java -version 2>&1 | head -n 1 && "
                "mvn -B -o -Dmaven.repo.local=/opt/m2-repo "
                "-Djava.io.tmpdir=/work/target/tmp -Duser.home=/work/target/home compile && "
                "echo '===LEGACYX_COMPILE_END===' && "
                f"java -Djava.io.tmpdir=/work/target/tmp -cp target/classes {fqcn}"
            )
            cmd = [
                *_hardened_docker_base(docker_bin=docker_bin, src_mount=abs_src),
                self.docker_image,
                "sh",
                "-c",
                script,
            ]

            t0 = time.perf_counter()
            try:
                out = self._runner(cmd, self.timeout_seconds, normalized_input.java_stdin or None)
            except subprocess.TimeoutExpired:
                return SandboxExecutionResult(
                    runtime_target="JAVA",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="TIMEOUT",
                    executed_in_sandbox=True,
                    docker_image=self.docker_image,
                    input_representation={
                        "java_stdin": normalized_input.java_stdin,
                        "java_field_overrides": normalized_input.java_field_overrides,
                        "transformations": normalized_input.transformations_applied,
                    },
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    detail=f"Java 21 sandbox exceeded timeout of {self.timeout_seconds}s.",
                )

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if out.exit_code in (125, 126, 127) or any(
                m in out.stderr.lower()
                for m in ("cannot connect to the docker daemon", "unable to find image", "no such image", "error during connect")
            ):
                return SandboxExecutionResult(
                    runtime_target="JAVA",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="TOOLING_UNAVAILABLE",
                    executed_in_sandbox=False,
                    docker_image=self.docker_image,
                    exit_code=out.exit_code,
                    raw_stderr=out.stderr,
                    duration_ms=elapsed_ms,
                    detail="Docker daemon or legacyx-java-runner container image is unavailable.",
                )

            has_compile_marker = "===LEGACYX_COMPILE_END===" in out.stdout
            compile_out, run_out, files = _split_compile_and_run_stdout(out.stdout)
            java_ver = compile_out.splitlines()[0] if compile_out else "OpenJDK 21"

            if out.exit_code != 0 and not has_compile_marker:
                return SandboxExecutionResult(
                    runtime_target="JAVA",
                    test_id=normalized_input.test_id,
                    program_id=normalized_input.program_id,
                    status="COMPILATION_FAILED",
                    executed_in_sandbox=True,
                    docker_image=self.docker_image,
                    compiler_version="Maven / javac 21",
                    runtime_version=java_ver,
                    compile_exit_code=out.exit_code,
                    compile_stdout=compile_out,
                    compile_stderr=out.stderr,
                    raw_stderr=out.stderr,
                    input_representation={
                        "java_stdin": normalized_input.java_stdin,
                        "java_field_overrides": normalized_input.java_field_overrides,
                        "transformations": normalized_input.transformations_applied,
                    },
                    duration_ms=elapsed_ms,
                    detail="Maven compilation failed inside isolated container.",
                )

            status_val: Literal["COMPLETED", "EXECUTION_FAILED"] = (
                "COMPLETED" if out.exit_code == 0 else "EXECUTION_FAILED"
            )
            return SandboxExecutionResult(
                runtime_target="JAVA",
                test_id=normalized_input.test_id,
                program_id=normalized_input.program_id,
                status=status_val,
                executed_in_sandbox=True,
                docker_image=self.docker_image,
                compiler_version="Maven / javac 21",
                runtime_version=java_ver,
                compile_exit_code=0,
                compile_stdout=compile_out,
                compile_stderr="",
                exit_code=out.exit_code,
                raw_stdout=run_out,
                raw_stderr=out.stderr,
                output_files=files,
                input_representation={
                    "java_stdin": normalized_input.java_stdin,
                    "java_field_overrides": normalized_input.java_field_overrides,
                    "transformations": normalized_input.transformations_applied,
                },
                duration_ms=elapsed_ms,
                detail="Java 21 sandbox run finished." if out.exit_code == 0 else f"Java exited with code {out.exit_code}.",
            )
