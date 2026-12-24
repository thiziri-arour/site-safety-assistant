# Public demo mode (DEMO_MODE=1): used for the online version of the project.
# - loads a ready-made demo dataset on first start
# - moves all dates so the newest incident is from today
# - visitors sign in as a safety manager; uploads and admin stay locked
import os
import secrets
import shutil
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import DateTime, func, select, text

from app.config import DATA_DIR, ROOT
from app.db import Base, SessionLocal, User, Violation
from app.security import hash_password

DEMO = os.getenv("DEMO_MODE", "0") == "1"
BUNDLE_DIR = Path(os.getenv("DEMO_BUNDLE", ROOT / "demo"))
DEMO_EMAIL = "manager@demo.site"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "safety-demo-2026")


def load_bundle():
    """Copy the demo dataset into the data folder, only if there is no database yet."""
    if (DATA_DIR / "safety.db").exists() or not (BUNDLE_DIR / "safety.db").exists():
        return False
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BUNDLE_DIR / "safety.db", DATA_DIR / "safety.db")
    for folder in ("snapshots", "media"):
        if (BUNDLE_DIR / folder).exists():
            shutil.copytree(BUNDLE_DIR / folder, DATA_DIR / folder, dirs_exist_ok=True)
    return True


def shift_dates(session, today=None):
    """Move every date by whole days so the newest incident happens today (keeps the time of day)."""
    newest = session.scalar(select(func.max(Violation.occurred_at)))
    if newest is None:
        return 0
    days = ((today or date.today()) - newest.date()).days
    if days == 0:
        return 0
    for table in Base.metadata.sorted_tables:
        columns = [c.name for c in table.columns if isinstance(c.type, DateTime)]
        if columns:
            sets = ", ".join(f"{c} = datetime({c}, :shift)" for c in columns)
            session.execute(text(f"UPDATE {table.name} SET {sets}"), {"shift": f"{days:+d} days"})
    return days


def lock_accounts(session):
    """Demo accounts keep the public password, the admin gets a private one."""
    admin_password = os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(24)
    for user in session.scalars(select(User)):
        if user.role == "admin":
            user.password_hash = hash_password(admin_password)


def prepare():
    if not DEMO:
        return
    load_bundle()
    with SessionLocal() as session:
        shift_dates(session)
        lock_accounts(session)
        session.commit()


def demo_info():
    if not DEMO:
        return {"demo": False}
    return {"demo": True, "email": DEMO_EMAIL, "password": DEMO_PASSWORD}


def blocked(message="This is turned off in the public demo."):
    from fastapi import HTTPException

    if DEMO:
        raise HTTPException(403, message)
