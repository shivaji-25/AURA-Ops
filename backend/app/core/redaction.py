from __future__ import annotations

import re
from typing import Any

_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*")
_INTERNAL_KEY_RE = re.compile(r"(?i)(X-Internal-Api-Key[\"' :=]+)[^\s\"',}]+")
_SECRET_KV_RE = re.compile(
    r"(?i)(\"?(?:password|confirmPassword|currentPassword|newPassword|keySecret|devOtp|otp|"
    r"resetToken|refreshToken|accessToken|jwt_secret|api_key|secret)\"?\s*[:=]\s*\"?)[^\"\s,}]+"
)
_EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_RAZORPAY_RE = re.compile(r"\brzp_(?:test|live)_[A-Za-z0-9]+\b")


def redact_text(value: str, max_length: int = 1000) -> str:
    """Scrub sensitive tokens, credentials, OTPs, emails, and API keys from text."""
    text = _BEARER_RE.sub(r"\1[REDACTED_JWT]", value)
    text = _INTERNAL_KEY_RE.sub(r"\1[REDACTED_API_KEY]", text)
    text = _SECRET_KV_RE.sub(r"\1[REDACTED]", text)
    text = _EMAIL_RE.sub(r"[REDACTED_EMAIL]@\2", text)
    text = _RAZORPAY_RE.sub("[REDACTED_RZP_KEY]", text)
    if len(text) > max_length:
        return text[: max_length - 3] + "..."
    return text


def redact_obj(value: Any) -> Any:
    """Recursively sanitize nested dicts/lists before persisting or logging."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(
                tok in key_lower
                for tok in ("password", "secret", "token", "api_key", "apikey", "authorization", "otp")
            ):
                sanitized[str(k)] = "[REDACTED]"
            else:
                sanitized[str(k)] = redact_obj(v)
        return sanitized
    if isinstance(value, list):
        return [redact_obj(item) for item in value]
    return value
