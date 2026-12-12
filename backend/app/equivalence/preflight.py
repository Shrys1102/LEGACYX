"""Environment Preflight Service for M5 Equivalence Verification.

Probes actual executable availability, versions, Docker daemon health,
WSL2 readiness on Windows, and PostgreSQL connectivity without silently
installing system packages or executing untrusted code on the host.
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.db.session import check_database_health


class ToolProbeResult(BaseModel):
    """Real inspection record for an external toolchain binary."""

    tool: str
    available: bool
    path: str | None = None
    version: str | None = None
    detail: str


class EnvironmentCapabilityReport(BaseModel):
    """Honest preflight report describing runtime readiness for M5 verification."""

    overall_status: Literal["TOOLING_AVAILABLE", "TOOLING_UNAVAILABLE"]
    host_execution_blocked: bool = True
    sandbox_ready: bool = False
    os_platform: str
    java: ToolProbeResult
    javac: ToolProbeResult
    maven: ToolProbeResult
    gnucobol: ToolProbeResult
    docker: ToolProbeResult
    docker_daemon_running: bool = False
    docker_daemon_detail: str = ""
    cobol_image_available: bool = False
    java_image_available: bool = False
    wsl2_available: bool = False
    wsl2_detail: str = ""
    python: ToolProbeResult
    database: dict[str, Any] = Field(default_factory=dict)
    missing_tools: list[str] = Field(default_factory=list)
    install_instructions: dict[str, str] = Field(default_factory=dict)


def _run_probe(cmd: list[str], timeout: int = 5) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def _probe_binary(name: str, version_args: list[str]) -> ToolProbeResult:
    path = shutil.which(name)
    if not path:
        return ToolProbeResult(
            tool=name,
            available=False,
            path=None,
            version=None,
            detail=f"Executable '{name}' was not found on PATH.",
        )
    rc, out, err = _run_probe([path, *version_args])
    combined = out or err
    first_line = combined.splitlines()[0].strip() if combined else f"exit_code={rc}"
    return ToolProbeResult(
        tool=name,
        available=True,
        path=path,
        version=first_line,
        detail=f"Detected at {path}",
    )


class EnvironmentPreflightService:
    """Evaluates real host & sandbox toolchain readiness cleanly and honestly."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def probe(self) -> EnvironmentCapabilityReport:
        java_probe = _probe_binary("java", ["-version"])
        javac_probe = _probe_binary("javac", ["-version"])
        mvn_probe = _probe_binary("mvn", ["-version"])
        cobc_probe = _probe_binary("cobc", ["--version"])
        docker_probe = _probe_binary("docker", ["--version"])
        python_probe = ToolProbeResult(
            tool="python",
            available=True,
            path=sys.executable,
            version=platform.python_version(),
            detail=f"Python {platform.python_version()} active at {sys.executable}",
        )

        docker_daemon_running = False
        docker_daemon_detail = "Docker CLI not found; daemon check skipped."
        cobol_image_available = False
        java_image_available = False
        if docker_probe.available and docker_probe.path:
            rc, out, err = _run_probe([docker_probe.path, "info", "--format", "{{.ServerVersion}}"], timeout=8)
            if rc == 0 and out:
                docker_daemon_running = True
                docker_daemon_detail = f"Docker daemon reachable (Server {out.splitlines()[0]})."
                rc_c, _, _ = _run_probe([docker_probe.path, "image", "inspect", self.settings.docker_cobol_image], timeout=5)
                rc_j, _, _ = _run_probe([docker_probe.path, "image", "inspect", self.settings.docker_java_image], timeout=5)
                cobol_image_available = rc_c == 0
                java_image_available = rc_j == 0
            else:
                docker_daemon_detail = err or out or "Docker CLI present but daemon is not responding."

        wsl2_available = False
        wsl2_detail = "Not applicable on non-Windows host."
        if platform.system().lower() == "windows":
            wsl_bin = shutil.which("wsl")
            if wsl_bin:
                rc, out, err = _run_probe([wsl_bin, "--status"], timeout=6)
                txt = (out or err).replace("\x00", "")
                if rc == 0 and "not installed" not in txt.lower():
                    wsl2_available = True
                    wsl2_detail = txt.splitlines()[0] if txt else "WSL installed."
                else:
                    wsl2_available = False
                    wsl2_detail = "WSL executable present, but WSL2 distro/kernel is not installed."
            else:
                wsl2_detail = "wsl.exe not found."

        db_health = check_database_health(self.settings)

        missing: list[str] = []
        for probe in (java_probe, javac_probe, mvn_probe, cobc_probe, docker_probe):
            if not probe.available:
                missing.append(probe.tool)

        # Differential sandbox execution requires Docker daemon + both built sandbox images.
        sandbox_ready = bool(docker_probe.available and docker_daemon_running and cobol_image_available and java_image_available)
        overall_status: Literal["TOOLING_AVAILABLE", "TOOLING_UNAVAILABLE"] = (
            "TOOLING_AVAILABLE" if sandbox_ready else "TOOLING_UNAVAILABLE"
        )

        instructions: dict[str, str] = {}
        if "docker" in missing or not docker_daemon_running:
            if platform.system().lower() == "windows":
                instructions["docker"] = (
                    "Install WSL2 ('wsl --install') and Docker Desktop ('winget install Docker.DockerDesktop'), "
                    "then build sandbox images: docker build -f docker/cobol-runner.Dockerfile -t legacyx-cobol-runner:latest . "
                    "and docker build -f docker/java-runner.Dockerfile -t legacyx-java-runner:latest ."
                )
            else:
                instructions["docker"] = (
                    "Install Docker Engine, start dockerd, and build docker/cobol-runner.Dockerfile "
                    "and docker/java-runner.Dockerfile."
                )
        if "java" in missing or "javac" in missing:
            instructions["jdk21"] = (
                "Install Eclipse Temurin JDK 21 ('winget install EclipseAdoptium.Temurin.21.JDK' on Windows "
                "or 'apt-get install temurin-21-jdk' inside container)."
            )
        if "mvn" in missing:
            instructions["maven"] = (
                "Install Apache Maven 3.9+ ('winget install Apache.Maven' or use docker/java-runner.Dockerfile)."
            )
        if "cobc" in missing:
            instructions["gnucobol"] = (
                "Install GnuCOBOL inside isolated container via docker/cobol-runner.Dockerfile "
                "(Debian/Ubuntu package 'gnucobol' >= 3.1)."
            )
        if db_health.status != "connected":
            instructions["postgresql"] = (
                "Configure DATABASE_URL in .env (e.g. postgresql+psycopg://user:pass@localhost:5432/legacyx) "
                "and run 'alembic upgrade head'."
            )

        return EnvironmentCapabilityReport(
            overall_status=overall_status,
            host_execution_blocked=True,
            sandbox_ready=sandbox_ready,
            os_platform=platform.platform(),
            java=java_probe,
            javac=javac_probe,
            maven=mvn_probe,
            gnucobol=cobc_probe,
            docker=docker_probe,
            docker_daemon_running=docker_daemon_running,
            docker_daemon_detail=docker_daemon_detail,
            cobol_image_available=cobol_image_available,
            java_image_available=java_image_available,
            wsl2_available=wsl2_available,
            wsl2_detail=wsl2_detail,
            python=python_probe,
            database=db_health.model_dump(),
            missing_tools=missing,
            install_instructions=instructions,
        )
