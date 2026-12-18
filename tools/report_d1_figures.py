"""Make the figures of the Deliverable 1 technical note (docs/report/figures/) from recorded results only.

    python tools/report_d1_figures.py
"""
import csv
from pathlib import Path

import cv2
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs" / "results" / "colab_d1_v2"
OUT = ROOT / "docs" / "report" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BLUE, ORANGE, INK, INK2 = "#257de0", "#f47230", "#191919", "#666666"


def curves():
    fig, ax = plt.subplots(figsize=(6.4, 2.6), dpi=200)
    for key, name, col in [("yolo11s_v2", "YOLO11s (60 epochs)", BLUE), ("rtdetr_l_v2", "RT-DETR-L (30 epochs)", ORANGE)]:
        rows = [{k.strip(): v for k, v in r.items()} for r in csv.DictReader(open(RES / "runs" / key / "results.csv"))]
        ep = [int(float(r["epoch"])) for r in rows]
        m = [float(r["metrics/mAP50-95(B)"]) for r in rows]
        ax.plot(ep, m, color=col, lw=2)
        ax.annotate(f"{name}: {m[-1]:.3f}", (ep[-1], m[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8, color=INK)
    ax.set_xlabel("epoch", fontsize=8, color=INK2)
    ax.set_ylabel("val mAP@0.5:0.95", fontsize=8, color=INK2)
    ax.set_xlim(0, 85)
    ax.tick_params(labelsize=7, colors=INK2)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    fig.tight_layout()
    fig.savefig(OUT / "fig_curves.png")
    plt.close(fig)


def label(img, text, scale=0.9):
    cv2.rectangle(img, (0, 0), (img.shape[1], 34), (255, 255, 255), -1)
    cv2.putText(img, text, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, scale, (25, 25, 25), 2, cv2.LINE_AA)
    return img


def mosaics():
    sheet = cv2.imread(str(RES / "prep" / "label_check.jpg"))  # 4x3 tiles of 400 px; pick two without faces
    a, b = sheet[800:1200, 0:400], sheet[800:1200, 800:1200]
    gap = np.full((400, 8, 3), 255, np.uint8)
    cv2.imwrite(str(OUT / "fig_mosaics.jpg"), np.hstack([a, gap, b]), [cv2.IMWRITE_JPEG_QUALITY, 88])


def failures():
    pick = [("yolo11s_v2", "miss16_02728_YouTube_FreeStockFootage_People-we.jpg", "(a) small far people: 16 missed"),
            ("yolo11s_v2", "miss11_02693_-3766-_png_jpg.rf.81ead992d4b8047e.jpg", "(b) crowd from above: 11 missed"),
            ("yolo11s_v2", "miss1_00012_2009_000496_jpg.rf.9a2d210fe0f5ea4.jpg", "(c) cut-off person: IoU < 0.5"),
            ("yolo11s_v2", "miss1_00035_class2_131_jpg.rf.ad8314a9273471f1.jpg", "(d) head at image edge: no_helmet missed")]
    tiles = []
    for key, f, cap in pick:
        im = cv2.resize(cv2.imread(str(RES / "failures" / key / f)), (640, 640))
        tiles.append(label(im, cap))
    gap_v, gap_h = np.full((640, 10, 3), 255, np.uint8), np.full((10, 1290, 3), 255, np.uint8)
    grid = np.vstack([np.hstack([tiles[0], gap_v, tiles[1]]), gap_h, np.hstack([tiles[2], gap_v, tiles[3]])])
    cv2.imwrite(str(OUT / "fig_failures.jpg"), cv2.resize(grid, (1032, 1032)), [cv2.IMWRITE_JPEG_QUALITY, 88])


def video_frames():
    shots = [("report_7448386_blur", 100, "high view, 1280 px: real alert (worker 7, no vest)"),
             ("report_12098511_blur", 160, "scaffold, 640 px: false 'no vest' alerts (orange vests)")]
    out = []
    for d, idx, cap in shots:
        cap_ = cv2.VideoCapture(str(ROOT / "outputs" / d / "annotated.mp4"))
        cap_.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap_.read()
        cap_.release()
        if not ok:
            raise SystemExit(f"could not read frame {idx} of {d}")
        fr = cv2.resize(fr, (1280, int(fr.shape[0] * 1280 / fr.shape[1])))
        out.append(label(fr, cap, 0.8))
        cv2.imwrite(str(OUT / f"fig_video_{d.split('_')[1]}.jpg"), out[-1], [cv2.IMWRITE_JPEG_QUALITY, 86])


if __name__ == "__main__":
    curves()
    mosaics()
    failures()
    video_frames()
    print("figures written to", OUT)
