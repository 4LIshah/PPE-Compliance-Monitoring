"""Makes the extra figures for the Word report (docs/report/figures_word/).

SVG plots from the Colab evaluation are rendered to PNG with headless Edge; new charts are drawn with matplotlib
from the saved result files. Run from the project root:  .venv\\Scripts\\python.exe tools\\report_word_figures.py
"""
import csv, json, subprocess, tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs" / "results"
V2 = RES / "colab_d1_v2"
OUT = ROOT / "docs" / "report" / "figures_word"
OUT.mkdir(parents=True, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 11})
CLASSES = ["person", "helmet", "no_helmet", "vest", "no_vest"]


def svg_to_png(svg: Path, png: Path, size=956):
    with tempfile.TemporaryDirectory() as td:
        html = Path(td) / "w.html"
        html.write_text(f"<html><body style='margin:0;background:#fff'><img src='{svg.as_uri()}' "
                        f"style='width:{size}px;height:{size}px;display:block'></body></html>", encoding="utf-8")
        subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--user-data-dir={td}\\prof", f"--window-size={size},{size}",
                        f"--screenshot={png}", html.as_uri()], check=True, capture_output=True, timeout=120)


def side_by_side(a: Path, b: Path, out: Path, gap=30):
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    h = max(ia.height, ib.height)
    ib = ib.resize((int(ib.width * ia.height / ib.height), ia.height)) if ib.height != ia.height else ib
    im = Image.new("RGB", (ia.width + ib.width + gap, h), "white")
    im.paste(ia, (0, 0)); im.paste(ib, (ia.width + gap, 0))
    im.save(out, quality=92)


# 1. PR curves and normalised confusion matrices (both models, split v2)
for kind, name in [("BoxPR_curve", "pr"), ("confusion_matrix_normalized", "cm")]:
    pngs = []
    for m in ("yolo11s_v2", "rtdetr_l_v2"):
        png = OUT / f"_{name}_{m}.png"
        svg_to_png(V2 / "eval" / m / f"{kind}.svg", png)
        pngs.append(png)
    side_by_side(pngs[0], pngs[1], OUT / f"w_{name}_both.jpg")
    for p in pngs: p.unlink()

# 2. Ground truth vs prediction on a validation batch (YOLO11s)
side_by_side(V2 / "eval" / "yolo11s_v2" / "val_batch0_labels.jpg", V2 / "eval" / "yolo11s_v2" / "val_batch0_pred.jpg",
             OUT / "w_valbatch_yolo.jpg")

# 3. Per-class recall at precision >= 0.85, both models
rec = {}
for m, lab in [("yolo11s_v2", "YOLO11s"), ("rtdetr_l_v2", "RT-DETR-L")]:
    mj = json.loads((V2 / "eval" / m / "metrics.json").read_text())
    rec[lab] = [mj["recall_at_precision"][c]["P>=0.85"]["recall"] for c in CLASSES]
fig, ax = plt.subplots(figsize=(7.2, 3.4))
w = 0.38
for i, (lab, vals) in enumerate(rec.items()):
    xs = [k + (i - 0.5) * w for k in range(len(CLASSES))]
    bars = ax.bar(xs, vals, w, label=lab, color=["#3b6fb6", "#e08a2c"][i])
    for x, v in zip(xs, vals):
        ax.text(x, v - 0.02, f"{v:.2f}", ha="center", va="top", fontsize=9, color="white")
ax.axhline(0.85, ls="--", lw=1, color="#a33", label="no_helmet target 0.85")
ax.axhline(0.90, ls=":", lw=1, color="#555", label="person target 0.90")
ax.set_xticks(range(len(CLASSES)), CLASSES); ax.set_ylim(0, 1.08); ax.set_ylabel("Recall at precision >= 0.85")
ax.legend(fontsize=8.5, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "w_recall_bars.png", dpi=220); plt.close(fig)

# 4. Training curves: validation mAP@0.5 and recall per epoch
def read_csv(p):
    with open(p, newline="") as f:
        rows = list(csv.DictReader(f))
    return [{k.strip(): v for k, v in r.items()} for r in rows]
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
for m, lab, col in [("yolo11s_v2", "YOLO11s", "#3b6fb6"), ("rtdetr_l_v2", "RT-DETR-L", "#e08a2c")]:
    rows = read_csv(V2 / "runs" / m / "results.csv")
    ep = [int(float(r["epoch"])) for r in rows]
    axes[0].plot(ep, [float(r["metrics/mAP50(B)"]) for r in rows], label=lab, color=col)
    axes[1].plot(ep, [float(r["metrics/recall(B)"]) for r in rows], label=lab, color=col)
for ax, t in zip(axes, ["Validation mAP@0.5", "Validation recall (all classes)"]):
    ax.set_title(t, fontsize=11); ax.set_xlabel("Epoch"); ax.grid(alpha=.3); ax.spines[["top", "right"]].set_visible(False)
axes[0].legend(frameon=False, fontsize=9)
fig.tight_layout(); fig.savefig(OUT / "w_train_curves.png", dpi=220); plt.close(fig)

# 5. Pipeline block diagram
steps = ["Video\ninput", "Detector\n(YOLO11s)", "ByteTrack\ntracking", "PPE-to-person\nassociation",
         "Smoothing +\nzone + 3 s timer", "Alert log +\nblurred snapshot"]
fig, ax = plt.subplots(figsize=(7.4, 1.6)); ax.axis("off"); ax.set_xlim(0, 6 * 1.25); ax.set_ylim(0, 1)
for i, s in enumerate(steps):
    x = i * 1.25 + 0.05
    ax.add_patch(FancyBboxPatch((x, 0.18), 1.0, 0.64, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=["#eaf1fb", "#fdf1e4"][i % 2], ec="#333", lw=1))
    ax.text(x + 0.5, 0.5, s, ha="center", va="center", fontsize=9.5)
    if i < len(steps) - 1:
        ax.annotate("", xy=(x + 1.22, 0.5), xytext=(x + 1.03, 0.5), arrowprops=dict(arrowstyle="->", lw=1.2))
fig.tight_layout(); fig.savefig(OUT / "w_pipeline.png", dpi=220); plt.close(fig)

# 6. Six local Pexels frames (pre-labelled, not yet checked)
prev = sorted((ROOT / "local_dataset" / "preview").glob("*.jpg"))
pick, seen = [], set()
for p in prev:                                   # one frame per clip, first six clips
    clip = p.name.rsplit("_t", 1)[0]
    if clip not in seen:
        seen.add(clip); pick.append(p)
    if len(pick) == 6: break
tiles = [Image.open(p).convert("RGB") for p in pick]
tw, th = 640, 360
tiles = [t.resize((tw, th)) for t in tiles]
grid = Image.new("RGB", (3 * tw + 2 * 12, 2 * th + 12), "white")
for k, t in enumerate(tiles):
    grid.paste(t, ((k % 3) * (tw + 12), (k // 3) * (th + 12)))
grid.save(OUT / "w_local_frames.jpg", quality=90)
print("figures written to", OUT)
for f in sorted(OUT.iterdir()): print(" ", f.name, f.stat().st_size // 1024, "KB")
