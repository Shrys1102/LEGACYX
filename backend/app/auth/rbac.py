"""Server-side RBAC policy, JWT Bearer enforcement, and project isolation guards."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Callable, Literal

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.ledger import record_audit_event
from app.auth.security import TokenValidationError, decode_access_token
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.models.entities import AuthTokenRecord, Project, User

Role = Literal["ADMIN", "ENGINEER", "REVIEWER", "AUDITOR"]

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "ADMIN": frozenset({
        "users:manage",
        "settings:configure",
        "project:read",
        "project:write",
        "source:upload",
        "analysis:run",
        "rules:extract",
        "rules:review",
        "migration:generate",
        "migration:read",
        "migration:approve",
        "verification:run",
        "verification:read",
        "repair:diagnose",
        "repair:propose",
        "repair:approve",
        "repair:apply",
        "repair:validate",
        "dependency:modernize",
        "dependency:review",
        "audit:read",
        "audit:verify",
        "traceability:read",
        "evidence:export",
    }),
    "ENGINEER": frozenset({
        "project:read",
        "project:write",
        "source:upload",
        "analysis:run",
        "rules:extract",
        "rules:review",
        "migration:generate",
        "migration:read",
        "verification:run",
        "verification:read",
        "repair:diagnose",
        "repair:propose",
        "repair:apply",
        "repair:validate",
        "dependency:modernize",
        "audit:read",
        "traceability:read",
    }),
    "REVIEWER": frozenset({
        "project:read",
        "migration:read",
        "migration:approve",
        "rules:review",
        "verification:read",
        "repair:approve",
        "dependency:review",
        "audit:read",
        "traceability:read",
        "evidence:export",
    }),
    "AUDITOR": frozenset({
        "project:read",
        "migration:read",
        "verification:read",
        "audit:read",
        "audit:verify",
        "traceability:read",
        "evidence:export",
    }),
}

_bearer_scheme = HTTPBearer(auto_error=False)


def normalize_role(raw_role: str) -> str:
    up = raw_role.strip().upper()
    if up in ROLE_PERMISSIONS:
        return up
    if up == "ARCHITECT":
        return "ENGINEER"
    return up


@dataclass(frozen=True)
class AuthenticatedActor:
    """Resolved request identity used for server-side RBAC and AuditEvent attribution."""

    user_id: uuid.UUID | None
    email: str
    full_name: str
    role: str
    jti: str | None = None
    is_anonymous_fallback: bool = False


def _audit_auth_denied(
    db: Session,
    *,
    reason: str,
    actor: AuthenticatedActor | None = None,
    entity_id: str = "auth",
    project_id: uuid.UUID | None = None,
) -> None:
    try:
        record_audit_event(
            db,
            event_type="AUTH_AUTHORIZATION_DENIED",
            entity_type="authorization",
            entity_id=entity_id,
            outcome="DENIED",
            project_id=project_id,
            actor_id=actor.user_id if actor else None,
            actor_role=actor.role if actor else None,
            payload={"reason": reason},
        )
        db.commit()
    except Exception:
        db.rollback()


def resolve_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedActor:
    """Authenticate Bearer JWT and validate token revocation & user active status."""
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()

    if credentials is None or not credentials.credentials:
        if settings.is_auth_enforced:
            _audit_auth_denied(db, reason="Missing Bearer authorization credentials.")
            raise LegacyXError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="AUTH_REQUIRED",
                title="Authentication Required",
                detail="Valid Bearer access token is required to access this endpoint.",
            )
        # Explicit non-production / legacy test fallback when auth enforcement is off
        return AuthenticatedActor(
            user_id=None,
            email="system-test@legacyx.local",
            full_name="Test/Dev Bypass Context",
            role="ADMIN",
            is_anonymous_fallback=True,
        )

    try:
        payload = decode_access_token(credentials.credentials, settings.effective_auth_secret())
    except TokenValidationError as exc:
        _audit_auth_denied(db, reason=str(exc))
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code=exc.error_code,
            title="Authentication Failed",
            detail=str(exc),
        ) from exc

    jti = str(payload.get("jti", ""))
    sub = str(payload.get("sub", ""))
    try:
        uid = uuid.UUID(sub)
    except ValueError as exc:
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="AUTH_TOKEN_INVALID",
            title="Invalid Token Subject",
            detail="Token subject is not a valid user identifier.",
        ) from exc

    tok = db.scalar(select(AuthTokenRecord).where(AuthTokenRecord.jti == jti))
    if tok is None or tok.revoked_at is not None:
        _audit_auth_denied(db, reason="Token was revoked or unknown.", entity_id=sub)
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="AUTH_TOKEN_REVOKED",
            title="Token Revoked",
            detail="Access token has been revoked. Please sign in again.",
        )

    user = db.get(User, uid)
    if user is None or not user.is_active:
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="USER_INACTIVE",
            title="Account Inactive",
            detail="User account does not exist or is disabled.",
        )

    return AuthenticatedActor(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=normalize_role(user.role),
        jti=jti,
        is_anonymous_fallback=False,
    )


def require_permission(permission: str) -> Callable[..., AuthenticatedActor]:
    """FastAPI dependency verifying the authenticated actor's role holds permission."""

    def _dependency(
        request: Request,
        actor: AuthenticatedActor = Depends(resolve_actor),
        db: Session = Depends(get_db),
    ) -> AuthenticatedActor:
        if actor.is_anonymous_fallback:
            return actor
        perms = ROLE_PERMISSIONS.get(actor.role, frozenset())
        if permission not in perms:
            _audit_auth_denied(
                db,
                reason=f"Role '{actor.role}' lacks permission '{permission}'.",
                actor=actor,
                entity_id=str(request.url.path),
            )
            raise LegacyXError(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="FORBIDDEN_ROLE_PERMISSION",
                title="Insufficient Permissions",
                detail=f"Role '{actor.role}' is not permitted to perform '{permission}'.",
            )
        return actor

    return _dependency


def check_project_access(
    *,
    project: Project,
    actor: AuthenticatedActor,
    permission: str,
    db: Session,
) -> None:
    """Enforce project ownership boundary for ENGINEER users while permitting oversight roles."""
    if actor.is_anonymous_fallback:
        return
    if actor.role in ("ADMIN", "REVIEWER", "AUDITOR"):
        return
    # ENGINEER can only access unassigned projects or projects they own
    if project.owner_id is not None and actor.user_id != project.owner_id:
        _audit_auth_denied(
            db,
            reason=f"Actor '{actor.email}' is not owner of project '{project.id}' for '{permission}'.",
            actor=actor,
            entity_id=str(project.id),
            project_id=project.id,
        )
        raise LegacyXError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="PROJECT_ACCESS_DENIED",
            title="Project Access Denied",
            detail="You are not authorized to access or export another user's project.",
        )
