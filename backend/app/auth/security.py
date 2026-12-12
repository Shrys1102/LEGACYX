"""Cryptographic password hashing (scrypt), HS256 JWT tokens, and auth rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - (len(text) % 4)) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def hash_password(password: str) -> str:
    """Hash password with stdlib scrypt (RFC 7914) and random 16-byte salt."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${_b64u_encode(salt)}${_b64u_encode(dk)}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Constant-time verification against stored scrypt hash."""
    if not stored_hash or not password:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = _b64u_decode(parts[4])
        expected = _b64u_decode(parts[5])
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    jti: str,
    secret_key: str,
    expires_minutes: int = 30,
) -> tuple[str, datetime]:
    """Create compact HS256 JWT with explicit exp, iat, jti, sub, and role claims."""
    now = datetime.now(timezone.utc)
    exp_dt = now + timedelta(minutes=expires_minutes)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "jti": jti,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    h_b64 = _b64u_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64u_encode(sig)}", exp_dt


class TokenValidationError(Exception):
    """Explicit authentication token verification error with machine error code."""

    def __init__(self, message: str, error_code: str = "AUTH_TOKEN_INVALID") -> None:
        super().__init__(message)
        self.error_code = error_code


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    """Verify HS256 signature and expiration strictly."""
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenValidationError("Malformed bearer token.", "AUTH_TOKEN_INVALID")
    h_b64, p_b64, s_b64 = parts
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64u_decode(s_b64)
        header = json.loads(_b64u_decode(h_b64).decode("utf-8"))
        payload = json.loads(_b64u_decode(p_b64).decode("utf-8"))
    except Exception as exc:
        raise TokenValidationError("Corrupted bearer token encoding.", "AUTH_TOKEN_INVALID") from exc

    if header.get("alg") != "HS256":
        raise TokenValidationError("Unsupported JWT algorithm.", "AUTH_TOKEN_INVALID")
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise TokenValidationError("Invalid bearer token signature.", "AUTH_TOKEN_INVALID")
    if payload.get("typ") != "access":
        raise TokenValidationError("Invalid token type.", "AUTH_TOKEN_INVALID")

    now_ts = int(time.time())
    exp_ts = int(payload.get("exp", 0))
    if exp_ts <= now_ts:
        raise TokenValidationError("Access token has expired.", "AUTH_TOKEN_EXPIRED")
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """Generate high-entropy opaque refresh token and its SHA-256 DB digest."""
    raw = secrets.token_urlsafe(48)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, digest


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class LoginRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for login attempts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = {}

    def check_and_record(self, key: str, *, max_attempts: int, window_seconds: int) -> bool:
        """Return True if attempt is permitted, False if rate limit exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._attempts.setdefault(key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                return False
            q.append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._attempts.clear()
            else:
                self._attempts.pop(key, None)


login_rate_limiter = LoginRateLimiter()
