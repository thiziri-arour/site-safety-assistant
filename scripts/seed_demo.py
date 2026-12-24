# runs the real pipeline on the demo videos, as if they were recorded over the
# last 10 days by 3 cameras, so the website and the assistant have history.
#
# it also creates demo accounts and a simulated review history (who acknowledged or
# resolved what), because a real team would have done that work over the 10 days.
#
# python scripts/seed_demo.py --reset    (after make_demo_videos.py)

import argparse
import os
import random
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.areas import get_area, seed_areas  # noqa: E402
from app.db import Base, IncidentEvent, SessionLocal, User, Violation, engine, init_db  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.vision.pipeline import create_run, process_video  # noqa: E402

AREAS = {"north_scaffold": ("North scaffold", time(8, 15)), "gate2": ("Gate 2", time(7, 40)),
         "crane_area": ("Crane area", time(10, 5))}
DESCRIPTIONS = {"North scaffold": "Camera 1, scaffolding of building B, levels 0 to 3",
                "Gate 2": "Camera 2, main entrance for workers and delivery trucks",
                "Crane area": "Camera 3, tower crane lifting zone"}

USERS = [  # email, name, role
    ("admin@demo.site", "Sam Admin", "admin"),
    ("manager@demo.site", "Alex Morel", "manager"),
    ("lea@demo.site", "Lea Martin", "manager"),
    ("viewer@demo.site", "Jordan Viewer", "viewer"),
]

COMMENTS = {
    "no_helmet": ["Talked to the worker, helmet put back on.", "Spare helmet given at the gate.",
                  "Subcontractor team leader informed."],
    "no_vest": ["Vest given, worker reminded of rule 2.1.", "Delivery driver, vest handed at the gate.",
                "Checked on site, vest was in the van."],
    "danger_zone": ["Lift stopped, zone cleared.", "Barriers moved back in place under the crane.",
                    "Toolbox talk planned with the crane team."],
}
FALSE_ALARM = ["Worker wears a dark vest, not visible on camera.", "Not a worker, reflection on the window.",
               "Helmet hidden by the scaffolding pole."]


def create_users(session):
    password = os.getenv("DEMO_PASSWORD", "safety-demo-2026")
    users = []
    for email, name, role in USERS:
        user = User(email=email, name=name, role=role, password_hash=hash_password(password))
        session.add(user)
        users.append(user)
    session.commit()
    return users


def simulate_reviews(session, managers, now):
    rnd = random.Random(7)
    for v in session.scalars(select(Violation).order_by(Violation.occurred_at)):
        age_h = (now - v.occurred_at).total_seconds() / 3600
        who = rnd.choice(managers)
        roll = rnd.random()
        t = v.occurred_at + timedelta(minutes=rnd.randint(3, 50))
        if age_h < 30:
            if roll < 0.55:
                continue  # still open
            steps = ["acknowledged"]
        elif roll < 0.12:
            steps = ["false_positive"]
        elif roll < 0.25:
            steps = ["acknowledged"]
        else:
            steps = ["acknowledged", "resolved"]

        v.assignee_id = who.id
        session.add(IncidentEvent(violation_id=v.id, user_id=who.id, action="assigned",
                                  detail=f"assigned to {who.name}", created_at=t))
        previous = "open"
        for status in steps:
            if status == "resolved":
                t = min(now, t + timedelta(hours=rnd.uniform(0.5, 26 if v.severity == "medium" else 6)))
                session.add(IncidentEvent(violation_id=v.id, user_id=who.id, action="comment",
                                          detail=rnd.choice(COMMENTS[v.type]), created_at=t))
            if status == "false_positive":
                session.add(IncidentEvent(violation_id=v.id, user_id=who.id, action="comment",
                                          detail=rnd.choice(FALSE_ALARM), created_at=t))
            session.add(IncidentEvent(violation_id=v.id, user_id=who.id, action="status",
                                      detail=f"{previous} -> {status}", created_at=t))
            previous = status
        v.status, v.updated_at = previous, t
        v.resolved_at = t if previous in ("resolved", "false_positive") else None
    session.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--videos", default="data/demo")
    parser.add_argument("--reset", action="store_true", help="delete the database first")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(engine)
    init_db()
    session = SessionLocal()
    seed_areas(session)
    for name, text in DESCRIPTIONS.items():
        area = get_area(session, name)
        if area:
            area.description = text
    session.commit()
    users = [] if session.scalar(select(User.id).limit(1)) else create_users(session)

    today = date.today()
    for path in sorted(Path(args.videos).glob("*.mp4")):
        m = re.match(r"(.+)_day(\d+)\.mp4", path.name)
        if not m:
            continue
        area, start = AREAS[m.group(1)]
        day = today - timedelta(days=9 - int(m.group(2)))
        run = create_run(session, path.name, area, datetime.combine(day, start))
        print(f"{path.name} -> {area} {day} ...", end=" ", flush=True)
        process_video(run.id, path, send_alerts=False)
        session.refresh(run)
        print(f"{run.workers} workers, {len(run.violations)} violations, {run.processing_fps} fps")

    if users:
        simulate_reviews(session, [u for u in users if u.role == "manager"], datetime.now())
    session.close()


if __name__ == "__main__":
    main()
