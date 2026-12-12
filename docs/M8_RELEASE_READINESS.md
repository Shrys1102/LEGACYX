# M8 Release Readiness Checklist & Operations Runbook

## 1. Automated Release Manifest (`scripts/release-check.ps1`)

Run:

```powershell
.\scripts\release-check.ps1
```

Outputs a sanitized JSON manifest (`docs/release_manifest.json` by default) containing:
- `app_version` (from `backend/pyproject.toml`)
- `generated_at_utc`
- `git_commit` (`git rev-parse HEAD`, or `"unavailable"` if `.git` is absent)
- `alembic_head` (`0007_m8_audit_auth_traceability`)
- `docker_daemon_running` & inspected local image IDs (`legacyx-cobol-runner:latest`, `legacyx-java-runner:latest`)
- `compose_prod_valid` (`docker compose -f docker-compose.prod.yml config --quiet`)
- `security_posture` (non-secret booleans verifying `AUTH_ENABLED=true`, `ALLOW_SELF_REPAIR_APPROVAL=false`, `ALLOW_DEV_BOOTSTRAP=false`, absence of `docker.sock` mount in `backend`, presence of `docker/nginx.tls.conf`).

## 2. Pre-Release Go / No-Go Gates

1. **Database Schema**: `alembic upgrade head` completes cleanly on empty PostgreSQL 16 database to `0007_m8_audit_auth_traceability`.
2. **Backend Regression & Security Suite**: All unit tests, M1–M7 integration tests, M8 RBAC/Auth/Audit/Export tests pass (`pytest`).
3. **Genuine Sandboxed Tooling E2E**: Real Docker GnuCOBOL + OpenJDK 21 + Maven differential verification & M6 self-healing regression test passes (`test_verification_real_tooling.py`).
4. **Frontend Quality Gate**: `npm run typecheck`, Vitest unit/integration suite (`npm test`), and production build (`npm run build`) succeed cleanly.
5. **Production Stack Smoke**: `docker-compose.prod.yml` boots `postgres`, `db-migrate`, `backend`, `frontend` (`AUTH_ENABLED=true`), bootstraps initial `ADMIN` via CLI, authenticates, verifies intact `VERIFIED` audit chain, and exports valid SHA-256 checksummed evidence ZIP.
