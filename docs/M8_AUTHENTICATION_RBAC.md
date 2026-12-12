# M8 Authentication & Role-Based Access Control (RBAC)

## 1. Role Matrix (`backend/app/auth/rbac.py`)

| Capability / Permission | ADMIN | ENGINEER | REVIEWER | AUDITOR |
| :--- | :---: | :---: | :---: | :---: |
| Create / Update / List Users (`users:manage`) | Yes | No | No | No |
| Create / Upload / Analyze / Extract Rules | Yes | Yes (own projects) | Read-only | No |
| Generate Java Migrations (`migration:generate`) | Yes | Yes | No | No |
| Trigger Verification (`verification:run`) | Yes | Yes | No | No |
| Diagnose & Propose Repairs (`repair:propose`) | Yes | Yes | No | No |
| Approve / Reject Migrations & Repairs | Yes* | No | Yes* | No |
| Apply Approved Repairs (`repair:apply`) | Yes | Yes | No | No |
| Query Audit Ledger & Traceability | Yes | Yes (own projects) | Yes | Yes |
| Verify Audit Hash Chain (`audit:verify`) | Yes | No | No | Yes |
| Export Evidence Bundles (`evidence:export`) | Yes | No | Yes | Yes |

\* **Separation of Duties (`ALLOW_SELF_REPAIR_APPROVAL=false`)**: Even `ADMIN` or `REVIEWER` actors cannot approve a `RepairProposal` where `repair.proposed_by_actor_id == str(actor.user_id)`. The server raises HTTP `403` (`SELF_APPROVAL_PROHIBITED`) and writes an `AUTH_AUTHORIZATION_DENIED` entry to the audit ledger.

---

## 2. Authentication & Bootstrap Endpoints

- `POST /api/v1/auth/login` — Email + password authentication -> short-lived `access_token` (30m) + rotated `refresh_token` (7d).
- `POST /api/v1/auth/refresh` — Exchanges valid refresh token for a fresh token pair and revokes the prior refresh token.
- `POST /api/v1/auth/logout` — Revokes the active JWT `jti` and supplied refresh token immediately.
- `GET /api/v1/auth/me` — Returns authenticated actor identity and granted permissions.
- `GET/POST /api/v1/auth/users`, `PATCH /api/v1/auth/users/{id}/role` — `ADMIN`-only account lifecycle management.
- `POST /api/v1/auth/dev-bootstrap` — Strictly disabled in production (`ALLOW_DEV_BOOTSTRAP=false`); creates the initial `ADMIN` only when `0` users exist.

### Production Bootstrap (No Hardcoded Default Credentials)
Create the first `ADMIN` securely via the CLI inside the running backend container using environment variables (never checked-in defaults):

```powershell
docker compose -f docker-compose.prod.yml exec -T backend python -m app.auth.bootstrap --email admin@example.com --full-name "Security Admin" --password "<STRONG_PASSWORD>"
```
