# runs the PPE model on a video, finds violations and saves them in the database

import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

from app.alerts import notify, severity_of
from app.areas import get_area
from app.config import DETECT_CONF, MEDIA_DIR, SNAPSHOT_DIR, WEIGHTS
from app.db import IncidentEvent, Run, SessionLocal, Violation
from app.privacy import pixelate_heads
from app.settings_store import get_settings
from app.vision.geometry import to_pixels
from app.vision.rules import VIOLATION_TYPES, Detection, ViolationTracker, assess_workers

GREEN = (60, 180, 75)
RED = (40, 40, 230)
ORANGE = (0, 140, 255)

_model = None
_lock = threading.Lock()  # one video at a time, the model isn't thread safe with persist=True


def get_model():
    global _model
    if _model is None:
        from ultralytics import YOLO

        _model = YOLO(str(WEIGHTS))
    return _model


def parse_result(result):
    boxes = result.boxes
    if boxes is None or len(boxes) == 0:
        return []
    ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
    return [
        Detection(result.names[int(c)], float(conf), tuple(float(v) for v in xyxy), tid)
        for c, conf, xyxy, tid in zip(boxes.cls.tolist(), boxes.conf.tolist(), boxes.xyxy.tolist(), ids)
    ]


def draw(frame, workers, tracker, zones):
    out = frame.copy()
    h, w = out.shape[:2]

    overlay = out.copy()
    for zone in zones:
        pts = np.array(to_pixels(zone["polygon"], w, h), dtype=np.int32)
        cv2.fillPoly(overlay, [pts], ORANGE)
        cv2.putText(out, zone["name"], tuple(pts[0] + [8, 24]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, ORANGE, 2)
    cv2.addWeighted(overlay, 0.18, out, 0.82, 0, out)

    for worker in workers:
        problems = tracker.flagged(worker.track_id)
        color = RED if problems else GREEN
        x1, y1, x2, y2 = map(int, worker.box)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        text = f"#{worker.track_id} " + (", ".join(p.replace("_", " ") for p in sorted(problems)) or "ok")
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(out, (x1, max(0, y1 - th - 8)), (x1 + tw + 6, y1), color, -1)
        cv2.putText(out, text, (x1 + 3, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return out


def save_snapshot(frame, run_id, event, frame_idx):
    folder = SNAPSHOT_DIR / str(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    img = frame.copy()
    x1, y1, x2, y2 = map(int, event.box)
    cv2.rectangle(img, (x1, y1), (x2, y2), RED, 3)
    scale = 960 / img.shape[1]
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale)
    name = f"{event.type}_{event.track_id}_{frame_idx}.jpg"
    cv2.imwrite(str(folder / name), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f"{run_id}/{name}"


def save_preview(frame, area_id):
    # one frame of the camera, used to draw danger zones in the website
    folder = SNAPSHOT_DIR / "areas"
    folder.mkdir(parents=True, exist_ok=True)
    img = frame
    scale = 960 / img.shape[1]
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale)
    cv2.imwrite(str(folder / f"{area_id}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f"areas/{area_id}.jpg"


def open_writer(path, fps, size):
    return cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)


def to_h264(path):
    # browsers can't play mp4v, re-encode with the ffmpeg binary shipped by imageio-ffmpeg
    try:
        import subprocess

        import imageio_ffmpeg
    except ImportError:
        return path
    out = path.with_name(path.stem + "_h264.mp4")
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(path),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "26", str(out)]
    if subprocess.run(cmd).returncode == 0:
        path.unlink()
        out.rename(path)
    return path


def process_video(run_id, video_path, save_video=True, send_alerts=True):
    session = SessionLocal()
    run = session.get(Run, run_id)
    video_path = Path(video_path)
    settings = get_settings(session)
    try:
        run.status = "processing"
        session.commit()
        with _lock:
            stats = _analyze(session, run, video_path, save_video, settings, send_alerts)
        run.status = "done"
        run.progress = 100
        for key, value in stats.items():
            setattr(run, key, value)
        session.commit()
    except Exception as exc:  # keep the error visible in the dashboard
        session.rollback()
        run.status = "failed"
        run.error = str(exc)
        session.commit()
        raise
    finally:
        session.close()
        if not settings["keep_raw_video"] and video_path.parent.name == "uploads" and video_path.exists():
            video_path.unlink()  # privacy: only the blurred, annotated video is kept


def _analyze(session, run, video_path, save_video, settings, send_alerts):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"cannot open video {video_path.name}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    cap.release()

    area = get_area(session, run.area)
    zones = area.danger_zones if area else []
    blur = settings["blur_faces"]
    model = get_model()
    tracker = ViolationTracker()
    writer = None
    frame_idx = 0
    start = time.perf_counter()

    results = model.track(
        source=str(video_path), conf=DETECT_CONF, tracker="bytetrack.yaml",
        stream=True, persist=True, verbose=False,
    )
    for frame_idx, result in enumerate(results, start=1):
        frame = result.orig_img
        h, w = frame.shape[:2]
        detections = parse_result(result)
        workers = assess_workers(detections, zones, w, h)
        events = tracker.update(workers)
        if blur:  # before anything is written to disk
            frame = pixelate_heads(frame.copy(), [d.box for d in detections if d.label == "person"])
        if area is not None and frame_idx == 1 and area.preview is None:
            area.preview = save_preview(frame, area.id)

        for event in events:
            video_time = frame_idx / fps
            v = Violation(
                run_id=run.id, track_id=event.track_id, type=event.type, area=run.area, zone=event.zone,
                occurred_at=run.recorded_at + timedelta(seconds=video_time), video_time_s=round(video_time, 2),
                confidence=round(event.conf, 3), snapshot=save_snapshot(frame, run.id, event, frame_idx),
                severity=severity_of(event.type), status="open",
            )
            session.add(v)
            session.flush()
            session.add(IncidentEvent(violation_id=v.id, action="created", detail="detected by the camera",
                                      created_at=v.occurred_at))
            notify(session, v, send=send_alerts)
            session.commit()  # visible right away in the live feed

        if save_video:
            if writer is None:
                writer = open_writer(MEDIA_DIR / f"run_{run.id}.mp4", fps, (w, h))
            if writer is not None:
                writer.write(draw(frame, workers, tracker, zones))

        if frame_idx % 25 == 0:
            run.progress = round(min(99.0, 100 * frame_idx / total), 1)
            session.commit()

    if writer is not None:
        writer.release()
        to_h264(MEDIA_DIR / f"run_{run.id}.mp4")
    model.predictor = None  # reset the tracker state for the next video

    elapsed = time.perf_counter() - start
    return {
        "frames": frame_idx,
        "duration_s": round(frame_idx / fps, 2),
        "processing_fps": round(frame_idx / elapsed, 2) if elapsed else 0,
        "workers": tracker.workers_seen(),
        "annotated_video": f"run_{run.id}.mp4" if writer is not None else None,
    }


def create_run(session, filename, area, recorded_at=None):
    run = Run(filename=filename, area=area, recorded_at=recorded_at or datetime.now())
    session.add(run)
    session.commit()
    return run


__all__ = ["process_video", "create_run", "VIOLATION_TYPES"]
