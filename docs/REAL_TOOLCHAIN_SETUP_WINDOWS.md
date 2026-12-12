# LEGACYX — Windows Real-Toolchain Setup Guide (GnuCOBOL + JDK 21 + Maven in Docker)

> **Security Principle:** LEGACYX **never** executes generated Java or uploaded COBOL directly on the Windows host. You do **not** need host-installed GnuCOBOL (`cobc`), JDK 21, or Maven on Windows — only **WSL2 + Docker Desktop** to run the pinned, network-disabled verification containers.

---

## 1. Host vs Container Responsibilities

| Component | Required on Windows Host? | Supplied Inside Docker Container? | Notes |
| :--- | :--- | :--- | :--- |
| **Python 3.12+ & `.venv`** | Yes | Yes (`backend.Dockerfile`) | FastAPI backend, parser, IR, test generator, semantic comparator |
| **Node.js 20+** | Yes (for local dev) | Yes (`frontend.Dockerfile`) | Vite + React + TypeScript Workspace UI |
| **WSL2 + Docker Desktop** | **Yes** (for M4 compile & M5 execution) | N/A (provides isolated Linux container runtime) | Required for `--network=none --read-only` isolation |
| **GnuCOBOL (`cobc`) + `gcc`** | Optional (No) | **Yes** (`docker/cobol-runner.Dockerfile`) | Debian bookworm-slim + `gnucobol` |
| **Eclipse Temurin JDK 21 + Maven 3.9.9** | Optional (No) | **Yes** (`docker/java-runner.Dockerfile`) | Pre-warmed offline `/opt/m2-repo` cache |
| **PostgreSQL 16+** | Recommended (`psql` / Docker) | Yes (`docker-compose.yml`) | Stores versioned migrations, verification runs, repairs |

---

## 2. Step-by-Step Windows Installation (Manual Approval Required)

### Step A: Run Preflight Check
From repository root (`CodeRed'26`):
```powershell
powershell -ExecutionPolicy Bypass -File scripts/preflight.ps1
```

### Step B: Enable WSL2 (Required for Docker Desktop Linux Containers)
Open an **Administrator PowerShell** prompt and run:
```powershell
wsl --install
```
Reboot Windows if prompted, then verify WSL2 kernel readiness:
```powershell
wsl --status
wsl -l -v
```

### Step C: Install Docker Desktop
Install Docker Desktop via `winget` (or official installer):
```powershell
winget install -e --id Docker.DockerDesktop
```
Start Docker Desktop and wait until the Linux engine reports healthy:
```powershell
docker info --format "{{.ServerVersion}}"
```

### Step D: Build Reproducible LEGACYX Verification Runner Images
From repository root (`CodeRed'26`):
```powershell
docker compose -f docker-compose.verification.yml build
```
*(Equivalent manual build commands)*:
```powershell
docker build -f docker/cobol-runner.Dockerfile -t legacyx-cobol-runner:latest .
docker build -f docker/java-runner.Dockerfile -t legacyx-java-runner:latest .
```

### Step E: Verify Built Images & Offline Sandbox Constraints
Confirm both containers start cleanly offline and non-root (`sandbox`, UID `10001`):
```powershell
docker run --rm --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges legacyx-cobol-runner:latest cobc --version
docker run --rm --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges legacyx-java-runner:latest mvn -B -o -Dmaven.repo.local=/opt/m2-repo --version
```

### Step F: Configure PostgreSQL (Optional for Persistent Local Runs)
1. Copy `.env.example` to `.env` and set `DATABASE_URL`.
2. Apply migrations cleanly through revision `0006_self_healing_dependencies`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

---

## 3. Running Genuine End-to-End Differential Verification
Once `scripts/preflight.ps1` reports `M5 Sandbox Ready : True`, run the real-container integration test:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v tests/integration/test_verification_real_tooling.py
```
This executes actual `cobc -x` compilation, actual `mvn -B -o compile` + `java` execution inside isolated containers, genuine M5 `SemanticComparisonEngine` comparison, M6 `FailureAnalysisEngine` + `RootCauseAgent` + `SafePatchService` repair workflow, and real post-patch M5 regression validation.
