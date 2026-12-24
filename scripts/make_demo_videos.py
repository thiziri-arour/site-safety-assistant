# builds short demo "camera" videos from the Construction-PPE test and validation
# images (the model never trained on them). Each image gets a slow zoom/pan
# for a few seconds, so the tracker sees moving workers like on a real camera.
#
# python scripts/make_demo_videos.py --dataset "../helmet-detection/data/ppe"

import argparse
import random
import zlib
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

W, H, FPS = 960, 540, 10

# not construction scenes (cyclists, a press photo of a public figure)
SKIP = {"image1354", "image144"}


def label_counts(label_file):
    # classes: 0 helmet, 1 no_helmet, 2 vest, 3 person
    if not label_file.exists():
        return Counter()
    return Counter(int(line.split()[0]) for line in label_file.read_text().splitlines() if line.strip())


def pick_images(dataset, seed=7):
    # only construction scenes: the no_helmet class of this dataset is mostly
    # everyday photos of people (offices, sport...), so images with that label are skipped
    # and "no helmet" scenes are site photos where some workers have no helmet box.
    groups = {"no_helmet": [], "no_vest": [], "ok": []}
    for split in ("test", "val"):
        for img in sorted((dataset / "images" / split).glob("*.*")):
            c = label_counts(dataset / "labels" / split / (img.stem + ".txt"))
            if not c[3] or c[1] or img.stem in SKIP:
                continue
            if c[2] and c[0] < c[3]:
                groups["no_helmet"].append(img)
            elif c[0] and c[2] < c[3]:
                groups["no_vest"].append(img)
            elif c[0] >= c[3] and c[2] >= c[3]:
                groups["ok"].append(img)
    rnd = random.Random(seed)
    for g in groups.values():
        rnd.shuffle(g)
    return groups


def cover(img, w, h):
    # resize so the image fills w x h, then center crop
    scale = max(w / img.shape[1], h / img.shape[0])
    img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    y = (img.shape[0] - h) // 2
    x = (img.shape[1] - w) // 2
    return img[y:y + h, x:x + w]


def ken_burns(img, seconds, rnd):
    base = cover(img, int(W * 1.08), int(H * 1.08))
    frames = int(seconds * FPS)
    z0, z1 = 1.0, rnd.uniform(1.03, 1.07)
    dx, dy = rnd.uniform(-0.02, 0.02), rnd.uniform(-0.015, 0.015)
    bh, bw = base.shape[:2]
    for i in range(frames):
        t = i / max(1, frames - 1)
        z = z0 + (z1 - z0) * t
        cw, ch = bw / z, bh / z
        cx = bw / 2 + dx * bw * t
        cy = bh / 2 + dy * bh * t
        x1 = int(np.clip(cx - cw / 2, 0, bw - cw))
        y1 = int(np.clip(cy - ch / 2, 0, bh - ch))
        crop = base[y1:y1 + int(ch), x1:x1 + int(cw)]
        yield cv2.resize(crop, (W, H), interpolation=cv2.INTER_LINEAR)


def write_video(path, images, seconds, seed):
    rnd = random.Random(seed)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for img_path in images:
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        for frame in ken_burns(img, seconds, rnd):
            writer.write(frame)
    writer.release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, help="folder with images/test and labels/test")
    parser.add_argument("--out", default="data/demo")
    parser.add_argument("--seconds", type=float, default=3.0, help="per image")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    g = pick_images(Path(args.dataset))

    # each day gets a different mix, so the charts aren't flat
    nh, nv, ok = g["no_helmet"], g["no_vest"], g["ok"]
    print({k: len(v) for k, v in g.items()})
    plan = []
    for day in range(10):
        plan.append((f"north_scaffold_day{day}.mp4", nh[day::10][:3] + ok[day * 3:day * 3 + 2]))
        plan.append((f"gate2_day{day}.mp4", nv[day::10][:3] + ok[40 + day * 2:42 + day * 2]))
        plan.append((f"crane_area_day{day}.mp4", ok[80 + day * 4:84 + day * 4] + nh[(day + 5) % len(nh):][:1]))

    for name, images in plan:
        if images:
            write_video(out / name, images, args.seconds, seed=zlib.crc32(name.encode()))
            print(f"{name}: {len(images)} images")


if __name__ == "__main__":
    main()
