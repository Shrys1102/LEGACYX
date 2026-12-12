"""Isolated Docker-only Maven compilation service (never executes generated code on host)."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.migration.java_generator import MigrationTraceabilityEntry

_MVN_ERROR_RE = re.compile(r"\[ERROR\]\s+(?:/work/target/build/)?([^:\s]+\.java):\[(\d+),(\d+)\]\s*(.+)")


class CompilerDiagnostic(BaseModel):
    file: str
    line: int | None = None
    column: int | None = None
    message: str
    linked_ir_node_id: str | None = None
    linked_cobol_file: str | None = None
    linked_cobol_line: int | None = None


class CompilationResult(BaseModel):
    status: str  # COMPILED | COMPILE_FAILED | TOOLING_UNAVAILABLE | TIMEOUT
    executed_in_sandbox: bool = False
    docker_image: str
    exit_code: int | None = None
    detail: str
    diagnostics: list[CompilerDiagnostic] = Field(default_factory=list)
    stdout_tail: str = ""
    stderr_tail: str = ""


@dataclass(frozen=True)
class CommandOutput:
    exit_code: int
    stdout: str
    stderr: str


CommandRunner = Callable[[list[str], int], CommandOutput]


def _default_docker_runner(cmd: list[str], timeout_seconds: int) -> CommandOutput:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    return CommandOutput(exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


class CompilationService:
    """Compiles generated Java 21 Maven projects strictly inside an isolated Docker container."""

    def __init__(
        self,
        *,
        docker_image: str | None = None,
        timeout_seconds: int = 45,
        runner: CommandRunner | None = None,
        docker_path_override: str | None = None,
        memory_limit: str | None = None,
        cpus: str | None = None,
        pids_limit: int | None = None,
    ) -> None:
        cfg = get_settings()
        self.docker_image = docker_image or cfg.docker_java_image
        self.timeout_seconds = timeout_seconds
        self._runner = runner or _default_docker_runner
        self._docker_path_override = docker_path_override
        self._memory_limit = memory_limit or cfg.execution_memory_limit
        self._cpus = cpus or cfg.execution_cpus
        self._pids_limit = max(pids_limit or cfg.execution_pids_limit, 128)

    def compile_project(
        self,
        *,
        project_dir: Path,
        traceability: list[MigrationTraceabilityEntry],
    ) -> CompilationResult:
        docker_bin = self._docker_path_override if self._docker_path_override is not None else shutil.which("docker")
        if not docker_bin:
            return CompilationResult(
                status="TOOLING_UNAVAILABLE",
                executed_in_sandbox=False,
                docker_image=self.docker_image,
                detail=(
                    "Docker Engine is not available on this host. Host execution of generated Java is blocked "
                    "for security. Install Docker and build docker/java-runner.Dockerfile to run isolated Maven compilation."
                ),
            )

        abs_dir = str(project_dir.resolve())
        cmd = [
            docker_bin,
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            f"--pids-limit={self._pids_limit}",
            f"--memory={self._memory_limit}",
            f"--cpus={self._cpus}",
            "--user",
            "10001:10001",
            "-e",
            "MAVEN_CONFIG=/work/target/.m2",
            "-v",
            f"{abs_dir}:/work/src:ro",
            "--tmpfs",
            "/work/target:rw,nosuid,nodev,exec,uid=10001,gid=10001,size=128m",
            self.docker_image,
            "sh",
            "-c",
            (
                "mkdir -p /work/target/tmp /work/target/home /work/target/.m2 && "
                "export TMPDIR=/work/target/tmp HOME=/work/target/home && "
                "cp -r /work/src /work/target/build && "
                "cd /work/target/build && "
                "mvn -B -o -Dmaven.repo.local=/opt/m2-repo "
                "-Djava.io.tmpdir=/work/target/tmp -Duser.home=/work/target/home test-compile"
            ),
        ]

        try:
            out = self._runner(cmd, self.timeout_seconds)
        except subprocess.TimeoutExpired:
            return CompilationResult(
                status="TIMEOUT",
                executed_in_sandbox=True,
                docker_image=self.docker_image,
                detail=f"Isolated Maven compilation exceeded {self.timeout_seconds}s timeout.",
            )

        if out.exit_code in (125, 126, 127) or any(
            marker in out.stderr.lower()
            for marker in ("cannot connect to the docker daemon", "unable to find image", "no such image", "error during connect")
        ):
            return CompilationResult(
                status="TOOLING_UNAVAILABLE",
                executed_in_sandbox=False,
                docker_image=self.docker_image,
                exit_code=out.exit_code,
                detail="Docker daemon or sandbox image legacyx-java-runner is unavailable.",
                stderr_tail=out.stderr[-1000:],
            )

        combined = f"{out.stdout}\n{out.stderr}"
        diagnostics = self._parse_diagnostics(combined, traceability)

        if out.exit_code == 0:
            return CompilationResult(
                status="COMPILED",
                executed_in_sandbox=True,
                docker_image=self.docker_image,
                exit_code=0,
                detail="Isolated Docker Maven compilation (mvn test-compile) succeeded.",
                diagnostics=diagnostics,
                stdout_tail=out.stdout[-2000:],
                stderr_tail=out.stderr[-1000:],
            )

        return CompilationResult(
            status="COMPILE_FAILED",
            executed_in_sandbox=True,
            docker_image=self.docker_image,
            exit_code=out.exit_code,
            detail=f"Isolated Maven compilation failed with exit code {out.exit_code}.",
            diagnostics=diagnostics,
            stdout_tail=out.stdout[-2000:],
            stderr_tail=out.stderr[-1000:],
        )

    @staticmethod
    def _parse_diagnostics(
        output: str,
        traceability: list[MigrationTraceabilityEntry],
    ) -> list[CompilerDiagnostic]:
        diags: list[CompilerDiagnostic] = []
        for match in _MVN_ERROR_RE.finditer(output):
            rel_file = match.group(1).lstrip("/")
            line_no = int(match.group(2))
            col_no = int(match.group(3))
            msg = match.group(4).strip()

            linked = next(
                (
                    t
                    for t in traceability
                    if t.generated_file.endswith(rel_file)
                    and t.target_start_line <= line_no <= t.target_end_line
                ),
                None,
            )
            diags.append(
                CompilerDiagnostic(
                    file=rel_file,
                    line=line_no,
                    column=col_no,
                    message=msg,
                    linked_ir_node_id=linked.ir_node_id if linked else None,
                    linked_cobol_file=linked.original_file if linked else None,
                    linked_cobol_line=linked.original_start_line if linked else None,
                )
            )
        return diags
