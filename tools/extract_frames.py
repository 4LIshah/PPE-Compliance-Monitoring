"""Extract frames for the local labelled subset from video clips.

One frame every --every seconds, resized to at most --max-width px, near-duplicates (dHash distance <= 6 within a
clip) skipped, at most --per-clip frames per clip. Writes images + manifest.csv (frame -> clip, time, source URL).

    python tools/extract_frames.py --videos local_dataset/raw_videos --out local_dataset
"""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np


def dhash(img):
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten()).view(">u8")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=float, default=1.0)
    ap.add_argument("--per-clip", type=int, default=10)
    ap.add_argument("--max-width", type=int, default=1280)
    a = ap.parse_args()
    out = Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    rows = []
    for v in sorted(Path(a.videos).glob("*.mp4")):
        cap = cv2.VideoCapture(str(v))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        step = max(1, int(round(a.every * fps)))
        hashes, kept = [], 0
        for fi in range(0, n, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, img = cap.read()
            if not ok:
                break
            h = dhash(img)
            if any(bin(int(h ^ o)).count("1") <= 6 for o in hashes):
                continue
            hashes.append(h)
            if img.shape[1] > a.max_width:
                s = a.max_width / img.shape[1]
                img = cv2.resize(img, (a.max_width, int(round(img.shape[0] * s))), interpolation=cv2.INTER_AREA)
            clip = v.stem
            name = f"{clip}_t{fi / fps:05.1f}.jpg"
            cv2.imwrite(str(out / "images" / name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            pid = clip.split("_")[-1]
            rows.append({"image": name, "clip": clip, "time_s": round(fi / fps, 2), "width": img.shape[1], "height": img.shape[0],
                         "source": f"https://www.pexels.com/video/{pid}/", "licence": "Pexels licence (free to use)"})
            kept += 1
            if kept >= a.per_clip:
                break
        cap.release()
        print(f"{v.name}: {kept} frames")
    with open(out / "manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("total frames:", len(rows))


if __name__ == "__main__":
    main()
