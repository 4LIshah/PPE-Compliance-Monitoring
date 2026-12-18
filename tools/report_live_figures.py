"""Figures from the live dashboard runs (outputs/app/<run>/) for the final report:
  fig_f_live_frames.jpg  one annotated frame from each live run (as written by the pipeline, faces blurred)
  fig_f_live_alerts.jpg  the evidence snapshots of the scaffold run, in one row

    python tools/report_live_figures.py
"""
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "outputs" / "app"
FIG = ROOT / "docs" / "report" / "figures"
TWO_ROWS = False  # one row of four fits the full page width of the report

RUNS = [("20261217_151402_pexels_12098511_workers_on_construction", 3.3, "(a) scaffold clip, t = 3.3 s"),
        ("20261217_151553_pexels_5434220_workers_walking", 8.0, "(b) corridor clip, t = 8.0 s"),
        ("20261217_151806_pexels_7448386_site_from_above", 3.0, "(c) high-view clip, t = 3.0 s")]


def frame_at(video, t):
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    cap.release()
    assert ok, video
    return f


def label(img, text):
    bar = np.full((34, img.shape[1], 3), 255, np.uint8)
    cv2.putText(bar, text, (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 2, cv2.LINE_AA)
    return np.vstack([bar, img])


def main():
    W = 800
    tiles = []
    for run, t, cap in RUNS:
        f = frame_at(APP / run / "annotated.mp4", t)
        f = cv2.resize(f, (W, int(W * f.shape[0] / f.shape[1])))
        tiles.append(label(f, cap))
    h = max(x.shape[0] for x in tiles)
    tiles = [np.vstack([x, np.full((h - x.shape[0], W, 3), 255, np.uint8)]) for x in tiles]
    gap = np.full((h, 10, 3), 255, np.uint8)
    cv2.imwrite(str(FIG / "fig_f_live_frames.jpg"), np.hstack([tiles[0], gap, tiles[1], gap, tiles[2]]),
                [cv2.IMWRITE_JPEG_QUALITY, 88])

    snaps = sorted((APP / RUNS[0][0] / "snapshots").glob("*.jpg"))
    ims = [cv2.resize(cv2.imread(str(s)), (640, 360)) for s in snaps]
    row = []
    for i, im in enumerate(ims):
        row += [im] + ([np.full((360, 8, 3), 255, np.uint8)] if i < len(ims) - 1 else [])
    out = np.hstack(row)
    out = np.vstack([out[: out.shape[0] // 2 * 2]]) if len(ims) <= 4 else out
    # two rows of two keep the burned-in caption text readable at page width
    if len(ims) == 4 and TWO_ROWS:
        sep = np.full((8, 640 * 2 + 8, 3), 255, np.uint8)
        vs = np.full((360, 8, 3), 255, np.uint8)
        out = np.vstack([np.hstack([ims[0], vs, ims[1]]), sep, np.hstack([ims[2], vs, ims[3]])])
    cv2.imwrite(str(FIG / "fig_f_live_alerts.jpg"), out, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print([s.name for s in snaps])


if __name__ == "__main__":
    main()
