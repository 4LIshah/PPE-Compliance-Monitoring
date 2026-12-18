"""Deliverable 2: accuracy of model variants on the clean 196-photo test set (split v2), and robustness under
low light, motion blur and noise, with an optional fix applied before detection.

Test data: data/ppe5_v2/data/images/test + labels/test (exported from the Colab prepared dataset, see README).
    python tools/d2_eval.py accuracy --variants pt640=models/yolo11s_v2_best.pt@640 int8=models/yolo11s_v2_int8_openvino_model@640
    python tools/d2_eval.py robust --variant pt480=models/yolo11s_v2_best.pt@480
Writes docs/results/d2/accuracy_<name>.json and docs/results/d2/robust_<name>.json.

Metrics (same definitions as the Deliverable 1 notebook):
  mAP50, mAP50-95 and per-class recall from Ultralytics val (recall at Ultralytics' max-F1 confidence);
  recall at precision >= 0.85 per class (one pass at conf 0.01, greedy matching, IoU >= 0.5).
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "ppe5_v2" / "data"
STRESS = ROOT / "data" / "ppe5_stress"
OUT = ROOT / "docs" / "results" / "d2"
CLASSES = ["person", "helmet", "no_helmet", "vest", "no_vest"]
IOU_MATCH = 0.5


# ---------------- stress conditions (deterministic) ----------------
def low_light(img):
    # dark scene: brightness x0.3 and gamma 1.5 (shadows crushed), like an under-lit site in the evening
    x = (img.astype(np.float32) / 255.0) ** 1.5 * 0.3
    return np.clip(x * 255, 0, 255).astype(np.uint8)


def motion_blur(img):
    # horizontal motion blur, kernel length = 3% of the image width (e.g. 19 px on a 640 px image)
    k = max(3, int(round(0.03 * img.shape[1])) | 1)
    kern = np.zeros((k, k), np.float32)
    kern[k // 2, :] = 1.0 / k
    return cv2.filter2D(img, -1, kern)


def noise(img, seed=0):
    # Gaussian sensor noise, sigma 25 on the 0..255 scale
    rng = np.random.default_rng(seed)
    return np.clip(img.astype(np.float32) + rng.normal(0, 25, img.shape), 0, 255).astype(np.uint8)


CONDITIONS = {"low_light": low_light, "motion_blur": motion_blur, "noise": noise}


# ---------------- fixes (applied to the stressed image before detection) ----------------
def fix_low_light(img):
    # gamma brightening + CLAHE on the lightness channel
    x = np.clip(((img.astype(np.float32) / 255.0) ** (1 / 2.2)) * 255, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(x, cv2.COLOR_BGR2LAB)
    lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def fix_motion_blur(img):
    # unsharp mask
    return cv2.addWeighted(img, 1.8, cv2.GaussianBlur(img, (0, 0), 3), -0.8, 0)


def fix_noise(img):
    # edge-preserving denoise
    return cv2.bilateralFilter(img, 7, 50, 7)


FIXES = {"low_light": fix_low_light, "motion_blur": fix_motion_blur, "noise": fix_noise}


# ---------------- helpers ----------------
def read_labels(img_path):
    lp = Path(str(img_path).replace("\\images\\", "\\labels\\").replace("/images/", "/labels/")).with_suffix(".txt")
    out = []
    for line in (lp.read_text().splitlines() if lp.exists() else []):
        c, cx, cy, w, h = map(float, line.split())
        out.append((int(c), cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
    return out


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy; u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def make_set(name, fn):
    """Write a transformed copy of the test set (images + labels + data.yaml); returns the yaml path."""
    root = STRESS / name
    img_dir, lab_dir = root / "images" / "test", root / "labels" / "test"
    if not img_dir.exists() or len(list(img_dir.glob("*"))) < len(list((DATA / "images" / "test").glob("*"))):
        img_dir.mkdir(parents=True, exist_ok=True); lab_dir.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(sorted((DATA / "images" / "test").glob("*"))):
            im = cv2.imread(str(p))
            cv2.imwrite(str(img_dir / (p.stem + ".png")), fn(im) if fn else im)   # PNG: no extra JPEG loss
            lp = DATA / "labels" / "test" / (p.stem + ".txt")
            if lp.exists():
                shutil.copy(lp, lab_dir / lp.name)
    y = root / "data.yaml"
    y.write_text(f"path: {root.as_posix()}\ntrain: images/test\nval: images/test\ntest: images/test\n"
                 f"names: {{{', '.join(f'{i}: {c}' for i, c in enumerate(CLASSES))}}}\n")
    return y


def load(weights):
    from ultralytics import RTDETR, YOLO
    return RTDETR(weights) if "detr" in Path(weights).name.lower() else YOLO(weights, task="detect")


def recall_at_precision(model, img_dir, imgsz, targets=(0.85,)):
    imgs = sorted(Path(img_dir).glob("*"))
    scored = {c: [] for c in range(5)}; n_gt = np.zeros(5)
    for p in imgs:
        r = model.predict(str(p), imgsz=imgsz, conf=0.01, verbose=False)[0]
        h, w = r.orig_shape
        gt = [(c, x1 * w, y1 * h, x2 * w, y2 * h) for c, x1, y1, x2, y2 in read_labels(p)]
        for g in gt:
            n_gt[g[0]] += 1
        pr = sorted(zip(r.boxes.cls.cpu().numpy().astype(int), r.boxes.conf.cpu().numpy(), r.boxes.xyxy.cpu().numpy()),
                    key=lambda t: -t[1])
        used = set()
        for c, s, b in pr:
            cand = [(iou(b, g[1:]), j) for j, g in enumerate(gt) if g[0] == c and j not in used]
            bi, bj = max(cand, default=(0, -1))
            hit = bi >= IOU_MATCH
            if hit:
                used.add(bj)
            scored[c].append((float(s), hit))
    out = {}
    for i, c in enumerate(CLASSES):
        s = sorted(scored[i], key=lambda t: -t[0])
        tp = np.cumsum([h for _, h in s]); n = np.arange(1, len(s) + 1)
        prec = tp / n; rec = tp / max(n_gt[i], 1)
        for t in targets:
            ok = np.where(prec >= t)[0]
            out[c] = round(float(rec[ok[np.argmax(rec[ok])]]), 4) if len(ok) else 0.0
    return out, {c: int(n_gt[i]) for i, c in enumerate(CLASSES)}


def evaluate(weights, imgsz, yaml_path):
    m = load(weights)
    batch = 16 if str(weights).endswith(".pt") else 1
    met = m.val(data=str(yaml_path), split="test", imgsz=imgsz, batch=batch, plots=False, verbose=False,
                project=str(ROOT / "outputs" / "d2" / "val"), name="v", exist_ok=True, device="cpu")
    rec = met.box.r  # per-class recall at max-F1
    per = {CLASSES[int(c)]: round(float(rec[i]), 4) for i, c in enumerate(met.box.ap_class_index)}
    rp, ngt = recall_at_precision(m, Path(yaml_path).parent / "images" / "test", imgsz)
    return {"mAP50": round(float(met.box.map50), 4), "mAP50_95": round(float(met.box.map), 4),
            "recall_maxF1": per, "recall_at_P085": rp, "gt_boxes": ngt}


def parse_variant(s):
    name, rest = s.split("=", 1)
    w, sz = rest.rsplit("@", 1)
    return name, str(ROOT / w), int(sz)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["accuracy", "robust"])
    ap.add_argument("--variants", nargs="+", default=[])
    ap.add_argument("--variant", default=None)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    clean = make_set("clean", None)
    if a.mode == "accuracy":
        for v in a.variants:
            name, w, sz = parse_variant(v)
            r = {"variant": name, "weights": Path(w).name, "imgsz": sz, "test_images": 196, **evaluate(w, sz, clean)}
            (OUT / f"accuracy_{name}.json").write_text(json.dumps(r, indent=1))
            print(json.dumps({k: r[k] for k in ("variant", "mAP50", "mAP50_95", "recall_at_P085")}))
    else:
        name, w, sz = parse_variant(a.variant)
        res = {"variant": name, "weights": Path(w).name, "imgsz": sz,
               "conditions": {"low_light": "brightness x0.3, gamma 1.5", "motion_blur": "horizontal, 3% of width",
                              "noise": "Gaussian sigma 25"},
               "fixes": {"low_light": "gamma 1/2.2 + CLAHE", "motion_blur": "unsharp mask", "noise": "bilateral filter"},
               "results": {"clean": evaluate(w, sz, clean)}}
        print("clean", res["results"]["clean"]["recall_at_P085"])
        for cond, fn in CONDITIONS.items():
            res["results"][cond] = evaluate(w, sz, make_set(cond, fn))
            print(cond, res["results"][cond]["mAP50"], res["results"][cond]["recall_at_P085"])
            fx = FIXES[cond]
            res["results"][cond + "+fix"] = evaluate(w, sz, make_set(cond + "_fix", lambda im, f=fn, g=fx: g(f(im))))
            print(cond + "+fix", res["results"][cond + "+fix"]["mAP50"], res["results"][cond + "+fix"]["recall_at_P085"])
            (OUT / f"robust_{name}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    sys.exit(main())
