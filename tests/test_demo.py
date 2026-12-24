from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app import demo
from app.db import Run, Violation
from app.security import verify_password
from tests.test_api import client, login  # noqa: F401 (client is a fixture)


def test_shift_dates_moves_newest_incident_to_today(seeded):
    before = seeded.scalar(select(func.max(Violation.occurred_at)))
    days = demo.shift_dates(seeded, today=date(2027, 3, 1))
    seeded.commit()
    seeded.expire_all()
    after = seeded.scalar(select(func.max(Violation.occurred_at)))
    assert days == (date(2027, 3, 1) - before.date()).days
    assert after.date() == date(2027, 3, 1)
    assert after.time().replace(microsecond=0) == before.time().replace(microsecond=0)  # time of day kept
    run = seeded.scalar(select(Run).where(Run.filename == "a.mp4"))
    assert run.recorded_at == datetime(2026, 12, 14, 8) + timedelta(days=days)


def test_demo_mode_locks_uploads_and_passwords(client, monkeypatch):
    monkeypatch.setattr(demo, "DEMO", True)
    assert client.get("/api/demo").json()["demo"] is True
    headers = login(client, "manager")
    res = client.post("/api/runs", headers=headers, data={"area": "Gate 2"}, files={"file": ("a.mp4", b"x")})
    assert res.status_code == 403
    res = client.post("/api/auth/password", headers=headers, json={"current": "x", "new": "longenough1"})
    assert res.status_code == 403


def test_demo_mode_gives_admin_a_private_password(seeded, monkeypatch):
    from app.db import User
    from app.security import hash_password

    seeded.add(User(email="boss@demo.site", name="Boss", role="admin", password_hash=hash_password("public-pass")))
    seeded.commit()
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    demo.lock_accounts(seeded)
    boss = seeded.scalar(select(User).where(User.email == "boss@demo.site"))
    assert not verify_password("public-pass", boss.password_hash)


def test_demo_off_by_default(client):
    assert client.get("/api/demo").json() == {"demo": False}
