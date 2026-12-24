# site areas (one per camera) and their danger zones, stored in the database
# config/zones.json is only used to create the first areas

from sqlalchemy import func, select

from app.config import load_areas
from app.db import Area, Run


def seed_areas(session):
    if session.scalar(select(func.count(Area.id))):
        return
    for name, conf in load_areas().items():
        session.add(Area(name=name, description=conf.get("description", ""),
                         danger_zones=conf.get("danger_zones", [])))
    session.commit()


def get_area(session, name):
    return session.scalar(select(Area).where(func.lower(Area.name) == name.lower()))


def zones_for(session, name):
    area = get_area(session, name)
    return area.danger_zones if area else []


def area_names(session):
    configured = session.scalars(select(Area.name)).all()
    seen = session.scalars(select(Run.area).distinct()).all()
    return sorted(set(configured) | set(seen))


def validate_zones(zones):
    clean = []
    for zone in zones:
        name = str(zone.get("name", "")).strip()
        points = zone.get("polygon", [])
        if not name or len(points) < 3:
            raise ValueError("each zone needs a name and at least 3 points")
        pts = []
        for p in points:
            x, y = float(p[0]), float(p[1])
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError("points are relative to the frame, between 0 and 1")
            pts.append([round(x, 4), round(y, 4)])
        clean.append({"name": name[:100], "polygon": pts})
    return clean
