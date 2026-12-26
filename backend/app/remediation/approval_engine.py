from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import StrEnum


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    INVALIDATED = "INVALIDATED"


def compute_binding_hash(
    *,
    recommendation_uid: str,
    target_service: str,
    action_code: str,
    rca_analysis_id: str | None,
    policy_version: str,
) -> str:
    """Bind approvals cryptographically to exact recommendation, target, action & evidence version."""
    raw = f"{recommendation_uid}|{target_service}|{action_code}|{rca_analysis_id or ''}|{policy_version}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_approval_usable(
    *,
    status: str,
    expires_at: datetime,
    expected_binding_hash: str,
    actual_binding_hash: str,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    now = now_utc or datetime.now(timezone.utc)
    exp = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
    if status != ApprovalStatus.APPROVED.value:
        return False, f"Approval status is '{status}' (must be APPROVED)."
    if now >= exp:
        return False, "Approval has expired."
    if expected_binding_hash != actual_binding_hash:
        return False, "Approval invalidated: recommendation, target, action, or evidence version changed."
    return True, "Approval valid."


def check_separation_of_duties(*, requested_by: str, decided_by: str, risk_level: str) -> tuple[bool, str]:
    if risk_level in ("HIGH", "CRITICAL") and requested_by == decided_by:
        return False, "Separation of duties violated: requester cannot self-approve HIGH/CRITICAL actions."
    return True, "Separation of duties satisfied."
