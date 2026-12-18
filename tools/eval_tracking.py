"""Tracking quality: MOTA, IDF1 and identity switches of our person tracks against a hand-labelled clip.

Ground truth: label the person boxes + IDs of a clip in CVAT and export "MOT 1.1" (gt/gt.txt), or any MOTChallenge
file `frame,id,x,y,w,h,...`. Our tracks: `tracks_mot.txt` written by run_video.py for the same clip.

    pip install motmetrics          (optional; not installed yet, pin it once installed)
    python tools/eval_tracking.py --gt path/to/gt.txt --pred outputs/run/tracks_mot.txt
"""
import argparse
import json

import numpy as np


def load(path):
    rows = np.loadtxt(path, delimiter=",", ndmin=2)
    out = {}
    for r in rows:
        if len(r) > 6 and r[6] == 0:      # MOT gt: conf 0 = ignore
            continue
        out.setdefault(int(r[0]), []).append((int(r[1]), r[2:6]))
    return out


def main():
    import motmetrics as mm
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--iou", type=float, default=0.5)
    a = ap.parse_args()
    gt, pr = load(a.gt), load(a.pred)
    acc = mm.MOTAccumulator(auto_id=False)
    for f in sorted(set(gt) | set(pr)):
        g, p = gt.get(f, []), pr.get(f, [])
        d = mm.distances.iou_matrix([b for _, b in g], [b for _, b in p], max_iou=1 - a.iou)
        acc.update([i for i, _ in g], [i for i, _ in p], d, frameid=f)
    mh = mm.metrics.create()
    s = mh.compute(acc, metrics=["num_frames", "mota", "idf1", "num_switches", "precision", "recall"], name="clip")
    res = {k: (round(float(v), 4) if isinstance(v, float) else int(v)) for k, v in s.iloc[0].items()}
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
