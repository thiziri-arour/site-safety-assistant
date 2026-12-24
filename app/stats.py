# every number shown in the dashboard, the report and the agent answers comes from here,
# so they always agree with each other

from datetime import date, datetime, time, timedelta

from sqlalchemy import extract, func, select

from app.db import Run, Violation
from app.vision.rules import VIOLATION_TYPES


def to_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _bounds(start, end):
    # dates are inclusive: end=2026-12-20 means until 2026-12-20 23:59:59
    start, end = to_date(start), to_date(end)
    lo = datetime.combine(start, time.min) if start else None
    hi = datetime.combine(end + timedelta(days=1), time.min) if end else None
    return lo, hi


def _filter(stmt, violation_type=None, area=None, start=None, end=None, include_false=False):
    lo, hi = _bounds(start, end)
    if not include_false:  # false alarms marked by a manager don't count anywhere
        stmt = stmt.where(Violation.status != "false_positive")
    if violation_type:
        stmt = stmt.where(Violation.type == violation_type)
    if area:
        stmt = stmt.where(func.lower(Violation.area) == area.lower())
    if lo:
        stmt = stmt.where(Violation.occurred_at >= lo)
    if hi:
        stmt = stmt.where(Violation.occurred_at < hi)
    return stmt


def count_violations(session, violation_type=None, area=None, start=None, end=None):
    stmt = _filter(select(func.count(Violation.id)), violation_type, area, start, end)
    return session.scalar(stmt) or 0


def breakdown(session, group_by="type", violation_type=None, area=None, start=None, end=None):
    column = {
        "type": Violation.type,
        "area": Violation.area,
        "day": func.date(Violation.occurred_at),
        "hour": extract("hour", Violation.occurred_at),
        "severity": Violation.severity,
        "status": Violation.status,
    }[group_by]
    stmt = select(column.label("key"), func.count(Violation.id).label("count")).group_by(column)
    stmt = _filter(stmt, violation_type, area, start, end)
    stmt = stmt.order_by(column if group_by in ("day", "hour") else func.count(Violation.id).desc())
    return [{"key": str(key), "count": count} for key, count in session.execute(stmt)]


def list_violations(session, limit=20, violation_type=None, area=None, start=None, end=None):
    stmt = _filter(select(Violation), violation_type, area, start, end)
    stmt = stmt.order_by(Violation.occurred_at.desc()).limit(limit)
    return [violation_to_dict(v) for v in session.scalars(stmt)]


def violation_to_dict(v):
    return {
        "id": v.id,
        "run_id": v.run_id,
        "worker": v.track_id,
        "type": v.type,
        "label": VIOLATION_TYPES.get(v.type, v.type),
        "area": v.area,
        "zone": v.zone,
        "occurred_at": v.occurred_at.isoformat(timespec="seconds"),
        "video_time_s": v.video_time_s,
        "confidence": v.confidence,
        "snapshot": v.snapshot,
        "severity": v.severity,
        "status": v.status,
    }


def summary(session, start=None, end=None, area=None):
    lo, hi = _bounds(start, end)
    runs = select(Run).where(Run.status == "done")
    if area:
        runs = runs.where(func.lower(Run.area) == area.lower())
    if lo:
        runs = runs.where(Run.recorded_at >= lo)
    if hi:
        runs = runs.where(Run.recorded_at < hi)
    runs = list(session.scalars(runs))

    workers = sum(r.workers for r in runs)
    total = count_violations(session, area=area, start=start, end=end)
    # a worker is one track in one video
    pairs = _filter(select(Violation.run_id, Violation.track_id).distinct(), area=area, start=start, end=end)
    workers_with_violation = session.scalar(select(func.count()).select_from(pairs.subquery())) or 0

    by_type = breakdown(session, "type", area=area, start=start, end=end)
    by_area = breakdown(session, "area", area=area, start=start, end=end)
    compliance = 1 - workers_with_violation / workers if workers else None
    return {
        "period": {"start": str(to_date(start)) if start else None, "end": str(to_date(end)) if end else None},
        "videos_analyzed": len(runs),
        "hours_of_video": round(sum(r.duration_s for r in runs) / 3600, 2),
        "workers_seen": workers,
        "violations": total,
        "workers_with_violation": workers_with_violation,
        "compliance_rate": round(compliance, 3) if compliance is not None else None,
        "by_type": by_type,
        "by_area": by_area,
        "worst_area": by_area[0]["key"] if by_area else None,
        "most_common_violation": by_type[0]["key"] if by_type else None,
    }


def incident_metrics(session, start=None, end=None, area=None):
    # how the team handles the incidents, not only how many there are
    base = _filter(select(Violation), area=area, start=start, end=end, include_false=True)
    rows = list(session.scalars(base))
    total = len(rows)
    by_status = {s: sum(r.status == s for r in rows) for s in ("open", "acknowledged", "resolved", "false_positive")}
    reviewed = by_status["resolved"] + by_status["false_positive"]
    hours = [(r.resolved_at - r.occurred_at).total_seconds() / 3600 for r in rows
             if r.status == "resolved" and r.resolved_at]
    return {
        "total": total,
        "by_status": by_status,
        "open_high": sum(r.status in ("open", "acknowledged") and r.severity == "high" for r in rows),
        # share of reviewed alerts that were wrong: tells if the model can be trusted on this site
        "false_positive_rate": round(by_status["false_positive"] / reviewed, 3) if reviewed else None,
        "mean_hours_to_resolve": round(sum(hours) / len(hours), 1) if hours else None,
    }


def known_areas(session, configured=()):
    in_db = session.scalars(select(Run.area).distinct()).all()
    return sorted(set(configured) | set(in_db))
