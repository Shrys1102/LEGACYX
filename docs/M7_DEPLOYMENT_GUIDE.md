# LEGACYX — M7 Deployment Guide (Windows PowerShell & Production Packaging)

## 1. Deployment Topologies

LEGACYX supports two cleanly separated container topologies:

1. **Production Application Stack (`docker-compose.prod.yml`)**:
   - `frontend`: Non-root `nginx:1.27-alpine` serving the multi-stage compiled React SPA (`port 8080`) and reverse-proxying `/api/*` to `backend:8000`.
   - `backend`: Non-root (`UID 10001`) Python 3.12 Uvicorn multi-worker ASGI server attached to `frontend_net` and internal `backend_net` (no direct host port exposed).
   - `db-migrate`: One-shot initialization container running `python -m app.db.migration_check --wait-timeout 45 --upgrade` before `backend` starts.
   - `postgres`: Persistent `postgres:16-alpine` on internal `backend_net` (`legacyx_pgdata` volume, zero host ports published).

2. **Isolated Legacy Sandbox Runners (`docker-compose.verification.yml`)**:
   - `legacyx-cobol-runner:latest` (`docker/cobol-runner.Dockerfile`, Debian Bookworm + GnuCOBOL 3.1.2.0, `UID 10001`).
   - `legacyx-java-runner:latest` (`docker/java-runner.Dockerfile`, Eclipse Temurin JDK 21 + offline Maven 3.9.9 `/opt/m2-repo`, `UID 10001`).
   - Always executed with `--network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges`.

> **Important Sandbox Note:** `docker-compose.prod.yml` intentionally does **not** mount `/var/run/docker.sock` into the web backend container. To execute M4/M5 container compilation & differential verification cleanly on a developer/evaluation Windows host, run the backend API on the host (`.venv`) with Docker Desktop active, or provision a dedicated isolated verification runner.

---

## 2. Fresh Windows Machine Deployment (Exact PowerShell Commands)

### Step 1: Clone & Configure Environment
```powershell
git clone <YOUR_REPO_URL> CodeRed26
cd CodeRed26
Copy-Item .env.example .env
```
Edit `.env` for production Compose:
- Set `APP_ENV=production`
- Set `POSTGRES_PASSWORD` to a strong non-default secret
- Set `CORS_ORIGINS=http://localhost:8080`
- Optionally set `LLM_PROVIDER` and `LLM_API_KEY` (leave `LLM_PROVIDER=none` for deterministic-only mode)

### Step 2: Ensure Docker Desktop & Preflight Ready
```powershell
docker desktop start
.\scripts\preflight.ps1
```

### Step 3: Build Isolated Verification Runners (M4/M5)
```powershell
docker compose -f docker-compose.verification.yml build
```

### Step 4: Build and Start Production Stack
```powershell
.\scripts\prod-up.ps1 -WithVerificationRunners
```
Or manually:
```powershell
docker compose --env-file .env -f docker-compose.prod.yml build
docker compose --env-file .env -f docker-compose.prod.yml up -d
```

### Step 5: Verify Health, Readiness & UI
```powershell
Invoke-RestMethod http://localhost:8080/api/v1/health/live
Invoke-RestMethod http://localhost:8080/api/v1/health/ready
Invoke-RestMethod http://localhost:8080/api/v1/system/info
```
Open `http://localhost:8080` in a browser.

---

## 3. Stopping Without Data Loss

```powershell
# Stops containers while preserving legacyx_pgdata, ./uploads, and ./generated
docker compose -f docker-compose.prod.yml down
```
> Never run `docker compose down -v` in production; `-v` deletes the PostgreSQL persistent volume.
