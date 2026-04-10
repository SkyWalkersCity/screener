"""Seed script — runs before the API starts. Creates the default admin user
with a real bcrypt hash if it doesn't already exist.

Usage: python -m scripts.seed
"""

import time

from sqlalchemy import text

from app.db import db_session, engine
from app.models import User, Base
from app.auth import hash_password


def wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    for i in range(retries):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                return
        except Exception:
            print(f"[seed] waiting for db... ({i+1}/{retries})")
            time.sleep(delay)
    raise RuntimeError("could not connect to database")


def seed() -> None:
    wait_for_db()

    # Ensure tables exist (idempotent — init.sql should have created them,
    # but this handles the case where compose starts API before init.sql runs).
    Base.metadata.create_all(bind=engine)

    with db_session() as db:
        existing = db.query(User).filter(User.email == "admin@screener.local").first()
        if not existing:
            db.add(User(
                email="admin@screener.local",
                password_hash=hash_password("admin"),
            ))
            print("[seed] created user: admin@screener.local / admin")
        else:
            print("[seed] admin user already exists, skipping")


if __name__ == "__main__":
    seed()
