# site settings an admin can change from the website (privacy, alerts, retention)

import os

from app.db import Setting

DEFAULTS = {
    "blur_faces": True,  # pixelate every head on snapshots and videos
    "keep_raw_video": False,  # delete the uploaded video once it's analyzed
    "retention_days": 90,  # snapshots and annotated videos older than this are deleted
    "alert_min_severity": "high",  # medium = every incident, high = danger zone only
    "alert_cooldown_min": 10,  # max one alert per area and type in this time (alert fatigue)
    "alert_webhook_url": os.getenv("ALERT_WEBHOOK_URL", ""),  # Teams, Slack or any webhook
    "alert_emails": os.getenv("ALERT_EMAILS", ""),  # comma separated, needs SMTP_* in .env
}

TYPES = {
    "blur_faces": bool, "keep_raw_video": bool, "retention_days": int, "alert_min_severity": str,
    "alert_cooldown_min": int, "alert_webhook_url": str, "alert_emails": str,
}


def get_settings(session):
    values = dict(DEFAULTS)
    row = session.get(Setting, "site")
    if row:
        values.update({k: v for k, v in row.value.items() if k in DEFAULTS})
    return values


def update_settings(session, changes):
    values = get_settings(session)
    for key, value in changes.items():
        if key not in DEFAULTS:
            raise ValueError(f"unknown setting {key}")
        try:
            values[key] = TYPES[key](value)
        except (TypeError, ValueError):
            raise ValueError(f"bad value for {key}")
    if values["alert_min_severity"] not in ("medium", "high"):
        raise ValueError("alert_min_severity must be medium or high")
    if not 1 <= values["retention_days"] <= 3650:
        raise ValueError("retention_days must be between 1 and 3650")
    url = values["alert_webhook_url"]
    if url and not url.startswith("https://"):
        raise ValueError("the webhook URL must start with https://")
    row = session.get(Setting, "site")
    if row:
        row.value = values
    else:
        session.add(Setting(key="site", value=values))
    return values
