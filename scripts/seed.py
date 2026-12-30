"""Idempotent seed script for Connected University fictional demo accounts.

Reads credentials strictly from environment variables so passwords are never
hardcoded in source control.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.auth.security import hash_password
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models.user import User, UserRole


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("replace-with-"):
        raise RuntimeError(
            f"Environment variable '{name}' is missing or still uses the placeholder value. "
            f"Set it in your .env file before running scripts/seed.py."
        )
    return value


def seed_users() -> None:
    """Create or update the two fictional Connected University demo accounts."""
    settings = get_settings()
    init_db()

    accounts = [
        {
            "email": os.getenv("DEMO_MARKETING_EMAIL", "marketing.lead@connected.example.edu").strip().lower(),
            "full_name": os.getenv("DEMO_MARKETING_NAME", "Maya Patel").strip(),
            "role": UserRole.MARKETING_USER,
            "password": _require_env("DEMO_MARKETING_PASSWORD"),
        },
        {
            "email": os.getenv("DEMO_ADVISOR_EMAIL", "admissions.advisor@connected.example.edu").strip().lower(),
            "full_name": os.getenv("DEMO_ADVISOR_NAME", "Daniel Brooks").strip(),
            "role": UserRole.ADMISSIONS_ADVISOR,
            "password": _require_env("DEMO_ADVISOR_PASSWORD"),
        },
    ]

    with SessionLocal() as db:
        for account in accounts:
            existing = db.execute(select(User).where(User.email == account["email"])).scalar_one_or_none()
            if existing is not None:
                print(f"[SKIP] Account already exists: {account['email']} ({existing.role.value})")
                continue

            user = User(
                email=account["email"],
                full_name=account["full_name"],
                role=account["role"],
                password_hash=hash_password(account["password"]),
                is_active=True,
            )
            db.add(user)
            db.commit()
            print(f"[OK] Seeded {account['role'].value}: {account['email']}")

    if settings.is_production:
        print("[INFO] Seed completed in production mode. Remove temporary seed password env vars if no longer needed.")


if __name__ == "__main__":
    try:
        seed_users()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
