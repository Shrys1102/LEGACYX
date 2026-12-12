# M8 Security Assessment & Hardening Review

## 1. Controls Implemented in M8

- **Password Cryptography**: Stdlib RFC 7914 `scrypt` (`N=16384, r=8, p=1`, random 16-byte salt, constant-time `hmac.compare_digest` verification) in `backend/app/auth/security.py`.
- **Short-Lived Signed JWTs & DB Revocation**: HS256 JWTs (`access_token_expire_minutes=30`) carrying unique `jti`, backed by `auth_tokens` table so `POST /api/v1/auth/logout` revokes active sessions immediately.
- **Opaque Refresh Token Rotation**: 256-bit `secrets.token_urlsafe` refresh tokens stored hashed (`SHA-256`) in `auth_tokens`; single-use rotation invalidates prior refresh tokens on `/auth/refresh`.
- **Brute-Force Rate Limiting**: Thread-safe sliding-window `LoginRateLimiter` (`10` attempts / `60` seconds default, configurable via `AUTH_RATE_LIMIT_MAX_ATTEMPTS` / `AUTH_RATE_LIMIT_WINDOW_SECONDS`), returning HTTP `429`.
- **Fail-Closed Production Startup**: `Settings.validate_production_safety()` rejects `auth_enabled=False`, `allow_dev_bootstrap=True`, weak/short/placeholder `AUTH_SECRET_KEY` (`< 32` characters), or weak DB passwords when `APP_ENV=production`.
- **Project Ownership & Separation of Duties**: `check_project_access` isolates `ENGINEER` workspaces by `Project.owner_id`, while repair approvals block proposer self-approval (`SELF_APPROVAL_PROHIBITED` HTTP `403`).
- **XSS-Safe & Secret-Free Evidence Export**: `render_evidence_html` escapes all user/source fields via `html.escape`, and `build_evidence_json` excludes password hashes, token digests, `AUTH_SECRET_KEY`, `LLM_API_KEY`, and database DSNs.
- **Log Redaction**: `auth_secret_key` added to `Settings.runtime_secrets()` masking alongside DSNs, Bearer headers, and `LLM_API_KEY`.
- **Execution Sandbox Isolation Retained**: `docker.sock` is **not** mounted into production `backend` container; COBOL and Java execution containers run with `--network=none` and `--read-only`.

## 2. TLS Termination & Network Boundaries

- `docker/nginx.tls.conf` provides a production reverse-proxy configuration supporting TLS 1.2/1.3, modern ECDHE ciphers, HTTP-to-HTTPS redirect, HSTS (`max-age=63072000`), and API/SPA proxy headers (`/etc/nginx/certs/server.crt` + `server.key`).
- **Current Local Compose Scope**: Local `docker-compose.prod.yml` binds Nginx to HTTP `:8080` so localhost evaluations work without pre-provisioned CA certificates. Production internet-facing deployments MUST supply valid TLS certificates and mount `docker/nginx.tls.conf` (or terminate TLS at an upstream load balancer/ingress).

## 3. Residual Risks & Operational Guidance

1. **In-Memory Login Rate Limiter**: `LoginRateLimiter` is process-local; horizontal multi-replica backend scaling should front login routes with Redis-backed rate limiting or an API gateway WAF.
2. **Database Audit Chain Anchoring**: As documented in `M8_AUDITABILITY.md`, defending against a compromised PostgreSQL superuser requires periodic off-box anchoring of `latest_event_hash`.
3. **Browser Session Storage**: Frontend holds access/refresh tokens in `sessionStorage` rather than `localStorage` to minimize persistence after tab close; deploying under HTTPS with strict CSP remains recommended when untrusted scripts exist in third-party environments.
