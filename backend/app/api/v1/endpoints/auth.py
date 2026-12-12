"""Authentication, token rotation/revocation, RBAC user management, and dev bootstrap endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.ledger import record_audit_event
from app.auth.rbac import (
    ROLE_PERMISSIONS,
    AuthenticatedActor,
    normalize_role,
    require_permission,
    resolve_actor,
)
from app.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    login_rate_limiter,
    verify_password,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.models.entities import AuthTokenRecord, User
from app.schemas.auth import (
    AuthMeResponse,
    DevBootstrapRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    UserCreateRequest,
    UserRoleUpdateRequest,
    UserSummary,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _to_user_summary(u: User) -> UserSummary:
    return UserSummary(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=normalize_role(u.role),
        is_active=u.is_active,
        last_login_at=u.last_login_at,
        created_at=u.created_at,
    )


def _issue_session_tokens(db: Session, *, user: User, settings: Settings) -> TokenResponse:
    now = datetime.now(timezone.utc)
    access_jti = uuid.uuid4().hex
    refresh_jti = uuid.uuid4().hex
    role = normalize_role(user.role)
    secret = settings.effective_auth_secret()

    access_jwt, access_exp = create_access_token(
        user_id=str(user.id),
        email=user.email,
        role=role,
        jti=access_jti,
        secret_key=secret,
        expires_minutes=settings.access_token_expire_minutes,
    )
    raw_refresh, refresh_digest = generate_refresh_token()
    refresh_exp = now + timedelta(days=settings.refresh_token_expire_days)

    db.add(
        AuthTokenRecord(
            user_id=user.id,
            jti=access_jti,
            token_type="access",
            expires_at=access_exp,
        )
    )
    db.add(
        AuthTokenRecord(
            user_id=user.id,
            jti=refresh_jti,
            token_type="refresh",
            token_hash=refresh_digest,
            expires_at=refresh_exp,
        )
    )
    return TokenResponse(
        access_token=access_jwt,
        refresh_token=raw_refresh,
        expires_at=access_exp,
        user=_to_user_summary(user),
        permissions=sorted(ROLE_PERMISSIONS.get(role, frozenset())),
    )


@router.post("/login", response_model=TokenResponse, summary="Authenticate User and Issue Short-Lived Access Token")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    email_norm = payload.email.strip().lower()
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"{client_host}:{email_norm}"

    if not login_rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.auth_rate_limit_max_attempts,
        window_seconds=settings.auth_rate_limit_window_seconds,
    ):
        record_audit_event(
            db,
            event_type="AUTH_LOGIN_RATE_LIMITED",
            entity_type="authentication",
            entity_id=email_norm,
            outcome="BLOCKED",
            payload={"client": client_host},
        )
        db.commit()
        raise LegacyXError(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="AUTH_RATE_LIMITED",
            title="Too Many Login Attempts",
            detail="Authentication rate limit exceeded. Wait before retrying.",
        )

    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_audit_event(
            db,
            event_type="AUTH_LOGIN_FAILED",
            entity_type="authentication",
            entity_id=email_norm,
            outcome="FAILURE",
            actor_id=user.id if user else None,
            actor_role=normalize_role(user.role) if user else None,
            payload={"client": client_host},
        )
        db.commit()
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="INVALID_CREDENTIALS",
            title="Invalid Credentials",
            detail="Invalid email or password.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    tokens = _issue_session_tokens(db, user=user, settings=settings)
    record_audit_event(
        db,
        event_type="AUTH_LOGIN_SUCCEEDED",
        entity_type="user",
        entity_id=str(user.id),
        actor_id=user.id,
        actor_role=normalize_role(user.role),
        payload={"email": user.email, "client": client_host},
    )
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenResponse, summary="Rotate Refresh Token & Issue New Access Token")
def refresh_access_token(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    digest = hash_refresh_token(payload.refresh_token)
    rec = db.scalar(
        select(AuthTokenRecord).where(
            AuthTokenRecord.token_type == "refresh",
            AuthTokenRecord.token_hash == digest,
        )
    )
    now = datetime.now(timezone.utc)
    if rec is None or rec.revoked_at is not None:
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="INVALID_REFRESH_TOKEN",
            title="Invalid Refresh Token",
            detail="Refresh token is invalid or has been revoked.",
        )
    exp = rec.expires_at.replace(tzinfo=timezone.utc) if rec.expires_at.tzinfo is None else rec.expires_at
    if exp <= now:
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="REFRESH_TOKEN_EXPIRED",
            title="Refresh Token Expired",
            detail="Refresh token has expired. Please sign in again.",
        )
    user = db.get(User, rec.user_id)
    if user is None or not user.is_active:
        raise LegacyXError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="USER_INACTIVE",
            title="User Inactive",
            detail="User account is disabled.",
        )

    # Rotate old refresh token cleanly
    rec.revoked_at = now
    rec.revoke_reason = "ROTATED"
    tokens = _issue_session_tokens(db, user=user, settings=settings)
    record_audit_event(
        db,
        event_type="AUTH_TOKEN_REFRESHED",
        entity_type="user",
        entity_id=str(user.id),
        actor_id=user.id,
        actor_role=normalize_role(user.role),
    )
    db.commit()
    return tokens


@router.post("/logout", status_code=status.HTTP_200_OK, summary="Revoke Active Access & Refresh Tokens")
def logout(
    payload: LogoutRequest | None = None,
    actor: AuthenticatedActor = Depends(resolve_actor),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    if actor.jti:
        tok = db.scalar(select(AuthTokenRecord).where(AuthTokenRecord.jti == actor.jti))
        if tok and tok.revoked_at is None:
            tok.revoked_at = now
            tok.revoke_reason = "USER_LOGOUT"
    if payload and payload.refresh_token:
        digest = hash_refresh_token(payload.refresh_token)
        rtok = db.scalar(
            select(AuthTokenRecord).where(
                AuthTokenRecord.token_type == "refresh",
                AuthTokenRecord.token_hash == digest,
            )
        )
        if rtok and rtok.revoked_at is None:
            rtok.revoked_at = now
            rtok.revoke_reason = "USER_LOGOUT"

    record_audit_event(
        db,
        event_type="AUTH_LOGOUT",
        entity_type="user",
        entity_id=str(actor.user_id) if actor.user_id else "anonymous",
        actor_id=actor.user_id,
        actor_role=actor.role,
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthMeResponse, summary="Return Current Authenticated Identity & RBAC Permissions")
def get_me(
    request: Request,
    actor: AuthenticatedActor = Depends(resolve_actor),
) -> AuthMeResponse:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return AuthMeResponse(
        authenticated=not actor.is_anonymous_fallback,
        auth_enforced=settings.is_auth_enforced,
        user_id=actor.user_id,
        email=actor.email,
        full_name=actor.full_name,
        role=actor.role,
        permissions=sorted(ROLE_PERMISSIONS.get(actor.role, frozenset())),
    )


@router.post(
    "/dev-bootstrap",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Development-Only Initial Admin Bootstrap (Disabled in Production & Once Users Exist)",
)
def dev_bootstrap_admin(
    payload: DevBootstrapRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    if settings.app_env in ("production", "staging") or not settings.allow_dev_bootstrap:
        raise LegacyXError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="DEV_BOOTSTRAP_DISABLED",
            title="Bootstrap Disabled",
            detail="Development bootstrap is disabled in this environment.",
        )

    existing_count = db.scalar(select(func.count(User.id))) or 0
    if existing_count > 0:
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="USERS_ALREADY_INITIALIZED",
            title="Already Initialized",
            detail="Initial users already exist; sign in as an ADMIN to create additional users.",
        )

    user = User(
        email=payload.email.strip().lower(),
        full_name=payload.full_name.strip(),
        role="ADMIN",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    tokens = _issue_session_tokens(db, user=user, settings=settings)
    record_audit_event(
        db,
        event_type="DEV_BOOTSTRAP_ADMIN",
        entity_type="user",
        entity_id=str(user.id),
        actor_id=user.id,
        actor_role="ADMIN",
        payload={"email": user.email},
    )
    db.commit()
    return tokens


@router.get("/users", response_model=list[UserSummary], summary="List Platform Users (ADMIN)")
def list_users(
    actor: AuthenticatedActor = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> list[UserSummary]:
    rows = list(db.scalars(select(User).order_by(User.created_at.asc())).all())
    return [_to_user_summary(u) for u in rows]


@router.post("/users", response_model=UserSummary, status_code=status.HTTP_201_CREATED, summary="Create User (ADMIN)")
def create_user(
    payload: UserCreateRequest,
    actor: AuthenticatedActor = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> UserSummary:
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)) is not None:
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="USER_ALREADY_EXISTS",
            title="Duplicate Email",
            detail=f"User with email '{email_norm}' already exists.",
        )

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        event_type="USER_CREATED",
        entity_type="user",
        entity_id=str(user.id),
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"created_email": user.email, "role": user.role},
    )
    db.commit()
    db.refresh(user)
    return _to_user_summary(user)


@router.patch("/users/{user_id}/role", response_model=UserSummary, summary="Update User Role & Status (ADMIN)")
def update_user_role(
    user_id: uuid.UUID,
    payload: UserRoleUpdateRequest,
    actor: AuthenticatedActor = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> UserSummary:
    user = db.get(User, user_id)
    if user is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="USER_NOT_FOUND",
            title="User Not Found",
            detail=f"User '{user_id}' was not found.",
        )
    old_role = normalize_role(user.role)
    user.role = payload.role
    user.is_active = payload.is_active
    record_audit_event(
        db,
        event_type="USER_ROLE_UPDATED",
        entity_type="user",
        entity_id=str(user.id),
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"target_email": user.email, "old_role": old_role, "new_role": payload.role, "is_active": payload.is_active},
    )
    db.commit()
    db.refresh(user)
    return _to_user_summary(user)
