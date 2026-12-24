import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.api import _failed, app
from app.db import User
from app.security import hash_password

PASSWORD = "test-password-1"


@pytest.fixture()
def client(seeded):
    for email, role in (("admin@t.io", "admin"), ("manager@t.io", "manager"), ("viewer@t.io", "viewer")):
        seeded.add(User(email=email, name=role.title(), role=role, password_hash=hash_password(PASSWORD)))
    seeded.commit()
    _failed.clear()
    with TestClient(app) as c:
        yield c


def login(client, who):
    r = client.post("/api/auth/login", json={"email": f"{who}@t.io", "password": PASSWORD})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_login_and_roles(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/stats/summary").status_code == 401
    assert client.post("/api/auth/login", json={"email": "viewer@t.io", "password": "nope"}).status_code == 401

    viewer = login(client, "viewer")
    assert client.get("/api/auth/me", headers=viewer).json()["role"] == "viewer"
    assert client.get("/api/stats/summary", headers=viewer).json()["violations"] == 6
    # a viewer can read but can't change incidents, settings or users
    assert client.patch("/api/incidents/1", json={"status": "resolved"}, headers=viewer).status_code == 403
    assert client.get("/api/settings", headers=viewer).status_code == 403
    assert client.get("/api/settings", headers=login(client, "manager")).status_code == 403
    assert client.get("/api/settings", headers=login(client, "admin")).json()["blur_faces"] is True


def test_login_lockout(client):
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "viewer@t.io", "password": "wrong"})
    r = client.post("/api/auth/login", json={"email": "viewer@t.io", "password": PASSWORD})
    assert r.status_code == 429


def test_incident_workflow(client):
    manager = login(client, "manager")
    items = client.get("/api/incidents", params={"type": "no_vest"}, headers=manager).json()
    assert items["total"] == 2 and items["items"][0]["status"] == "open"
    incident_id = items["items"][0]["id"]

    users = client.get("/api/users", headers=manager).json()
    viewer_id = next(u["id"] for u in users if u["role"] == "viewer")
    r = client.patch(f"/api/incidents/{incident_id}", headers=manager,
                     json={"status": "acknowledged", "assignee_id": viewer_id, "note": "on my way"})
    detail = r.json()
    assert detail["status"] == "acknowledged" and detail["assignee"]["id"] == viewer_id
    assert [e["action"] for e in detail["events"]] == ["status", "assigned", "comment"]

    # a false alarm is removed from every KPI but stays in the incident list
    client.patch(f"/api/incidents/{incident_id}", headers=manager, json={"status": "false_positive"})
    summary = client.get("/api/stats/summary", headers=manager).json()
    assert summary["violations"] == 5
    assert summary["incidents"]["by_status"]["false_positive"] == 1
    assert summary["incidents"]["false_positive_rate"] == 1.0
    assert client.get("/api/incidents", headers=manager).json()["total"] == 6

    r = client.post("/api/incidents/bulk", headers=manager, json={"ids": [1, 2, 3], "status": "resolved"})
    assert r.json()["updated"] >= 2
    assert client.get("/api/incidents", params={"status": "resolved"}, headers=manager).json()["total"] >= 2

    csv = client.get("/api/incidents/export.csv", headers=manager).text.splitlines()
    assert csv[0].startswith("id,occurred_at") and len(csv) == 7


def test_users_and_settings(client):
    admin = login(client, "admin")
    r = client.post("/api/users", headers=admin, json={"email": "new@t.io", "name": "New", "role": "manager",
                                                        "password": "long-enough-1"})
    assert r.status_code == 201
    assert client.post("/api/users", headers=admin, json={"email": "new@t.io", "name": "x",
                                                           "password": "long-enough-1"}).status_code == 409
    admin_id = client.get("/api/auth/me", headers=admin).json()["id"]
    r = client.patch(f"/api/users/{admin_id}", headers=admin, json={"role": "viewer"})
    assert r.status_code == 400  # the last admin can't remove their own rights

    assert client.put("/api/settings", headers=admin, json={"retention_days": 30}).json()["retention_days"] == 30
    assert client.put("/api/settings", headers=admin, json={"alert_webhook_url": "http://x"}).status_code == 400
    assert client.put("/api/settings", headers=admin, json={"nope": 1}).status_code == 400

    actions = [a["action"] for a in client.get("/api/audit", headers=admin).json()["items"]]
    assert "settings_changed" in actions and "user_created" in actions and "login" in actions


def test_areas(client):
    admin = login(client, "admin")
    areas = client.get("/api/areas", headers=admin).json()["areas"]
    gate = next(a for a in areas if a["name"] == "Gate 2")
    zone = {"name": "Truck lane", "polygon": [[0, 0.5], [0.4, 0.5], [0.4, 1]]}
    r = client.put(f"/api/areas/{gate['id']}", headers=admin,
                   json={"name": "Gate 2", "description": "entrance", "danger_zones": [zone]})
    assert r.status_code == 200 and r.json()["danger_zones"][0]["name"] == "Truck lane"
    bad = {"name": "x", "polygon": [[0, 0], [2, 0], [1, 1]]}
    assert client.put(f"/api/areas/{gate['id']}", headers=admin,
                      json={"name": "Gate 2", "danger_zones": [bad]}).status_code == 400
    assert client.post("/api/areas", headers=login(client, "manager"), json={"name": "x"}).status_code == 403


def test_other_endpoints(client):
    viewer = login(client, "viewer")
    trend = client.get("/api/stats/trend", headers=viewer).json()
    assert sum(d["no_helmet"] for d in trend) == 3
    assert client.get("/api/stats/breakdown", params={"group_by": "hour"}, headers=viewer).status_code == 200
    assert client.get("/api/stats/breakdown", params={"group_by": "bad"}, headers=viewer).status_code == 400

    r = client.post("/api/ask", json={"question": "hello"}, headers=viewer)  # no GROQ_API_KEY in the tests
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]

    r = client.get("/api/report", params={"start": "2026-12-14", "end": "2026-12-27"}, headers=viewer)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"

    manager = login(client, "manager")
    assert client.post("/api/runs", files={"file": ("a.mp4", b"x")}, data={"area": "Gate 2"},
                       headers=viewer).status_code == 403
    assert client.post("/api/runs", files={"file": ("notes.txt", b"hi")}, data={"area": "Gate 2"},
                       headers=manager).status_code == 400
    assert client.post("/api/runs", files={"file": ("a.mp4", b"x")}, data={"area": "Nowhere"},
                       headers=manager).status_code == 400


def test_signed_file_links(client):
    from app.config import SNAPSHOT_DIR
    from app.security import signed_url

    (SNAPSHOT_DIR / "t.jpg").write_bytes(b"img")
    url = signed_url("snapshots", "t.jpg")
    assert client.get(url).content == b"img"
    assert client.get(url.replace("sig=", "sig=0")).status_code == 403
    assert client.get(f"/api/files/snapshots/t.jpg?exp={int(time.time()) - 10}&sig=x").status_code == 403


def test_alert_cooldown(seeded):
    from app.alerts import notify
    from app.db import Violation

    first, second = (Violation(run_id=2, track_id=i, type="danger_zone", area="Crane area", severity="high",
                               occurred_at=datetime(2026, 12, 23, 9, i), video_time_s=0, confidence=0.9)
                     for i in (1, 3))
    seeded.add_all([first, second])
    seeded.flush()
    notify(seeded, first)
    seeded.flush()
    assert notify(seeded, second) == [] and len(first.run.violations) >= 1
    from sqlalchemy import func, select

    from app.db import Alert
    # only the first one created an alert: same area and type 2 minutes later
    assert seeded.scalar(select(func.count(Alert.id))) == 1
