import asyncio
import csv
import io
import json
import os
import time
import uuid
from pathlib import Path
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import demo, stats
from app.agent.agent import AgentUnavailable, ask
from app.alerts import send_test
from app.areas import area_names, get_area, seed_areas, validate_zones
from app.config import MEDIA_DIR, ROOT, SNAPSHOT_DIR, UPLOAD_DIR
from app.db import Alert, Area, AuditLog, IncidentEvent, Run, SessionLocal, User, Violation, get_session, init_db
from app.privacy import apply_retention
from app.rag import search_rules
from app.report import build_report
from app.security import (ROLES, audit, check_signature, create_token, current_user, hash_password, require,
                          signed_url, user_from_token, verify_password)
from app.settings_store import get_settings, update_settings
from app.vision.pipeline import create_run, process_video
from app.vision.rules import VIOLATION_TYPES

VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
STATUSES = ("open", "acknowledged", "resolved", "false_positive")


def startup_tasks():
    if demo.DEMO:
        demo.load_bundle()
    init_db()
    demo.prepare()
    with SessionLocal() as session:
        seed_areas(session)
        if not session.scalar(select(func.count(User.id))) and os.getenv("ADMIN_EMAIL"):
            session.add(User(email=os.getenv("ADMIN_EMAIL").lower(), name="Admin", role="admin",
                             password_hash=hash_password(os.getenv("ADMIN_PASSWORD", ""))))
        apply_retention(session, get_settings(session)["retention_days"])
        session.commit()


@asynccontextmanager
async def lifespan(_app):
    startup_tasks()
    yield


app = FastAPI(title="Site Safety Assistant", version="2.0", lifespan=lifespan)
api = APIRouter(prefix="/api")

viewer, manager, admin = require("viewer"), require("manager"), require("admin")


# ---------- serializers ----------

def user_to_dict(u):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active,
            "created_at": u.created_at.isoformat(timespec="seconds"),
            "last_login": u.last_login.isoformat(timespec="seconds") if u.last_login else None}


def run_to_dict(run):
    return {
        "id": run.id, "filename": run.filename, "area": run.area,
        "recorded_at": run.recorded_at.isoformat(timespec="seconds"),
        "status": run.status, "progress": run.progress, "error": run.error,
        "frames": run.frames, "duration_s": run.duration_s, "processing_fps": run.processing_fps,
        "workers": run.workers, "violations": len(run.violations),
        "video_url": signed_url("media", run.annotated_video),
    }


def incident_to_dict(v, detail=False):
    out = stats.violation_to_dict(v)
    out.update({
        "snapshot_url": signed_url("snapshots", v.snapshot),
        "assignee": {"id": v.assignee.id, "name": v.assignee.name} if v.assignee else None,
        "updated_at": v.updated_at.isoformat(timespec="seconds") if v.updated_at else None,
        "resolved_at": v.resolved_at.isoformat(timespec="seconds") if v.resolved_at else None,
    })
    if detail:
        out["video_url"] = signed_url("media", v.run.annotated_video) if v.run else None
        out["events"] = [{
            "id": e.id, "action": e.action, "detail": e.detail,
            "user": e.user.name if e.user else "System",
            "created_at": e.created_at.isoformat(timespec="seconds")} for e in v.events]
    return out


def area_to_dict(a, counts):
    return {"id": a.id, "name": a.name, "description": a.description, "danger_zones": a.danger_zones,
            "preview_url": signed_url("snapshots", a.preview), "incidents": counts.get(a.name, 0)}


# ---------- auth ----------

class Login(BaseModel):
    email: str
    password: str


_failed = defaultdict(list)  # email (and ip in the public demo) -> times of failed logins


@api.post("/auth/login")
def login(body: Login, request: Request, session=Depends(get_session)):
    email = body.email.strip().lower()
    now = time.time()
    # in the public demo, lock per visitor so nobody can lock the shared demo account
    key = f"{email}|{request.client.host if request.client else ''}" if demo.DEMO else email
    _failed[key] = [t for t in _failed[key] if now - t < 600]
    if len(_failed[key]) >= 5:
        raise HTTPException(429, "too many failed attempts, try again in 10 minutes")
    user = session.scalar(select(User).where(User.email == email))
    if user is None or not user.active or not verify_password(body.password, user.password_hash):
        _failed[key].append(now)
        audit(session, user, "login_failed", f"{email} from {request.client.host if request.client else '?'}")
        session.commit()
        raise HTTPException(401, "wrong email or password")
    _failed.pop(key, None)
    user.last_login = datetime.now()
    audit(session, user, "login", request.client.host if request.client else "")
    session.commit()
    return {"token": create_token(user), "user": user_to_dict(user)}


@api.get("/demo")
def demo_settings():
    return demo.demo_info()


@api.get("/auth/me")
def me(user=Depends(current_user)):
    return user_to_dict(user)


class PasswordChange(BaseModel):
    current: str
    new: str = Field(min_length=8)


@api.post("/auth/password")
def change_password(body: PasswordChange, user=Depends(current_user), session=Depends(get_session)):
    demo.blocked("Demo accounts are shared, so their password can't be changed.")
    user = session.get(User, user.id)
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "current password is wrong")
    user.password_hash = hash_password(body.new)
    audit(session, user, "password_changed")
    session.commit()
    return {"ok": True}


# ---------- users ----------

class UserIn(BaseModel):
    email: str
    name: str
    role: str = "viewer"
    password: str = Field(min_length=8)


class UserUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=8)


@api.get("/users")
def list_users(_=Depends(viewer), session=Depends(get_session)):
    # everyone can see the team (to assign incidents), only admins can change it
    return [user_to_dict(u) for u in session.scalars(select(User).order_by(User.name))]


@api.post("/users", status_code=201)
def create_user(body: UserIn, user=Depends(admin), session=Depends(get_session)):
    if body.role not in ROLES:
        raise HTTPException(400, f"role must be one of {ROLES}")
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "invalid email")
    if session.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "this email already has an account")
    new = User(email=email, name=body.name.strip(), role=body.role, password_hash=hash_password(body.password))
    session.add(new)
    audit(session, user, "user_created", f"{email} as {body.role}")
    session.commit()
    return user_to_dict(new)


@api.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, user=Depends(admin), session=Depends(get_session)):
    target = session.get(User, user_id)
    if target is None:
        raise HTTPException(404, "user not found")
    if body.role is not None and body.role not in ROLES:
        raise HTTPException(400, f"role must be one of {ROLES}")
    losing_admin = target.role == "admin" and ((body.role and body.role != "admin") or body.active is False)
    if losing_admin:
        admins = session.scalar(select(func.count(User.id)).where(User.role == "admin", User.active))
        if admins <= 1:
            raise HTTPException(400, "the site needs at least one active admin")
    changes = []
    for field in ("name", "role", "active"):
        value = getattr(body, field)
        if value is not None and value != getattr(target, field):
            setattr(target, field, value)
            changes.append(f"{field}={value}")
    if body.password:
        target.password_hash = hash_password(body.password)
        changes.append("password reset")
    audit(session, user, "user_updated", f"{target.email}: {', '.join(changes) or 'no change'}")
    session.commit()
    return user_to_dict(target)


# ---------- areas ----------

class AreaIn(BaseModel):
    name: str
    description: str = ""
    danger_zones: list[dict] = []


@api.get("/areas")
def list_areas(_=Depends(viewer), session=Depends(get_session)):
    counts = {k: c for k, c in session.execute(
        select(Violation.area, func.count(Violation.id)).where(Violation.status != "false_positive")
        .group_by(Violation.area))}
    return {"areas": [area_to_dict(a, counts) for a in session.scalars(select(Area).order_by(Area.name))],
            "violation_types": VIOLATION_TYPES}


def _save_area(session, area, body, user, action):
    try:
        zones = validate_zones(body.danger_zones)
    except (ValueError, TypeError, IndexError) as exc:
        raise HTTPException(400, str(exc))
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "the area needs a name")
    other = get_area(session, name)
    if other is not None and other is not area:
        raise HTTPException(409, "an area with this name already exists")
    if area.id and area.name != name:  # keep the history attached to the new name
        for model in (Run, Violation):
            session.query(model).filter(model.area == area.name).update({"area": name})
    area.name, area.description, area.danger_zones = name, body.description, zones
    session.add(area)
    audit(session, user, action, f"{name}: {len(zones)} danger zone(s)")
    session.commit()
    return area_to_dict(area, {})


@api.post("/areas", status_code=201)
def create_area(body: AreaIn, user=Depends(admin), session=Depends(get_session)):
    return _save_area(session, Area(), body, user, "area_created")


@api.put("/areas/{area_id}")
def update_area(area_id: int, body: AreaIn, user=Depends(admin), session=Depends(get_session)):
    area = session.get(Area, area_id)
    if area is None:
        raise HTTPException(404, "area not found")
    return _save_area(session, area, body, user, "area_updated")


@api.delete("/areas/{area_id}", status_code=204)
def delete_area(area_id: int, user=Depends(admin), session=Depends(get_session)):
    area = session.get(Area, area_id)
    if area is None:
        raise HTTPException(404, "area not found")
    session.delete(area)  # past incidents keep the area name
    audit(session, user, "area_deleted", area.name)
    session.commit()


# ---------- videos ----------

@api.post("/runs", status_code=202)
def upload_video(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    area: str = Form(...),
    recorded_at: str | None = Form(None),
    user=Depends(manager),
    session=Depends(get_session),
):
    demo.blocked("Uploads are turned off in the public demo. Run the project locally to analyze your own videos.")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in VIDEO_EXT:
        raise HTTPException(400, f"unsupported file type, use one of {sorted(VIDEO_EXT)}")
    known = get_area(session, area.strip())
    if known is None:
        raise HTTPException(400, "unknown area, create it first in Areas")
    try:
        when = datetime.fromisoformat(recorded_at) if recorded_at else datetime.now()
    except ValueError:
        raise HTTPException(400, "recorded_at must be an ISO date, e.g. 2026-12-21T08:30")

    path = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    size = 0
    with open(path, "wb") as out:
        while chunk := file.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB << 20:
                out.close()
                path.unlink()
                raise HTTPException(413, f"video larger than {MAX_UPLOAD_MB} MB")
            out.write(chunk)

    run = create_run(session, file.filename, known.name, when)
    audit(session, user, "video_uploaded", f"{file.filename} for {known.name}")
    session.commit()
    background.add_task(process_video, run.id, path)
    return run_to_dict(run)


@api.get("/runs")
def list_runs(limit: int = 100, _=Depends(viewer), session=Depends(get_session)):
    runs = session.scalars(select(Run).order_by(Run.recorded_at.desc()).limit(min(limit, 500)))
    return [run_to_dict(r) for r in runs]


@api.get("/runs/{run_id}")
def get_run(run_id: int, _=Depends(viewer), session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    return run_to_dict(run)


# ---------- incidents ----------

def _incident_query(status, type, area, severity, start, end, assignee, user):
    stmt = stats._filter(select(Violation), type, area, start, end, include_false=True)
    if status:
        stmt = stmt.where(Violation.status.in_(status.split(",")))
    if severity:
        stmt = stmt.where(Violation.severity == severity)
    if assignee == "me":
        stmt = stmt.where(Violation.assignee_id == user.id)
    elif assignee == "none":
        stmt = stmt.where(Violation.assignee_id.is_(None))
    return stmt


@api.get("/incidents")
def list_incidents(status: str | None = None, type: str | None = None, area: str | None = None,
                   severity: str | None = None, start: str | None = None, end: str | None = None,
                   assignee: str | None = None, page: int = Query(1, ge=1),
                   page_size: int = Query(25, ge=1, le=100), user=Depends(viewer), session=Depends(get_session)):
    stmt = _incident_query(status, type, area, severity, start, end, assignee, user)
    total = session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = session.scalars(stmt.order_by(Violation.occurred_at.desc(), Violation.id.desc())
                           .offset((page - 1) * page_size).limit(page_size))
    return {"items": [incident_to_dict(v) for v in rows], "total": total, "page": page, "page_size": page_size}


@api.get("/incidents/export.csv")
def export_incidents(status: str | None = None, type: str | None = None, area: str | None = None,
                     severity: str | None = None, start: str | None = None, end: str | None = None,
                     user=Depends(viewer), session=Depends(get_session)):
    stmt = _incident_query(status, type, area, severity, start, end, None, user)
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(["id", "occurred_at", "area", "zone", "type", "severity", "status", "worker", "confidence",
                  "assignee", "resolved_at", "video_id", "video_time_s"])
    for v in session.scalars(stmt.order_by(Violation.occurred_at)):
        out.writerow([v.id, v.occurred_at.isoformat(timespec="seconds"), v.area, v.zone or "", v.type, v.severity,
                      v.status, v.track_id, v.confidence, v.assignee.name if v.assignee else "",
                      v.resolved_at.isoformat(timespec="seconds") if v.resolved_at else "", v.run_id, v.video_time_s])
    audit(session, user, "incidents_exported")
    session.commit()
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="incidents.csv"'})


@api.get("/incidents/{incident_id}")
def get_incident(incident_id: int, _=Depends(viewer), session=Depends(get_session)):
    v = session.get(Violation, incident_id)
    if v is None:
        raise HTTPException(404, "incident not found")
    return incident_to_dict(v, detail=True)


class IncidentUpdate(BaseModel):
    status: str | None = None
    assignee_id: int | None = None
    unassign: bool = False
    note: str | None = None


def _set_status(session, v, status, user, now, suffix=""):
    session.add(IncidentEvent(violation_id=v.id, user_id=user.id, action="status",
                              detail=f"{v.status} -> {status}{suffix}", created_at=now))
    v.status, v.updated_at = status, now
    v.resolved_at = now if status in ("resolved", "false_positive") else None


@api.patch("/incidents/{incident_id}")
def update_incident(incident_id: int, body: IncidentUpdate, user=Depends(manager), session=Depends(get_session)):
    v = session.get(Violation, incident_id)
    if v is None:
        raise HTTPException(404, "incident not found")
    now = datetime.now()
    changed = False
    if body.status and body.status != v.status:
        if body.status not in STATUSES:
            raise HTTPException(400, f"status must be one of {STATUSES}")
        _set_status(session, v, body.status, user, now)
        changed = True
    if body.unassign and v.assignee_id:
        session.add(IncidentEvent(violation_id=v.id, user_id=user.id, action="assigned", detail="unassigned",
                                  created_at=now))
        v.assignee_id = None
        changed = True
    elif body.assignee_id and body.assignee_id != v.assignee_id:
        target = session.get(User, body.assignee_id)
        if target is None or not target.active:
            raise HTTPException(400, "unknown user")
        session.add(IncidentEvent(violation_id=v.id, user_id=user.id, action="assigned",
                                  detail=f"assigned to {target.name}", created_at=now))
        v.assignee_id = target.id
        changed = True
    if body.note and body.note.strip():
        session.add(IncidentEvent(violation_id=v.id, user_id=user.id, action="comment",
                                  detail=body.note.strip()[:2000], created_at=now))
        changed = True
    if changed:
        v.updated_at = now
        session.commit()
        session.refresh(v)
    return incident_to_dict(v, detail=True)


class BulkUpdate(BaseModel):
    ids: list[int]
    status: str


@api.post("/incidents/bulk")
def bulk_update(body: BulkUpdate, user=Depends(manager), session=Depends(get_session)):
    if body.status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    now, count = datetime.now(), 0
    for v in session.scalars(select(Violation).where(Violation.id.in_(body.ids[:500]))):
        if v.status != body.status:
            _set_status(session, v, body.status, user, now, " (bulk)")
            count += 1
    session.commit()
    return {"updated": count}


# ---------- stats ----------

@api.get("/stats/summary")
def summary(start: str | None = None, end: str | None = None, area: str | None = None,
            _=Depends(viewer), session=Depends(get_session)):
    out = stats.summary(session, start, end, area)
    out["incidents"] = stats.incident_metrics(session, start, end, area)
    return out


@api.get("/stats/breakdown")
def breakdown(group_by: str = "type", type: str | None = None, area: str | None = None,
              start: str | None = None, end: str | None = None, _=Depends(viewer), session=Depends(get_session)):
    if group_by not in ("type", "area", "day", "hour", "severity", "status"):
        raise HTTPException(400, "group_by must be type, area, day, hour, severity or status")
    return stats.breakdown(session, group_by, type, area, start, end)


@api.get("/stats/trend")
def trend(area: str | None = None, start: str | None = None, end: str | None = None,
          _=Depends(viewer), session=Depends(get_session)):
    # one row per day with a count per violation type, for stacked charts
    day = func.date(Violation.occurred_at)
    stmt = stats._filter(select(day, Violation.type, func.count(Violation.id)), None, area, start, end)
    rows = defaultdict(lambda: {t: 0 for t in VIOLATION_TYPES})
    for d, vtype, count in session.execute(stmt.group_by(day, Violation.type).order_by(day)):
        rows[str(d)][vtype] = count
    return [{"day": d, **counts} for d, counts in sorted(rows.items())]


# ---------- assistant, rules, report ----------

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[dict] = []


_questions = defaultdict(list)  # ip -> times of questions, public demo only


def _limit_questions(request):
    if not demo.DEMO:
        return
    ip = request.client.host if request.client else ""
    now = time.time()
    _questions[ip] = [t for t in _questions[ip] if now - t < 3600]
    if len(_questions[ip]) >= 20:
        raise HTTPException(429, "the public demo allows 20 questions per hour")
    return ip


def _count_question(ip):
    if ip is not None:
        _questions[ip].append(time.time())


@api.post("/ask")
def ask_assistant(body: Question, request: Request, user=Depends(viewer), session=Depends(get_session)):
    ip = _limit_questions(request)
    try:
        out = ask(session, body.question, body.history[-10:], area_names(session))
    except AgentUnavailable as exc:
        raise HTTPException(503, "The assistant is not turned on in this demo yet." if demo.DEMO else str(exc))
    _count_question(ip)  # only answered questions count toward the limit
    audit(session, user, "assistant_question", body.question[:200])
    session.commit()
    return out


@api.get("/rules/search")
def rules(q: str, k: int = 3, _=Depends(viewer)):
    return search_rules(q, min(k, 10))


@api.get("/report")
def report(start: str | None = None, end: str | None = None, user=Depends(viewer), session=Depends(get_session)):
    pdf = build_report(session, start, end)
    audit(session, user, "report_downloaded", f"{start} to {end}")
    session.commit()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="safety_report.pdf"'})


# ---------- settings, alerts, audit ----------

@api.get("/settings")
def read_settings(_=Depends(admin), session=Depends(get_session)):
    return get_settings(session)


@api.put("/settings")
def write_settings(body: dict, user=Depends(admin), session=Depends(get_session)):
    try:
        values = update_settings(session, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(session, user, "settings_changed", ", ".join(sorted(body)))
    session.commit()
    return values


class WebhookTest(BaseModel):
    url: str


@api.post("/settings/test-webhook")
def test_webhook(body: WebhookTest, user=Depends(admin), session=Depends(get_session)):
    if not body.url.startswith("https://"):
        raise HTTPException(400, "the webhook URL must start with https://")
    try:
        result = send_test(body.url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"the webhook did not answer: {exc}")
    audit(session, user, "webhook_tested")
    session.commit()
    return result


@api.post("/settings/retention/run")
def run_retention(user=Depends(admin), session=Depends(get_session)):
    removed = apply_retention(session, get_settings(session)["retention_days"])
    audit(session, user, "retention_run", f"{removed} file(s) deleted")
    session.commit()
    return {"removed": removed}


@api.get("/alerts")
def list_alerts(limit: int = 100, _=Depends(manager), session=Depends(get_session)):
    rows = session.execute(select(Alert, Violation).join(Violation, Alert.violation_id == Violation.id)
                           .order_by(Alert.created_at.desc(), Alert.id.desc()).limit(min(limit, 500)))
    return [{"id": a.id, "channel": a.channel, "status": a.status, "error": a.error,
             "created_at": a.created_at.isoformat(timespec="seconds"), "incident_id": v.id,
             "type": v.type, "area": v.area, "severity": v.severity} for a, v in rows]


@api.get("/audit")
def audit_log(page: int = Query(1, ge=1), page_size: int = Query(50, le=200), action: str | None = None,
              _=Depends(admin), session=Depends(get_session)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = session.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                           .offset((page - 1) * page_size).limit(page_size))
    return {"total": total, "items": [{
        "id": r.id, "action": r.action, "detail": r.detail, "user": r.user.name if r.user else None,
        "created_at": r.created_at.isoformat(timespec="seconds")} for r in rows]}


# ---------- files and live events ----------

@api.get("/files/{kind}/{path:path}")
def files(kind: str, path: str, exp: int, sig: str):
    base = {"snapshots": SNAPSHOT_DIR, "media": MEDIA_DIR}.get(kind)
    if base is None or not check_signature(kind, path, exp, sig):
        raise HTTPException(403, "link expired or invalid")
    full = (base / path).resolve()
    if base.resolve() not in full.parents or not full.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(full, headers={"Cache-Control": "private, max-age=3600"})


def _poll(last_id, last_runs):
    with SessionLocal() as session:
        new = list(session.scalars(select(Violation).where(Violation.id > last_id).order_by(Violation.id).limit(50)))
        events = [("incident", incident_to_dict(v)) for v in new]
        for r in session.scalars(select(Run).order_by(Run.id.desc()).limit(10)):
            key = (r.status, r.progress)
            if r.id in last_runs and last_runs[r.id] != key:
                events.append(("run", run_to_dict(r)))
            elif r.id not in last_runs and last_runs.get("_ready"):
                events.append(("run", run_to_dict(r)))
            last_runs[r.id] = key
        last_runs["_ready"] = True
        return events, (new[-1].id if new else last_id)


@api.get("/events")
async def live_events(request: Request, token: str):
    # server-sent events: new incidents and video progress, pushed to the browser.
    # EventSource can't send headers, so the token comes in the query string
    with SessionLocal() as session:
        if user_from_token(session, token) is None:
            raise HTTPException(401, "not logged in")
        last_id = session.scalar(select(func.max(Violation.id))) or 0

    async def stream():
        nonlocal last_id
        last_runs = {}
        _, last_id = await asyncio.to_thread(_poll, last_id, last_runs)  # remember the current state
        yield "retry: 3000\n\n"
        while not await request.is_disconnected():
            events, last_id = await asyncio.to_thread(_poll, last_id, last_runs)
            for name, data in events:
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
            yield ": ping\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api.get("/health")
def health():
    return {"status": "ok"}


app.include_router(api)

# the built website (web/dist), served by the same server in the one-container deploy
WEB_DIST = Path(os.getenv("WEB_DIST", ROOT / "web" / "dist"))
if (WEB_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def website(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "not found")
        file = (WEB_DIST / path).resolve()
        if path and file.is_file() and file.is_relative_to(WEB_DIST.resolve()):
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")
