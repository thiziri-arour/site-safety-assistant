# how good is the "worker without helmet / vest" decision, per worker, on labeled images?
#
# ground truth: the same rule applied to the labeled boxes (a worker has a helmet when a
# labeled helmet box is on their head region, same for the vest on the torso).
# prediction: model boxes + the rule. Workers are matched by IoU >= 0.5.
#
# compared with the simple approach of trusting the model's own no_helmet class.
#
# python eval/eval_ppe_rules.py --dataset "../helmet-detection/data/ppe" --split test

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from app.config import DETECT_CONF  # noqa: E402
from app.vision.geometry import area, head_region, intersection, overlap  # noqa: E402
from app.vision.pipeline import get_model, parse_result  # noqa: E402
from app.vision.rules import Detection, assess_workers  # noqa: E402

NAMES = {0: "helmet", 1: "no_helmet", 2: "vest", 3: "person"}


def iou(a, b):
    inter = intersection(a, b)
    union = area(a) + area(b) - inter
    return inter / union if union else 0.0


def read_labels(path, w, h):
    dets = []
    if not path.exists():
        return dets
    for i, line in enumerate(path.read_text().splitlines()):
        if not line.strip():
            continue
        c, x, y, bw, bh = line.split()[:5]
        x, y, bw, bh = float(x) * w, float(y) * h, float(bw) * w, float(bh) * h
        dets.append(Detection(NAMES[int(c)], 1.0, (x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2), i))
    return dets


class Score:
    def __init__(self):
        self.tp = self.fp = self.fn = self.tn = 0

    def add(self, predicted, actual):
        if predicted and actual:
            self.tp += 1
        elif predicted:
            self.fp += 1
        elif actual:
            self.fn += 1
        else:
            self.tn += 1

    def result(self):
        p = self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0
        r = self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f1, 3),
                "positives": self.tp + self.fn, "workers": self.tp + self.fp + self.fn + self.tn}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--split", default="test")
    args = parser.parse_args()

    root = Path(args.dataset)
    model = get_model()
    scores = {"no_helmet (rule)": Score(), "no_helmet (model class)": Score(), "no_vest (rule)": Score()}

    for img_path in sorted((root / "images" / args.split).glob("*.*")):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        truth = read_labels(root / "labels" / args.split / (img_path.stem + ".txt"), w, h)
        if not any(d.label == "person" for d in truth):
            continue

        result = model.predict(img, conf=DETECT_CONF, verbose=False)[0]
        pred = parse_result(result)
        for i, d in enumerate(pred):
            d.track_id = i  # assess_workers only looks at persons with an id

        gt_workers = {wk.track_id: wk for wk in assess_workers(truth, [], w, h)}
        pred_workers = assess_workers(pred, [], w, h)
        no_helmet_boxes = [d.box for d in pred if d.label == "no_helmet"]

        for gt in gt_workers.values():
            match = max(pred_workers, key=lambda p: iou(p.box, gt.box), default=None)
            matched = match is not None and iou(match.box, gt.box) >= 0.5

            if gt.has_helmet is not None:
                actual = not gt.has_helmet
                rule = matched and match.has_helmet is False
                scores["no_helmet (rule)"].add(rule, actual)
                head = head_region(gt.box)
                cls = any(overlap(b, head) >= 0.5 for b in no_helmet_boxes)
                scores["no_helmet (model class)"].add(cls, actual)
            if gt.has_vest is not None:
                scores["no_vest (rule)"].add(matched and match.has_vest is False, not gt.has_vest)

    out = {name: s.result() for name, s in scores.items()}
    print(json.dumps(out, indent=2))
    Path("eval/ppe_rules_results.json").write_text(json.dumps({"split": args.split, **out}, indent=2))


if __name__ == "__main__":
    main()
