from app.vision.geometry import covered, point_in_polygon
from app.vision.rules import Detection, ViolationTracker, assess_workers

W, H = 1000, 800
PERSON = (400, 100, 500, 400)  # 100 wide, 300 tall
HELMET = (420, 85, 480, 130)
VEST = (410, 170, 490, 300)


def person(track_id=1, box=PERSON):
    return Detection("person", 0.9, box, track_id)


def test_covered():
    assert covered((0, 0, 10, 10), (0, 0, 20, 20)) == 1.0
    assert covered((0, 0, 10, 10), (5, 0, 20, 20)) == 0.5
    assert covered((0, 0, 10, 10), (50, 50, 60, 60)) == 0.0


def test_point_in_polygon():
    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert point_in_polygon((5, 5), square)
    assert not point_in_polygon((15, 5), square)


def test_worker_with_full_ppe():
    [w] = assess_workers([person(), Detection("helmet", 0.9, HELMET), Detection("vest", 0.9, VEST)], [], W, H)
    assert w.has_helmet and w.has_vest and w.zone is None


def test_worker_without_ppe():
    [w] = assess_workers([person()], [], W, H)
    assert w.has_helmet is False and w.has_vest is False


def test_helmet_of_someone_else_does_not_count():
    far_helmet = Detection("helmet", 0.9, (800, 85, 860, 130))
    [w] = assess_workers([person(), far_helmet], [], W, H)
    assert w.has_helmet is False


def test_unknown_when_head_is_cut_or_worker_too_small():
    cut = person(box=(400, 5, 500, 300))  # touches the top of the frame
    small = person(2, (100, 100, 120, 140))
    wide = person(3, (600, 300, 900, 500))  # only the torso is visible
    states = {w.track_id: w for w in assess_workers([cut, small, wide], [], W, H)}
    assert states[1].has_helmet is None
    assert states[2].has_helmet is None and states[2].has_vest is None
    assert states[3].has_helmet is None and states[3].has_vest is False


def test_danger_zone_uses_the_feet():
    zone = {"name": "Crane", "polygon": [[0.0, 0.45], [1.0, 0.45], [1.0, 1.0], [0.0, 1.0]]}
    inside = person(1, (400, 200, 500, 500))  # feet at y=500 > 0.45 * 800
    outside = person(2, (600, 50, 700, 300))
    states = {w.track_id: w for w in assess_workers([inside, outside], [zone], W, H)}
    assert states[1].zone == "Crane"
    assert states[2].zone is None


def test_tracker_needs_several_frames_and_raises_once():
    tracker = ViolationTracker(window=10, min_frames=5, ratio=0.7)
    [w] = assess_workers([person(), Detection("vest", 0.9, VEST)], [], W, H)
    events = [tracker.update([w]) for _ in range(12)]
    raised = [e for frame in events for e in frame]
    assert [e.type for e in raised] == ["no_helmet"]
    assert events[3] == []  # not before min_frames
    assert tracker.workers_seen() == 1


def test_tracker_ignores_short_flicker():
    tracker = ViolationTracker(window=10, min_frames=5, ratio=0.7)
    [ok] = assess_workers([person(), Detection("helmet", 0.9, HELMET), Detection("vest", 0.9, VEST)], [], W, H)
    [bad] = assess_workers([person(), Detection("vest", 0.9, VEST)], [], W, H)
    raised = []
    for i in range(20):
        raised += tracker.update([bad if i % 4 == 0 else ok])  # helmet missed 1 frame out of 4
    assert raised == []


def test_heads_are_pixelated_but_colors_stay():
    import numpy as np

    from app.privacy import pixelate_heads

    rng = np.random.default_rng(0)
    frame = rng.integers(0, 255, (400, 400, 3), dtype=np.uint8)
    frame[100:130, 150:250] = (0, 200, 255)  # a yellow helmet
    out = pixelate_heads(frame.copy(), [(150, 100, 250, 380)])
    head = out[100:160, 150:250]
    # random noise is gone (blocks of the same color) ...
    assert len(np.unique(head.reshape(-1, 3), axis=0)) < 120
    # ... but the helmet color is still there
    assert (np.abs(out[105:125, 160:240].astype(int) - (0, 200, 255)).sum(axis=2) < 60).mean() > 0.8
    # the rest of the image is untouched
    assert (out[200:, :] == frame[200:, :]).all()
