"""CLI utility to safely provision an initial LEGACYX user/ADMIN without hardcoded passwords."""

from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy import select

from app.audit.ledger import record_audit_event
from app.auth.security import hash_password
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.entities import User


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an initial LEGACYX RBAC user safely.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", default="Platform Administrator")
    parser.add_argument("--role", default="ADMIN", choices=["ADMIN", "ENGINEER", "REVIEWER", "AUDITOR"])
    parser.add_argument("--password", default=None, help="Password (or set LEGACYX_BOOTSTRAP_PASSWORD env var).")
    args = parser.parse_args()

    raw_pw = args.password or os.environ.get("LEGACYX_BOOTSTRAP_PASSWORD", "")
    if len(raw_pw) < 8:
        print("ERROR: Provide --password (min 8 chars) or set LEGACYX_BOOTSTRAP_PASSWORD.", file=sys.stderr)
        return 1

    factory = get_session_factory(get_settings())
    if factory is None:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    with factory() as db:
        existing = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if existing is not None:
            print(f"User '{args.email}' already exists (role={existing.role}).")
            return 0
        user = User(
            email=args.email.strip().lower(),
            full_name=args.full_name.strip(),
            role=args.role,
            password_hash=hash_password(raw_pw),
            is_active=True,
        )
        db.add(user)
        db.flush()
        record_audit_event(
            db,
            event_type="USER_CREATED",
            entity_type="user",
            entity_id=str(user.id),
            actor_id=user.id,
            actor_role=user.role,
            payload={"email": user.email, "role": user.role, "via": "cli_bootstrap"},
        )
        db.commit()
        print(f"Created user '{user.email}' with role={user.role} (id={user.id}).")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
