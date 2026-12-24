# privacy by default: faces are pixelated before anything is saved, and old files are deleted

from datetime import datetime, timedelta

import cv2
from sqlalchemy import select

from app.config import MEDIA_DIR, SNAPSHOT_DIR, UPLOAD_DIR
from app.db import Run, Violation


def pixelate_heads(frame, person_boxes, block=10):
    # the top of each person box is pixelated: the face can't be recognized, but the color
    # and shape of a helmet are still visible, so the evidence stays readable
    h, w = frame.shape[:2]
    for x1, y1, x2, y2 in person_boxes:
        ph = y2 - y1
        hx1, hx2 = int(max(0, x1)), int(min(w, x2))
        hy1, hy2 = int(max(0, y1 - 0.05 * ph)), int(min(h, y1 + 0.22 * ph))
        if hx2 - hx1 < 4 or hy2 - hy1 < 4:
            continue
        roi = frame[hy1:hy2, hx1:hx2]
        small = cv2.resize(roi, (max(1, (hx2 - hx1) // block), max(1, (hy2 - hy1) // block)),
                           interpolation=cv2.INTER_LINEAR)
        frame[hy1:hy2, hx1:hx2] = cv2.resize(small, (hx2 - hx1, hy2 - hy1), interpolation=cv2.INTER_NEAREST)
    return frame


def apply_retention(session, days, now=None):
    # incidents and numbers are kept, the images and videos are deleted
    limit = (now or datetime.now()) - timedelta(days=days)
    removed = 0
    old = session.scalars(select(Violation).where(Violation.occurred_at < limit, Violation.snapshot.is_not(None)))
    for v in old:
        path = SNAPSHOT_DIR / v.snapshot
        if path.exists():
            path.unlink()
        v.snapshot = None
        removed += 1
    for run in session.scalars(select(Run).where(Run.recorded_at < limit, Run.annotated_video.is_not(None))):
        path = MEDIA_DIR / run.annotated_video
        if path.exists():
            path.unlink()
        run.annotated_video = None
        removed += 1
    for upload in UPLOAD_DIR.glob("*"):
        if datetime.fromtimestamp(upload.stat().st_mtime) < limit:
            upload.unlink()
            removed += 1
    return removed
