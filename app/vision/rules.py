# turns raw detections into safety violations
#
# the model detects helmet, no_helmet, vest and person boxes separately.
# my helmet model is weak on the no_helmet class (recall 0.075 on the test set),
# so I don't rely on it: a worker is "without a helmet" when no helmet box is found
# on the top of their person box. Same idea for the vest on the torso.
#
# a single frame is noisy, so a violation is only raised when it holds for most
# of the last frames of that worker (tracked with ByteTrack), and only once per worker.

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field

from app.vision.geometry import foot_point, head_region, overlap, point_in_polygon, to_pixels, torso_region

VIOLATION_TYPES = {
    "no_helmet": "Worker without a helmet",
    "no_vest": "Worker without a safety vest",
    "danger_zone": "Worker inside a danger zone",
}

MIN_PERSON_HEIGHT = 60  # px, smaller people are too far to judge their PPE
MIN_HEAD_RATIO = 1.1  # person box height / width: below this the head is usually out of the box


@dataclass
class Detection:
    label: str
    conf: float
    box: tuple
    track_id: int | None = None


@dataclass
class WorkerState:
    track_id: int
    box: tuple
    conf: float
    has_helmet: bool | None  # None = can't tell on this frame
    has_vest: bool | None
    zone: str | None = None

    def flags(self):
        # True = violation on this frame, None = unknown
        return {
            "no_helmet": None if self.has_helmet is None else not self.has_helmet,
            "no_vest": None if self.has_vest is None else not self.has_vest,
            "danger_zone": self.zone is not None,
        }


@dataclass
class Event:
    track_id: int
    type: str
    box: tuple
    conf: float
    zone: str | None = None


def assess_workers(detections, danger_zones, frame_w, frame_h):
    persons = [d for d in detections if d.label == "person" and d.track_id is not None]
    helmets = [d for d in detections if d.label == "helmet"]
    vests = [d for d in detections if d.label == "vest"]
    zones = [(z["name"], to_pixels(z["polygon"], frame_w, frame_h)) for z in danger_zones]

    workers = []
    for p in persons:
        x1, y1, x2, y2 = p.box
        height, width = y2 - y1, x2 - x1
        too_small = height < MIN_PERSON_HEIGHT
        # workers cut by the left/right/bottom of the frame: part of their PPE may be hidden
        at_edge = x1 <= 0.01 * frame_w or x2 >= 0.99 * frame_w or y2 >= 0.99 * frame_h
        # the head may be outside the frame or outside the box (only the torso is visible)
        head_cut = y1 <= 0.03 * frame_h or height < MIN_HEAD_RATIO * width

        if too_small or head_cut or x1 <= 0.01 * frame_w or x2 >= 0.99 * frame_w:
            has_helmet = None
        else:
            head = head_region(p.box)
            has_helmet = any(overlap(h.box, head) >= 0.5 for h in helmets)

        if too_small or at_edge:
            has_vest = None
        else:
            torso = torso_region(p.box)
            has_vest = any(overlap(v.box, torso) >= 0.4 for v in vests)

        zone = None
        feet = foot_point(p.box)
        for name, polygon in zones:
            if point_in_polygon(feet, polygon):
                zone = name
                break

        workers.append(WorkerState(p.track_id, p.box, p.conf, has_helmet, has_vest, zone))
    return workers


@dataclass
class ViolationTracker:
    window: int = 15  # frames kept per worker
    min_frames: int = 8  # a worker must be seen this long before we judge
    ratio: float = 0.7  # share of the window that must be a violation
    history: dict = field(default_factory=lambda: defaultdict(dict))
    seen: Counter = field(default_factory=Counter)
    raised: set = field(default_factory=set)

    def update(self, workers):
        events = []
        for w in workers:
            self.seen[w.track_id] += 1
            for vtype, flag in w.flags().items():
                if flag is None:
                    continue
                values = self.history[w.track_id].setdefault(vtype, deque(maxlen=self.window))
                values.append(flag)
                key = (w.track_id, vtype)
                if key in self.raised or len(values) < self.min_frames:
                    continue
                if sum(values) / len(values) >= self.ratio:
                    self.raised.add(key)
                    events.append(Event(w.track_id, vtype, w.box, w.conf, w.zone if vtype == "danger_zone" else None))
        return events

    def workers_seen(self):
        return sum(1 for n in self.seen.values() if n >= self.min_frames)

    def flagged(self, track_id):
        return {vtype for tid, vtype in self.raised if tid == track_id}
