# sends a notification when a serious incident is detected: webhook (Teams, Slack...) and email
#
# a cooldown per area and type avoids sending 20 messages for the same problem

import json
import os
import smtplib
import threading
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select

from app.db import Alert, SessionLocal, Violation
from app.settings_store import get_settings
from app.vision.rules import VIOLATION_TYPES

SEVERITY_ORDER = {"medium": 0, "high": 1}
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:5173")


def severity_of(violation_type):
    return "high" if violation_type == "danger_zone" else "medium"


def message(v):
    where = v.area + (f" ({v.zone})" if v.zone else "")
    title = f"[{v.severity.upper()}] {VIOLATION_TYPES.get(v.type, v.type)} - {where}"
    text = (f"{title}\nWorker #{v.track_id} at {v.occurred_at:%d %b %H:%M}, confidence {v.confidence:.0%}.\n"
            f"Open the incident: {PUBLIC_URL}/incidents/{v.id}")
    return title, text


def should_alert(session, v, settings):
    if SEVERITY_ORDER[v.severity] < SEVERITY_ORDER[settings["alert_min_severity"]]:
        return False
    since = v.occurred_at - timedelta(minutes=settings["alert_cooldown_min"])
    recent = session.scalar(
        select(Alert.id).join(Violation, Alert.violation_id == Violation.id)
        .where(Violation.area == v.area, Violation.type == v.type, Violation.id != v.id,
               Violation.occurred_at >= since, Violation.occurred_at <= v.occurred_at, Alert.status == "sent")
        .limit(1))
    return recent is None


def _post_webhook(url, title, text, v):
    # "text" is understood by Slack and Teams incoming webhooks, the rest is for custom tools
    body = {"text": text, "title": title, "incident": {
        "id": v.id, "type": v.type, "severity": v.severity, "area": v.area, "zone": v.zone,
        "occurred_at": v.occurred_at.isoformat(timespec="seconds")}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"webhook answered {resp.status}")


def _send_email(recipients, title, text):
    host = os.getenv("SMTP_HOST")
    if not host:
        raise RuntimeError("SMTP_HOST is not set")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = title, os.getenv("SMTP_FROM", "safety@localhost"), recipients
    msg.set_content(text)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
        if os.getenv("SMTP_USER"):
            smtp.starttls()
            smtp.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def notify(session, v, send=True):
    # records which alerts must go out; sending happens in a thread so the video analysis isn't slowed
    settings = get_settings(session)
    if not should_alert(session, v, settings):
        return []
    jobs = []
    if settings["alert_webhook_url"]:
        jobs.append(("webhook", settings["alert_webhook_url"]))
    if settings["alert_emails"]:
        jobs.append(("email", settings["alert_emails"]))
    if not jobs:  # nothing configured: still shown live in the website
        session.add(Alert(violation_id=v.id, channel="in_app", status="sent", created_at=v.occurred_at))
        return []
    rows = []
    for channel, target in jobs:
        alert = Alert(violation_id=v.id, channel=channel, status="pending", created_at=v.occurred_at)
        session.add(alert)
        rows.append((alert, channel, target))
    session.flush()
    if send:
        ids = [(a.id, c, t) for a, c, t in rows]
        threading.Thread(target=_deliver, args=(v.id, ids), daemon=True).start()
    return rows


def _deliver(violation_id, jobs):
    session = SessionLocal()
    try:
        v = session.get(Violation, violation_id)
        title, text = message(v)
        for alert_id, channel, target in jobs:
            alert = session.get(Alert, alert_id)
            try:
                if channel == "webhook":
                    _post_webhook(target, title, text, v)
                else:
                    _send_email(target, title, text)
                alert.status = "sent"
            except Exception as exc:  # noqa: BLE001  shown in the alerts page
                alert.status, alert.error = "failed", str(exc)[:500]
            alert.created_at = datetime.now()
        session.commit()
    finally:
        session.close()


def send_test(url):
    title = "Site Safety Assistant test"
    body = json.dumps({"text": "Test alert from Site Safety Assistant. Alerts are working."}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return {"status": resp.status, "title": title}
