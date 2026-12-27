from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..database import get_db
from .config import Settings, get_settings

SESSION_COOKIE_NAME = "aura_ops_session"
CSRF_COOKIE_NAME = "aura_ops_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_bearer_scheme = HTTPBearer(auto_error=False)


class Role(StrEnum):
    VIEWER = "VIEWER"
    OPERATOR = "OPERATOR"
    APPROVER = "APPROVER"
    ADMIN = "ADMIN"
    SYSTEM_AGENT = "SYSTEM_AGENT"


@dataclass(frozen=True)
class Principal:
    subject: str
    role: Role


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def create_access_token(
    subject: str,
    role: Role,
    *,
    secret: str,
    issuer: str = "aura-ops",
    audience: str = "aura-ops-api",
    ttl_minutes: int = 30,
    jti: str | None = None,
    csrf: str | None = None,
) -> str:
    """Create a short-lived HS256 JWT using Python stdlib HMAC-SHA256."""
    if len(secret) < 32:
        raise ValueError("JWT secret must be at least 32 characters.")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role.value,
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + ttl_minutes * 60,
        "jti": jti or secrets.token_hex(16),
    }
    if csrf:
        payload["csrf"] = csrf
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    signature = hmac.new(secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def decode_access_token(
    token: str,
    *,
    secret: str,
    issuer: str = "aura-ops",
    audience: str = "aura-ops-api",
) -> dict[str, Any]:
    """Verify HS256 signature, issuer, audience, and expiration (strict)."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT token.")
    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise ValueError("Invalid JWT encoding.") from exc

    if header.get("alg") != "HS256":
        raise ValueError("Unsupported JWT algorithm.")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid JWT signature.")

    now = int(time.time())
    if payload.get("iss") != issuer:
        raise ValueError("Invalid JWT issuer.")
    if payload.get("aud") != audience:
        raise ValueError("Invalid JWT audience.")
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or now >= int(exp):
        raise ValueError("Expired JWT token.")
    if not payload.get("sub") or payload.get("role") not in {r.value for r in Role}:
        raise ValueError("Invalid JWT claims.")
    return payload


def _is_token_revoked(db: Session | None, jti: str | None, *, app_env: str = "development") -> bool:
    if db is None or not jti:
        return False
    try:
        from ..models.user import RevokedToken

        return db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is not None
    except Exception as exc:
        # Fail-open ONLY in isolated testing mode when SQLite fixture omits revoked_tokens.
        # In development and production, ALWAYS fail closed (HTTP 503).
        msg = str(exc).lower()
        if app_env == "testing" and "no such table" in msg and "revoked_tokens" in msg:
            return False
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication revocation store unavailable.",
        ) from exc


def extract_token_and_source(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[str | None, str | None]:
    if credentials is not None and credentials.scheme.lower() == "bearer" and credentials.credentials:
        return credentials.credentials, "bearer"
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok, "cookie"
    return None, None


def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    cfg: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> Principal:
    if not cfg.auth_required:
        return Principal(subject="dev-local", role=Role.ADMIN)

    token, source = extract_token_and_source(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = decode_access_token(
            token,
            secret=cfg.aura_jwt_secret,
            issuer=cfg.aura_jwt_issuer,
            audience=cfg.aura_jwt_audience,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if _is_token_revoked(db, claims.get("jti"), app_env=cfg.app_env):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Enforce CSRF double-submit header for cookie-authenticated state-changing requests.
    if source == "cookie" and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        expected_csrf = claims.get("csrf") or request.cookies.get(CSRF_COOKIE_NAME)
        sent_csrf = request.headers.get(CSRF_HEADER_NAME)
        if not expected_csrf or not sent_csrf or not hmac.compare_digest(str(expected_csrf), str(sent_csrf)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing or invalid CSRF token.",
            )

    # Re-validate human user status and current role from aura_ops_users so deactivated
    # or role-changed accounts cannot retain stale privileges via existing JWTs.
    sub = str(claims["sub"])
    token_role = Role(str(claims["role"]))
    if token_role != Role.SYSTEM_AGENT and db is not None:
        try:
            from ..models.user import AuraOpsUser

            db_user = db.query(AuraOpsUser).filter(AuraOpsUser.username == sub).first()
        except Exception:
            db_user = None
        if db_user is not None:
            if not db_user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Account is deactivated.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            try:
                effective_role = Role(str(db_user.role).upper())
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid account role.",
                ) from exc
            if effective_role == Role.SYSTEM_AGENT:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Internal engine role cannot be assigned to human users.",
                )
            return Principal(subject=sub, role=effective_role)

    return Principal(subject=sub, role=token_role)


def require_roles(*allowed_roles: Role):
    allowed = set(allowed_roles)

    def _guard(principal: Principal = Depends(get_current_principal)) -> Principal:
        if principal.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role {principal.role.value} lacks permission for this endpoint.",
            )
        return principal

    return _guard


def compute_event_hash(prev_hash: str | None, canonical_payload: dict[str, Any]) -> str:
    """Compute SHA-256 hash chain entry for tamper-evident audit_events."""
    raw = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"), default=str)
    material = f"{prev_hash or 'GENESIS'}|{raw}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()
