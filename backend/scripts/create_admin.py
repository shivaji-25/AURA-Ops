"""Secure CLI utility to bootstrap or reset a local AURA-Ops ADMIN account.

Reads credentials from environment variables (AURA_ADMIN_USERNAME, AURA_ADMIN_EMAIL,
AURA_ADMIN_PASSWORD) or interactive hidden prompt (getpass) with confirmation.
Never hardcodes passwords or accepts passwords as CLI arguments.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.passwords import hash_password
from backend.app.database import get_session_factory
from backend.app.models.user import AuraOpsUser
from backend.app.services import AuditService


def _read_password(prompt: str) -> str:
    env_pw = os.environ.get("AURA_ADMIN_PASSWORD")
    if env_pw:
        if len(env_pw) < 8:
            raise ValueError("Password must be at least 8 characters.")
        return env_pw
    pw = getpass.getpass(prompt)
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters.")
    confirm = getpass.getpass("Confirm password: ")
    if pw != confirm:
        raise ValueError("Passwords do not match. No changes were made.")
    return pw


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap or reset an AURA-Ops ADMIN account.")
    parser.add_argument("--username", help="Username (defaults to AURA_ADMIN_USERNAME or prompt).")
    parser.add_argument("--email", help="Email (defaults to AURA_ADMIN_EMAIL or prompt).")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="Reset password for an existing account via hidden prompt.",
    )
    args = parser.parse_args()

    username = (args.username or os.environ.get("AURA_ADMIN_USERNAME") or input("Username: ")).strip().lower()
    if not username:
        print("Error: username is required.")
        return 1

    db = get_session_factory()()
    try:
        if args.reset_password:
            user = db.query(AuraOpsUser).filter(
                (AuraOpsUser.username == username) | (AuraOpsUser.email == username)
            ).first()
            if user is None:
                print(f"Error: account '{username}' not found.")
                return 1
            try:
                password = _read_password(f"New password for '{user.username}' (min 8 chars): ")
            except ValueError as exc:
                print(f"Error: {exc}")
                return 1
            user.password_hash = hash_password(password)
            AuditService(db).record(
                actor_id="cli-reset",
                actor_role="SYSTEM_AGENT",
                event_type="ADMIN_PASSWORD_RESET",
                entity_type="aura_ops_user",
                entity_id=str(user.user_id),
                outcome="SUCCESS",
                metadata={"username": user.username, "role": user.role},
            )
            db.commit()
            print(f"Password updated for '{user.username}' (user_id={user.user_id}).")
            return 0

        email = (args.email or os.environ.get("AURA_ADMIN_EMAIL") or input("Admin email: ")).strip().lower()
        existing = db.query(AuraOpsUser).filter(
            (AuraOpsUser.username == username) | (AuraOpsUser.email == email)
        ).first()
        if existing is not None:
            print(
                f"Account '{existing.username}' already exists (no overwrite performed). "
                "Use --reset-password to reset its password."
            )
            return 0
        try:
            password = _read_password("Admin password (min 8 chars): ")
        except ValueError as exc:
            print(f"Error: {exc}")
            return 1
        user = AuraOpsUser(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role="ADMIN",
            is_active=True,
            created_by="cli-bootstrap",
        )
        db.add(user)
        db.flush()
        AuditService(db).record(
            actor_id="cli-bootstrap",
            actor_role="SYSTEM_AGENT",
            event_type="ADMIN_BOOTSTRAPPED",
            entity_type="aura_ops_user",
            entity_id=str(user.user_id),
            outcome="SUCCESS",
            metadata={"username": username, "role": "ADMIN"},
        )
        db.commit()
        print(f"Created ADMIN account '{username}' (user_id={user.user_id}).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
