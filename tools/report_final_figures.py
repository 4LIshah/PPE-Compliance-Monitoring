"""Figures for the final report (docs/report/figures/fig_f_*.png|jpg), made from the recorded result JSONs.

    python tools/report_final_figures.py
"""
import json
import sys
from pathlib import Path

import cv2
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from d2_eval import CONDITIONS, FIXES  # noqa: E402

RES = ROOT / "docs" / "results" / "d2"
FIG = ROOT / "docs" / "report" / "figures"
INK, MUTED, GRID = "#1f2328", "#59636e", "#e3e7ec"
BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#2e9e5b"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 8, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})


def stress_examples():
    """One test photo: clean, the three stress conditions, and the fix for the weakest one."""
    img_dir = ROOT / "data" / "ppe5_v2" / "data" / "images" / "test"
    rob = json.loads((RES / "robust_deploy.json").read_text())
    weakest = min(CONDITIONS, key=lambda c: rob["results"][c]["recall_at_P085"]["no_helmet"])
    p = sorted(img_dir.glob("*"))[int(rob.get("example_index", 7))]
    im = cv2.imread(str(p))
    im = cv2.resize(im, (320, int(320 * im.shape[0] / im.shape[1])))
    tiles = [("clean", im)] + [(c.replace("_", " "), CONDITIONS[c](im)) for c in CONDITIONS]
    tiles.append((f"{weakest.replace('_', ' ')} + fix", FIXES[weakest](CONDITIONS[weakest](im))))
    fig, axs = plt.subplots(1, len(tiles), figsize=(7.2, 1.62))
    for ax, (t, x) in zip(axs, tiles):
        ax.imshow(x[:, :, ::-1]); ax.set_title(t, fontsize=7.5, color=INK, pad=3); ax.axis("off")
    # tight_layout ignores the aspect-ratio shrink of imshow axes and clips the titles: place them by hand
    fig.subplots_adjust(left=0.005, right=0.995, bottom=0.01, top=0.86, wspace=0.04)
    fig.savefig(FIG / "fig_f_stress.png", dpi=220)
    plt.close(fig)
    return weakest


def robustness_chart():
    rob = json.loads((RES / "robust_deploy.json").read_text())["results"]
    conds = ["clean", "low_light", "motion_blur", "noise"]
    cls = ["person", "no_helmet"]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 1.9), sharey=True)
    for ax, c in zip(axs, cls):
        before = [rob[k]["recall_at_P085"][c] for k in conds]
        after = [rob[k]["recall_at_P085"][c] if k == "clean" else rob[k + "+fix"]["recall_at_P085"][c] for k in conds]
        x = np.arange(len(conds))
        ax.bar(x - 0.19, before, 0.36, color=BLUE, label="stressed", edgecolor="white", linewidth=1)
        ax.bar(x[1:] + 0.19, after[1:], 0.36, color=ORANGE, label="stressed + fix", edgecolor="white", linewidth=1)
        for xi, v in zip(x, before):
            ax.text(xi - 0.19, v + 0.015, f"{v:.2f}", ha="center", fontsize=6.5, color=INK)
        for xi, v in zip(x[1:], after[1:]):
            ax.text(xi + 0.19, v + 0.015, f"{v:.2f}", ha="center", fontsize=6.5, color=INK)
        ax.set_xticks(x, [k.replace("_", " ") for k in conds])
        ax.set_title(f"{c} recall at P ≥ 0.85", fontsize=8, color=INK, loc="left")
        ax.set_ylim(0, 1.05); ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    axs[1].legend(frameon=False, fontsize=7, loc="upper right", ncol=2)
    fig.tight_layout(pad=0.4)
    fig.savefig(FIG / "fig_f_robust.png", dpi=220)
    plt.close(fig)


def optimisation_chart(rows):
    """rows: list of (label, ms_mean, no_helmet_recall). Speed vs no_helmet recall scatter, labelled directly."""
    fig, ax = plt.subplots(figsize=(3.5, 2.4))
    base = next(r for lab, ms, r in rows if lab.startswith("PT 640"))
    ax.axhline(base - 0.05, color="#999999", lw=1, ls="--", zorder=1)
    ax.text(226, base - 0.05 - 0.006, "no_helmet 5-point limit", fontsize=6.3, color="#666666", va="top", ha="right")
    # labels that would collide sit below / to the left of their point
    place = {"ORT FP32": ((-5, -11), "right"), "ORT INT8": ((-6, 3), "right"), "PT 416": ((4, 3), "left"),
             "PT 480": ((4, -9), "left")}
    for lab, ms, r in rows:
        ax.scatter(ms, r, s=36, color=BLUE, edgecolor="white", linewidth=1.5, zorder=3)
        off, ha = next((v for k, v in place.items() if lab.startswith(k)), ((4, 3), "left"))
        ax.annotate(lab, (ms, r), xytext=off, textcoords="offset points", fontsize=6.6, color=INK, ha=ha)
    ax.set_xlim(70, 228); ax.set_ylim(0.42, 0.69)
    ax.set_xlabel("detector time per 1080p frame, laptop CPU (ms)")
    ax.set_ylabel("no_helmet recall at P ≥ 0.85")
    ax.grid(True, color=GRID); ax.set_axisbelow(True)
    fig.tight_layout(pad=0.4)
    fig.savefig(FIG / "fig_f_optim.png", dpi=220)
    plt.close(fig)


if __name__ == "__main__":
    rows = json.loads((RES / "optim_rows.json").read_text())
    optimisation_chart(rows)
    robustness_chart()
    print("weakest:", stress_examples())
