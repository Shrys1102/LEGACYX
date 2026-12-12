# LEGACYX — M7 Security Review & Boundary Limitations

## 1. Security Controls Verified

1. **Secret Handling & Log Redaction**:
   - Credentials are loaded solely via environment variables / Pydantic `SecretStr` (`backend/app/core/config.py`).
   - `.env` and `.env.*` (except `.env.example`) are excluded in both `.gitignore` and `.dockerignore`.
   - `JsonFormatter` + `redact_secrets()` (`backend/app/core/logging.py`) mask PostgreSQL DSN passwords, `Bearer` tokens, `sk-...`/`AIza...` keys, and runtime secrets before writing stdout logs.
   - `Settings._validate_production_safety()` rejects empty `DATABASE_URL`, known dev placeholder passwords, and wildcard `CORS_ORIGINS=*` when `APP_ENV=production`.
2. **Container & Network Isolation**:
   - `frontend`, `backend`, `cobol-runner`, and `java-runner` containers execute as unprivileged non-root users (`nginx` UID `101` on Nginx; UID `10001` on backend & runners).
   - `docker-compose.prod.yml` attaches `postgres` strictly to `backend_net` (`internal: true`) with zero host ports bound, and puts `backend` behind Nginx on `frontend_net` with zero direct port exposed.
   - All containers drop Linux capabilities (`cap_drop: [ALL]`) and enforce `no-new-privileges:true`.
   - **No Docker socket (`/var/run/docker.sock`) is mounted** into any application container in `docker-compose.prod.yml`.
3. **Untrusted COBOL/Java Execution Sandbox**:
   - M4 Maven compilation (`CompilationService`) and M5 differential verification (`CobolExecutionAdapter`, `JavaExecutionAdapter`) run strictly inside ephemeral containers with `--network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --user 10001:10001`, memory/CPU/PID limits, `:ro` source mounts, and host execution blocked.
4. **Upload, Path Traversal & Artifact Integrity**:
   - `resolve_within_root()` (`backend/app/core/security.py`) rejects absolute paths, `..` traversal, symlink escapes, oversized ZIP archives, and disallowed file extensions (`validate_file_extension()`).
   - Immutable versioned storage (`v1`, `v2`, `v3`) and mandatory M6 human approval (`APPROVED` before `/apply`, HTTP `409` otherwise) prevent unreviewed artifact mutation.

## 2. Documented Residual Production Blockers / Limitations

Deploying non-root containers and network segmentation does **not** constitute full multi-tenant enterprise security on its own. Before internet-facing deployment, operators must add:

1. **Authentication & RBAC Enforcement**:
   - The `users` table and reviewer fields exist, but REST endpoints currently do **not** enforce OAuth2/OIDC/JWT authentication or role-based access control on API callers. Deploy only inside a trusted VPN / corporate identity-aware proxy or add JWT/OIDC middleware before external exposure.
2. **TLS Termination**:
   - `docker/nginx.conf` serves plain HTTP on port `8080` for local/demo reproducibility. Place a TLS-terminating reverse proxy / load balancer (ACM, Traefik, Caddy, or Nginx TLS server block) with HTTPS certificates in front of port `8080`.
3. **Artifact Export Authentication & Scanning**:
   - Artifact read/repair routes do not yet integrate an external malware scanner beyond ZIP bomb/extension/size limits.
4. **Containerized Docker-in-Docker Verification Topology**:
   - Because `/var/run/docker.sock` is intentionally withheld from the production `backend` container, containerized `backend` cannot launch sibling `cobol-runner` / `java-runner` containers unless operators either run the backend on the Docker host (recommended for local workstation verification) or deploy an isolated dedicated verification worker with restricted Docker socket proxy / microVM isolation (e.g., Sysbox / Firecracker / rootless Docker-in-Docker).
