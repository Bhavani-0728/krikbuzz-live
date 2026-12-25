r"""Controlled development-only script to create or promote an ADMIN account.

Reads credentials strictly from environment variables (never hardcoded):
    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME (optional)

Usage (from backend/):
    $env:ADMIN_EMAIL="admin@example.com"
    $env:ADMIN_PASSWORD="your-strong-password"
    .\.venv\Scripts\python.exe -m scripts.seed_admin
"""

import os
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User, UserRole


def main() -> int:
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")
    name = os.getenv("ADMIN_NAME", "Krikbuzz Admin").strip() or "Krikbuzz Admin"

    if not email or not password:
        print(
            "Error: ADMIN_EMAIL and ADMIN_PASSWORD environment variables are required.",
            file=sys.stderr,
        )
        return 1

    if len(password) < 8:
        print("Error: ADMIN_PASSWORD must be at least 8 characters.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(
                name=name,
                email=email,
                hashed_password=hash_password(password),
                role=UserRole.ADMIN.value,
            )
            db.add(user)
            db.commit()
            print(f"Created ADMIN account for {email}.")
        elif user.role == UserRole.ADMIN.value:
            print(f"ADMIN account for {email} already exists; no changes made.")
        else:
            print(
                f"Error: account for {email} already exists with role {user.role}; "
                "refusing to overwrite it.",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
