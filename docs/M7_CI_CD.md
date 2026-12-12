# LEGACYX — M7 CI/CD Pipeline Architecture

Workflow definition: `.github/workflows/ci.yml`

## Pipeline Stages

1. **`backend-checks`**:
   - Checks out repository, installs Python 3.12 with `pip install -e ".[dev]"`, and verifies dependency consistency via `pip check`.
   - Runs `python -m compileall -q app tests`.
   - Executes **Backend Unit Tests** (`pytest -v tests/unit`) separately from integration tests.
   - Executes **Mocked API & Adapter Integration Tests** (`pytest -v tests/integration --ignore=tests/integration/test_verification_real_tooling.py`) cleanly without real containers.

2. **`frontend-checks`**:
   - Installs locked dependencies via `npm ci` (`frontend/package-lock.json`).
   - Runs TypeScript static verification (`npm run typecheck`).
   - Executes Vitest component & page tests (`npm test`).
   - Builds the production static SPA (`VITE_API_BASE_URL="" npm run build`).

3. **`docker-packaging-and-security`**:
   - Validates syntax & interpolation across `docker-compose.yml`, `docker-compose.prod.yml`, and `docker-compose.verification.yml` using `docker compose ... config --quiet`.
   - Enforces container security invariants: every Dockerfile defines a non-root `USER`; `docker-compose.prod.yml` does not publish `5432:5432` or `8000:8000` and never mounts `docker.sock`.
   - Builds versioned images tagged with `${{ github.sha }}` and `:latest` locally without pushing to public registries.

4. **`real-docker-verification`**:
   - Builds `legacyx-cobol-runner:latest` and `legacyx-java-runner:latest` and probes `EnvironmentPreflightService().probe()`.
   - Executes `pytest -v -s tests/integration/test_verification_real_tooling.py` when Docker sandbox containers are available.
   - If the CI runner lacks container execution privileges, explicitly records `REAL_DOCKER_VERIFICATION=UNAVAILABLE_NOT_RUN` and exits non-zero rather than silently reporting skipped integration checks as passed.
