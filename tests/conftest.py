import os
import sys
import tempfile
from pathlib import Path

# separate data folder and database for the tests
_tmp = tempfile.mkdtemp(prefix="ssa_tests_")
os.environ["DATA_DIR"] = _tmp
os.environ["RULES_DIR"] = str(Path(__file__).resolve().parent.parent / "data" / "rules")
os.environ.pop("GROQ_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime  # noqa: E402

import pytest  # noqa: E402

from app.db import Base, Run, SessionLocal, Violation, engine  # noqa: E402


@pytest.fixture()
def session():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def seeded(session):
    # 2 videos, 3 areas worth of violations over 2 weeks
    r1 = Run(filename="a.mp4", area="Gate 2", recorded_at=datetime(2026, 12, 14, 8), status="done",
             workers=10, duration_s=60)
    r2 = Run(filename="b.mp4", area="Crane area", recorded_at=datetime(2026, 12, 21, 9), status="done",
             workers=5, duration_s=30)
    session.add_all([r1, r2])
    session.flush()

    def v(run, track, vtype, when, zone=None):
        return Violation(run_id=run.id, track_id=track, type=vtype, area=run.area, zone=zone,
                         occurred_at=when, video_time_s=1.0, confidence=0.8, snapshot=None)

    session.add_all([
        v(r1, 1, "no_helmet", datetime(2026, 12, 14, 8, 0, 5)),
        v(r1, 1, "no_vest", datetime(2026, 12, 14, 8, 0, 5)),
        v(r1, 2, "no_vest", datetime(2026, 12, 15, 8, 1)),
        v(r1, 3, "no_helmet", datetime(2026, 12, 20, 23, 59)),
        v(r2, 1, "danger_zone", datetime(2026, 12, 21, 9, 0, 3), "Under the crane load"),
        v(r2, 2, "no_helmet", datetime(2026, 12, 22, 9, 5)),
    ])
    session.commit()
    return session
