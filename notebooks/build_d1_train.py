# Builds notebooks/d1_train_detectors.ipynb (Deliverable 1: dataset preparation + fine-tuning two detectors).
# Run: python notebooks/build_d1_train.py   (then upload / open the .ipynb in Colab, GPU runtime T4)
import json
from pathlib import Path

OUT = Path(__file__).with_name("d1_train_detectors.ipynb")
cells = []

def md(s): cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md("""
# PPE Compliance Monitoring: Deliverable 1, dataset + detector comparison

**What this notebook does**
1. Downloads the public **Construction Site Safety** dataset (Roboflow Universe Projects, CC BY 4.0; Kaggle mirror
   `snehilsanyal/construction-site-safety-image-dataset-roboflow`).
2. Maps its labels to our 5 classes: `person, helmet, no_helmet, vest, no_vest` (Mask, NO-Mask, Safety Cone,
   machinery, vehicle are dropped).
3. Checks label quality and counts every class.
4. Makes a **leak-free** split (version 2). Roboflow's *train* export is made of augmented **mosaics** (4 photos
   stitched 2x2, with black cut-out squares), so one source photo appears inside several training images under other
   names. Roboflow's *valid* and *test* exports are clean single photos that were split off **before** augmentation.
   So: **test = all Roboflow valid + test photos** (clean, never inside a training mosaic); train / val = a group split
   of the training mosaics (copies of one mosaic name + dHash near-duplicates stay together). Version 1 (a random group
   split over all images) put 385 training mosaics into test and is kept only for reference.
5. Handles class imbalance with **repeat-factor sampling** of training images (rare classes seen more often).
6. Fine-tunes two pre-trained detectors from different families: **YOLO11s** (one-stage CNN) and **RT-DETR-L**
   (transformer), same split, same image size (640).
7. Evaluates both on the held-out test split: mAP@0.5, mAP@0.5:0.95, per-class recall, FPS on the same GPU.
8. Exports ONNX, saves failure examples, writes `d1_results.json` + `d1_results.md`.

**Runtime:** GPU (T4). Colab Secret `KAGGLE_KEY`. Everything is saved to Drive `MyDrive/PPE-Compliance/`;
training cells **resume** from the last saved epoch if the session stops.
""")

md("## 1. Setup")
code('''
# COLAB-ONLY
from google.colab import drive, userdata
drive.mount("/content/drive")
!pip install -q ultralytics kaggle
''')

code('''
import os, sys, json, time, random, shutil, subprocess, tarfile, zipfile, re, math, hashlib, platform
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np, cv2, yaml, torch
import ultralytics
from ultralytics import YOLO, RTDETR

DRIVE = Path("/content/drive/MyDrive/PPE-Compliance")
WORK  = Path("/content/ppe")
RAW, DATA = WORK / "raw", WORK / "data"
for d in (DRIVE, WORK): d.mkdir(parents=True, exist_ok=True)
SPLIT_VERSION = "v2"   # v2: test = Roboflow's clean valid + test photos (see section 4); v1 kept on Drive for reference
PREP_TAR = DRIVE / "cache" / f"ppe5_dataset_{SPLIT_VERSION}.tar"
PREP_REPORT = DRIVE / "prep" / f"prep_report_{SPLIT_VERSION}.json"

KAGGLE_DS, KAGGLE_USERNAME = "snehilsanyal/construction-site-safety-image-dataset-roboflow", "YOUR_KAGGLE_USERNAME"
CLASSES = ["person", "helmet", "no_helmet", "vest", "no_vest"]
SRC_MAP = {"person": "person", "hardhat": "helmet", "no-hardhat": "no_helmet",
           "safety vest": "vest", "no-safety vest": "no_vest"}           # source names, lower-case
VAL_FRACTION = 0.15       # of the Roboflow-train mosaics
SEED = 0
DHASH_MAX_DIST = 6        # near-duplicate if 64-bit dHash differs in <= 6 bits
GIANT_GROUP = 0.02        # groups larger than 2% of all images go to train (they would distort val/test)
RFS_T = 0.30              # repeat-factor sampling threshold (LVIS, Gupta et al. 2019)
MIN_BOX = 1e-5            # boxes smaller than this (fraction of image area) are dropped as broken
IMGSZ, CONF_OP, IOU_MATCH = 640, 0.25, 0.5
MODELS = {   # run names carry the split version, so v1 runs on Drive are not overwritten
    f"yolo11s_{SPLIT_VERSION}":  dict(family="YOLO (one-stage CNN)",  weights="yolo11s.pt",  epochs=60, batch=16, patience=20),
    f"rtdetr_l_{SPLIT_VERSION}": dict(family="RT-DETR (transformer)", weights="rtdetr-l.pt", epochs=30, batch=8,  patience=15),
}
GPU = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"
if GPU == "none": print("WARNING: no GPU. Runtime -> Change runtime type -> T4 GPU (data prep alone works on CPU).")
ENV = {"python": platform.python_version(), "torch": torch.__version__, "ultralytics": ultralytics.__version__,
       "opencv": cv2.__version__, "numpy": np.__version__, "gpu": GPU}
print(json.dumps(ENV, indent=1))
''')

md("## 2. Download the dataset (skipped if the prepared copy is already on Drive)")
code('''
def untar(archive, dest):
    with tarfile.open(archive) as t:
        try: t.extractall(dest, filter="data")
        except TypeError: t.extractall(dest)

PREPARED = PREP_TAR.exists() and PREP_REPORT.exists()
if PREPARED:
    t0 = time.time(); untar(PREP_TAR, WORK); print(f"prepared dataset restored from Drive in {time.time()-t0:.0f} s")
elif not any(RAW.rglob("*.jpg")):
    RAW.mkdir(parents=True, exist_ok=True)
    token = userdata.get("KAGGLE_KEY")
    def dl(env_extra, drop=()):
        env = {k: v for k, v in os.environ.items() if k not in drop}; env.update(env_extra)
        return subprocess.run(["kaggle", "datasets", "download", "-d", KAGGLE_DS, "-p", str(RAW), "--unzip", "-q"],
                              capture_output=True, text=True, env=env)
    r = dl({"KAGGLE_USERNAME": KAGGLE_USERNAME, "KAGGLE_KEY": token})
    if r.returncode != 0:
        r = dl({"KAGGLE_API_TOKEN": token}, drop=("KAGGLE_USERNAME", "KAGGLE_KEY"))
    if r.returncode != 0: raise RuntimeError("Kaggle download failed: " + (r.stdout + r.stderr)[-800:])
    meta = subprocess.run(["kaggle", "datasets", "metadata", "-d", KAGGLE_DS, "-p", str(WORK)], capture_output=True, text=True)
    print(meta.stdout[-300:], meta.stderr[-300:])
if not PREPARED:
    print("raw files:", sum(1 for p in RAW.rglob("*") if p.is_file()))
    for p in sorted({q.parent for q in RAW.rglob("*.jpg")}): print(" ", p.relative_to(RAW), len(list(p.glob("*.jpg"))))
''')

md("""
## 3. Inventory, class mapping, label quality
Each image is matched with its YOLO label file. Exact duplicate files (same bytes) are kept once.
Quality checks: boxes outside the image (clipped), tiny / zero-size boxes (dropped), exact duplicate boxes (dropped).
""")
code('''
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
def find_names():
    for y in sorted(RAW.rglob("*.yaml")):
        try: d = yaml.safe_load(y.read_text())
        except Exception: continue
        if isinstance(d, dict) and "names" in d:
            n = d["names"]; n = [n[k] for k in sorted(n)] if isinstance(n, dict) else list(n)
            return y, n
    raise RuntimeError("no data.yaml with names found")

def label_path(img):
    parts = list(img.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] == "images":
            parts[i] = "labels"; return Path(*parts).with_suffix(".txt")
    return img.with_suffix(".txt")

def iou(a, b):   # boxes x1,y1,x2,y2
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy; u = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / u if u > 0 else 0.0

if not PREPARED:
    yaml_path, SRC_NAMES = find_names()
    print("names from", yaml_path.relative_to(RAW), "->", SRC_NAMES)
    src2dst = {i: CLASSES.index(SRC_MAP[n.strip().lower()]) for i, n in enumerate(SRC_NAMES) if n.strip().lower() in SRC_MAP}
    assert len(set(src2dst.values())) == 5, f"class mapping incomplete: {src2dst}"
    q = Counter(); src_counts = Counter(); items = []; seen = {}
    for img in sorted(p for p in RAW.rglob("*") if p.suffix.lower() in IMG_EXT):
        h = hashlib.md5(img.read_bytes()).hexdigest()
        if h in seen: q["exact_duplicate_files"] += 1; continue
        seen[h] = img
        lp = label_path(img)
        if not lp.exists(): q["images_without_label_file"] += 1; continue
        boxes = []
        for line in lp.read_text().splitlines():
            v = line.split()
            if not v: continue
            c, nums = int(float(v[0])), list(map(float, v[1:]))
            src_counts[SRC_NAMES[c] if c < len(SRC_NAMES) else str(c)] += 1
            if len(nums) > 4:      # polygon -> box
                xs, ys = nums[0::2], nums[1::2]; q["polygon_labels"] += 1
                x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            elif len(nums) == 4:
                cx, cy, w, hh = nums; x1, y1, x2, y2 = cx - w/2, cy - hh/2, cx + w/2, cy + hh/2
            else: q["malformed_lines"] += 1; continue
            if c not in src2dst: continue
            if min(x1, y1) < -1e-3 or max(x2, y2) > 1 + 1e-3: q["boxes_clipped"] += 1
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(1, x2), min(1, y2)
            if (x2 - x1) * (y2 - y1) < MIN_BOX: q["tiny_boxes_dropped"] += 1; continue
            b = (src2dst[c], x1, y1, x2, y2)
            if any(o[0] == b[0] and iou(o[1:], b[1:]) > 0.95 for o in boxes): q["duplicate_boxes_dropped"] += 1; continue
            boxes.append(b)
        if not boxes: q["images_with_no_target_class"] += 1
        items.append({"path": str(img), "orig_split": img.relative_to(RAW).parts[-3] if len(img.relative_to(RAW).parts) >= 3 else "?",
                      "boxes": boxes})
    print("images kept:", len(items)); print("quality:", dict(q)); print("source label counts:", dict(src_counts))
''')

md("""
## 4. Leak-free grouping and split
Roboflow exports name augmented copies `<original>_jpg.rf.<hash>.jpg`, so copies of one photo share a group.
Near-duplicate photos (for example frames of one video) are joined with a 64-bit dHash (union-find).
Version 2: **test = Roboflow's clean valid + test photos**; train / val = the training mosaics, split by group; the val
split is chosen among 300 random group shuffles (the one whose per-class share is closest to 15%).
""")
code('''
def orig_key(p):
    s = Path(p).stem
    s = s.split(".rf.")[0]
    return re.sub(r"_(jpg|jpeg|png)$", "", s, flags=re.I)

def dhash(p):
    g = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    g = cv2.resize(g, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return np.packbits(bits).view(">u8")[0]

class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, a):
        while s.p[a] != a: s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a
    def u(s, a, b): s.p[s.f(a)] = s.f(b)

if not PREPARED:
    n = len(items); uf = UF(n)
    by_key = defaultdict(list)
    for i, it in enumerate(items): by_key[orig_key(it["path"])].append(i)
    for idx in by_key.values():
        for j in idx[1:]: uf.u(idx[0], j)
    H = np.array([dhash(it["path"]) for it in items], dtype=np.uint64)
    near = 0
    for s in range(0, n, 1000):
        x = H[s:s+1000, None] ^ H[None, :]
        d = np.unpackbits(x.view(np.uint8).reshape(x.shape[0], n, 8), axis=2).sum(2)
        for a, b in zip(*np.nonzero(d <= DHASH_MAX_DIST)):
            if s + a < b: uf.u(int(s + a), int(b)); near += 1
    groups = defaultdict(list)
    for i in range(n): groups[uf.f(i)].append(i)
    groups = list(groups.values())
    sizes = sorted((len(g) for g in groups), reverse=True)
    print(f"{n} images -> {len(by_key)} originals -> {len(groups)} leak-free groups; near-dup pairs {near}; largest groups {sizes[:8]}")

    def cls_counts(idx):
        c = np.zeros(5)
        for i in idx:
            for b in items[i]["boxes"]: c[b[0]] += 1
        return c
    # v2: test = Roboflow's clean valid + test photos. A mosaic group that is a near-duplicate of a test photo is
    # dropped from training (it would leak the test photo).
    is_clean = lambda i: items[i]["orig_split"] in ("valid", "test")
    test = [i for i in range(n) if is_clean(i)]
    dropped = [i for g in groups if any(is_clean(i) for i in g) for i in g if not is_clean(i)]
    pool = [g for g in groups if not any(is_clean(i) for i in g)]
    n_pool = sum(len(g) for g in pool)
    total = cls_counts([i for g in pool for i in g])
    giant = [g for g in pool if len(g) > GIANT_GROUP * n_pool]
    normal = [g for g in pool if len(g) <= GIANT_GROUP * n_pool]
    best = None
    for seed in range(300):
        rng = random.Random(seed); gs = normal[:]; rng.shuffle(gs)
        sp = {"test": test, "val": [], "train": [i for g in giant for i in g]}
        for g in gs:
            if len(sp["val"]) < VAL_FRACTION * n_pool: sp["val"] += g
            else: sp["train"] += g
        dev = abs(cls_counts(sp["val"]) / total - VAL_FRACTION).max()
        if best is None or dev < best[0]: best = (dev, seed, sp)
    dev, split_seed, SPLITS = best
    print(f"test = {len(test)} clean Roboflow valid/test photos; {len(dropped)} training mosaics dropped (near-duplicates of test photos)")
    print(f"chosen val split seed {split_seed}: max per-class deviation from {VAL_FRACTION:.0%} = {dev:.3f}")
    for s in ("train", "val", "test"):
        print(f"  {s:5s} images {len(SPLITS[s]):5d}  instances", dict(zip(CLASSES, cls_counts(SPLITS[s]).astype(int).tolist())))
''')

md("""
## 5. Write the 5-class YOLO dataset + repeat-factor sampling for training
Repeat-factor sampling (Gupta et al., 2019, LVIS): for class c with image frequency f_c,
r_c = max(1, sqrt(t / f_c)); each training image is repeated r = max r_c over its classes (random rounding, fixed seed).
""")
code('''
def write_dataset():
    if DATA.exists(): shutil.rmtree(DATA)
    stats = {}
    for s, idx in SPLITS.items():
        (DATA / "images" / s).mkdir(parents=True); (DATA / "labels" / s).mkdir(parents=True)
        for i in idx:
            it = items[i]; src = Path(it["path"]); name = f"{i:05d}_{src.stem[:60]}{src.suffix.lower()}"
            shutil.copy2(src, DATA / "images" / s / name)
            lines = [f"{c} {(x1+x2)/2:.6f} {(y1+y2)/2:.6f} {x2-x1:.6f} {y2-y1:.6f}" for c, x1, y1, x2, y2 in it["boxes"]]
            (DATA / "labels" / s / (Path(name).stem + ".txt")).write_text("\\n".join(lines))
            it["file"] = f"images/{s}/{name}"; it["split"] = s
    # repeat-factor sampling for train
    tr = [items[i] for i in SPLITS["train"]]
    f = np.array([sum(any(b[0] == c for b in it["boxes"]) for it in tr) / len(tr) for c in range(5)])
    r_c = np.maximum(1.0, np.sqrt(RFS_T / np.maximum(f, 1e-9)))
    rng = np.random.default_rng(SEED); lines = []; eff = np.zeros(5)
    for it in tr:
        cs = {b[0] for b in it["boxes"]}; r = max([r_c[c] for c in cs], default=1.0)
        k = int(math.floor(r)) + int(rng.random() < r - math.floor(r))
        lines += [str(DATA / it["file"])] * k
        for b in it["boxes"]: eff[b[0]] += k
    (DATA / "train_rfs.txt").write_text("\\n".join(lines))
    (DATA / "data.yaml").write_text(yaml.safe_dump({"path": str(DATA), "train": "train_rfs.txt", "val": "images/val",
                                                    "test": "images/test", "names": {i: c for i, c in enumerate(CLASSES)}}))
    return {"image_freq_train": dict(zip(CLASSES, f.round(4).tolist())), "repeat_factor_per_class": dict(zip(CLASSES, r_c.round(3).tolist())),
            "train_images_before": len(tr), "train_images_after": len(lines),
            "train_instances_after_rfs": dict(zip(CLASSES, eff.astype(int).tolist()))}

if not PREPARED:
    rfs = write_dataset()
    def split_stats(s):
        its = [it for it in items if it.get("split") == s]; c = Counter(b[0] for it in its for b in it["boxes"])
        im = Counter(cc for it in its for cc in {b[0] for b in it["boxes"]})
        return {"images": len(its), "instances": {CLASSES[k]: c[k] for k in range(5)}, "images_with_class": {CLASSES[k]: im[k] for k in range(5)}}
    REPORT = {"dataset": KAGGLE_DS, "licence": "CC BY 4.0 (Roboflow Universe Projects, Construction Site Safety)",
              "source_names": SRC_NAMES, "mapping": SRC_MAP, "quality": dict(q), "source_label_counts": dict(src_counts),
              "images": len(items), "originals": len(by_key), "groups": len(groups), "largest_groups": sizes[:10],
              "near_duplicate_pairs": near, "split_version": SPLIT_VERSION, "split_seed": split_seed,
              "val_max_class_deviation": round(float(dev), 4), "train_mosaics_dropped_as_near_duplicates_of_test": len(dropped),
              "test_definition": "Roboflow export valid + test images (clean photos, split before augmentation); "
                                 "train/val = Roboflow train export (mosaic + cutout augmented), group split",
              "splits": {s: split_stats(s) for s in ("train", "val", "test")},
              "original_roboflow_split_per_split": {s: dict(Counter(it["orig_split"] for it in items if it.get("split") == s))
                                                    for s in ("train", "val", "test")},
              "rfs": rfs, "env": ENV}
    PREP_REPORT.parent.mkdir(parents=True, exist_ok=True); PREP_REPORT.write_text(json.dumps(REPORT, indent=1))
    (DRIVE / "prep" / f"split_files_{SPLIT_VERSION}.json").write_text(json.dumps({it["file"]: it["path"].replace(str(RAW) + "/", "") for it in items if "file" in it}, indent=0))
    PREP_TAR.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(PREP_TAR, "w") as t: t.add(DATA, arcname="data")
    print("prepared dataset cached on Drive:", PREP_TAR, f"{PREP_TAR.stat().st_size/1e6:.0f} MB")
REPORT = json.loads(PREP_REPORT.read_text())
# data.yaml paths must point at this session's copy
d = yaml.safe_load((DATA / "data.yaml").read_text()); d["path"] = str(DATA); (DATA / "data.yaml").write_text(yaml.safe_dump(d))
print(json.dumps({k: REPORT[k] for k in ("images", "groups", "quality", "splits", "rfs")}, indent=1))
''')

md("Label check: 12 random training images with their 5-class boxes (saved to Drive `prep/label_check.jpg`).")
code('''
COLORS = {0: (255, 255, 255), 1: (0, 200, 0), 2: (0, 0, 255), 3: (0, 200, 255), 4: (255, 0, 255)}
def draw(img, boxes, color=None, thick=2, xyxy_norm=True):
    h, w = img.shape[:2]
    for b in boxes:
        c, x1, y1, x2, y2 = b[:5]
        if xyxy_norm: x1, x2, y1, y2 = x1 * w, x2 * w, y1 * h, y2 * h
        col = color or COLORS[int(c)]
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), col, thick)
        cv2.putText(img, CLASSES[int(c)], (int(x1), max(10, int(y1) - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1)
    return img

def read_labels(img_path):
    lp = Path(str(img_path).replace("/images/", "/labels/")).with_suffix(".txt"); out = []
    for line in (lp.read_text().splitlines() if lp.exists() else []):
        c, cx, cy, w, h = map(float, line.split()); out.append((int(c), cx - w/2, cy - h/2, cx + w/2, cy + h/2))
    return out

rng = random.Random(1); tiles = []
for p in rng.sample(sorted((DATA / "images" / "train").glob("*")), 12):
    im = cv2.imread(str(p)); im = draw(im, read_labels(p)); tiles.append(cv2.resize(im, (400, 400)))
sheet = np.vstack([np.hstack(tiles[i:i+4]) for i in range(0, 12, 4)])
cv2.imwrite(str(DRIVE / "prep" / "label_check.jpg"), sheet)
import matplotlib.pyplot as plt
plt.figure(figsize=(16, 12)); plt.imshow(sheet[:, :, ::-1]); plt.axis("off"); plt.show()
''')

md("""
## 6. Fine-tune the two detectors (one cell each, resumable)
Weights start from the public COCO-pretrained checkpoints downloaded by Ultralytics. Runs are written to Drive
`runs/<model>/`; if the session stops, run the cell again and it resumes from `last.pt`.
""")
code('''
def run_dir(key): return DRIVE / "runs" / key
def model_cls(key): return RTDETR if key.startswith("rtdetr") else YOLO

def train(key):
    cfg, d = MODELS[key], run_dir(key)
    best, last, done = d / "weights" / "best.pt", d / "weights" / "last.pt", d / "DONE.json"
    if done.exists(): print(key, "already trained:", done.read_text()); return best
    t0 = time.time()
    if last.exists():
        print("resuming", key, "from", last)
        try: model_cls(key)(str(last)).train(resume=True)
        except AssertionError as e: print("resume says:", e)   # finished but not marked
    else:
        model_cls(key)(cfg["weights"]).train(
            data=str(DATA / "data.yaml"), imgsz=IMGSZ, epochs=cfg["epochs"], batch=cfg["batch"], patience=cfg["patience"],
            project=str(DRIVE / "runs"), name=key, exist_ok=True, seed=SEED, deterministic=False, workers=2, plots=True)
    prev = json.loads((d / "train_time.json").read_text())["seconds"] if (d / "train_time.json").exists() else 0
    (d / "train_time.json").write_text(json.dumps({"seconds": prev + time.time() - t0}))
    done.write_text(json.dumps({"finished": time.strftime("%Y-%m-%d %H:%M"), "train_seconds_this_session": round(time.time() - t0)}))
    return best
''')
code('best_yolo = train(f"yolo11s_{SPLIT_VERSION}")')
code('best_detr = train(f"rtdetr_l_{SPLIT_VERSION}")')

md("""
## 7. Test-set evaluation (held-out split), recall at the operating threshold, FPS
* mAP@0.5, mAP@0.5:0.95 and per-class P/R from Ultralytics `val` on the **test** split (P/R at the max-F1 confidence).
* Our own per-class recall / precision at the operating confidence `CONF_OP` = 0.25, IoU >= 0.5 (greedy matching).
* FPS: same T4 GPU, batch 1, 640 px, 200 test images already in memory, after 20 warm-up runs, fp32 and fp16;
  timing = full `predict` call (pre-processing + model + NMS / post-processing).
""")
code('''
TEST_IMGS = sorted((DATA / "images" / "test").glob("*"))

def match_counts(model, conf=CONF_OP):
    tp, fn, fp = np.zeros(5), np.zeros(5), np.zeros(5); misses = []
    for k in range(0, len(TEST_IMGS), 16):
        batch = TEST_IMGS[k:k+16]
        for p, r in zip(batch, model.predict([str(x) for x in batch], imgsz=IMGSZ, conf=conf, verbose=False)):
            h, w = r.orig_shape
            gt = [(c, x1 * w, y1 * h, x2 * w, y2 * h) for c, x1, y1, x2, y2 in read_labels(p)]
            pr = sorted(zip(r.boxes.cls.cpu().numpy().astype(int), r.boxes.conf.cpu().numpy(), r.boxes.xyxy.cpu().numpy()), key=lambda t: -t[1])
            used = set(); n_miss = 0
            for c, s, b in pr:
                cand = [(iou(b, g[1:]), j) for j, g in enumerate(gt) if g[0] == c and j not in used]
                bi, bj = max(cand, default=(0, -1))
                if bi >= IOU_MATCH: tp[c] += 1; used.add(bj)
                else: fp[c] += 1
            for j, g in enumerate(gt):
                if j not in used:
                    fn[g[0]] += 1
                    if g[0] in (0, 2): n_miss += 1
            if n_miss: misses.append((n_miss, p, gt, pr))
    rec = tp / np.maximum(tp + fn, 1); prec = tp / np.maximum(tp + fp, 1)
    return {c: {"recall": round(float(rec[i]), 4), "precision": round(float(prec[i]), 4), "tp": int(tp[i]), "fn": int(fn[i]), "fp": int(fp[i]),
                "gt": int(tp[i] + fn[i])} for i, c in enumerate(CLASSES)}, misses

def recall_at_precision(model, targets=(0.80, 0.85, 0.90)):
    # Fair comparison across models: per class, the best recall reached while precision stays >= target
    # (one prediction pass at conf 0.01, greedy matching in score order, IoU >= IOU_MATCH).
    scored = {c: [] for c in range(5)}; n_gt = np.zeros(5)
    for k in range(0, len(TEST_IMGS), 16):
        batch = TEST_IMGS[k:k+16]
        for p, r in zip(batch, model.predict([str(x) for x in batch], imgsz=IMGSZ, conf=0.01, verbose=False)):
            h, w = r.orig_shape
            gt = [(c, x1 * w, y1 * h, x2 * w, y2 * h) for c, x1, y1, x2, y2 in read_labels(p)]
            for g in gt: n_gt[g[0]] += 1
            pr = sorted(zip(r.boxes.cls.cpu().numpy().astype(int), r.boxes.conf.cpu().numpy(), r.boxes.xyxy.cpu().numpy()), key=lambda t: -t[1])
            used = set()
            for c, s, b in pr:
                cand = [(iou(b, g[1:]), j) for j, g in enumerate(gt) if g[0] == c and j not in used]
                bi, bj = max(cand, default=(0, -1))
                hit = bi >= IOU_MATCH
                if hit: used.add(bj)
                scored[c].append((float(s), hit))
    out = {}
    for i, c in enumerate(CLASSES):
        s = sorted(scored[i], key=lambda t: -t[0])
        tp = np.cumsum([h for _, h in s]); n = np.arange(1, len(s) + 1)
        prec = tp / n; rec = tp / max(n_gt[i], 1)
        out[c] = {}
        for t in targets:
            ok = np.where(prec >= t)[0]
            j = ok[np.argmax(rec[ok])] if len(ok) else None
            out[c][f"P>={t:.2f}"] = ({"recall": round(float(rec[j]), 4), "conf": round(s[j][0], 4)} if j is not None
                                     else {"recall": 0.0, "conf": None})
    return out

def fps(model, half):
    imgs = [cv2.imread(str(p)) for p in TEST_IMGS[:200]]
    for im in imgs[:20]: model.predict(im, imgsz=IMGSZ, conf=CONF_OP, half=half, verbose=False)
    torch.cuda.synchronize(); t0 = time.perf_counter(); sp = []
    for im in imgs:
        r = model.predict(im, imgsz=IMGSZ, conf=CONF_OP, half=half, verbose=False)[0]; sp.append(r.speed)
    torch.cuda.synchronize(); dt = time.perf_counter() - t0
    return {"fps": round(len(imgs) / dt, 1), "ms_per_image": round(1000 * dt / len(imgs), 2),
            "ultralytics_speed_ms": {k: round(float(np.mean([s[k] for s in sp])), 2) for k in sp[0]}}

def evaluate(key):
    best = run_dir(key) / "weights" / "best.pt"; m = model_cls(key)(str(best))
    met = m.val(data=str(DATA / "data.yaml"), split="test", imgsz=IMGSZ, batch=16, plots=True,
                project=str(DRIVE / "eval"), name=key, exist_ok=True, verbose=False)
    per = {}
    for i, c in enumerate(met.box.ap_class_index):
        p, r, ap50, ap = met.box.class_result(i)
        per[met.names[int(c)]] = {"P": round(float(p), 4), "R": round(float(r), 4), "AP50": round(float(ap50), 4), "AP50_95": round(float(ap), 4)}
    op, misses = match_counts(m)
    res = {"model": key, "family": MODELS[key]["family"], "pretrained": MODELS[key]["weights"],
           "params_M": round(sum(p.numel() for p in m.model.parameters()) / 1e6, 2),
           "epochs_run": int(len((run_dir(key) / "results.csv").read_text().strip().splitlines()) - 1),
           "train_hours": round(json.loads((run_dir(key) / "train_time.json").read_text())["seconds"] / 3600, 2) if (run_dir(key) / "train_time.json").exists() else None,
           "test_mAP50": round(float(met.box.map50), 4), "test_mAP50_95": round(float(met.box.map), 4),
           "per_class_ultralytics": per, f"per_class_at_conf_{CONF_OP}": op, "recall_at_precision": recall_at_precision(m),
           "fps_fp32": fps(m, False), "fps_fp16": fps(m, True), "gpu": GPU}
    (DRIVE / "eval" / key).mkdir(parents=True, exist_ok=True)
    (DRIVE / "eval" / key / "metrics.json").write_text(json.dumps(res, indent=1))
    return res, misses, m

RESULTS, MISSES, LOADED = {}, {}, {}
for key in MODELS:
    if (run_dir(key) / "DONE.json").exists():
        RESULTS[key], MISSES[key], LOADED[key] = evaluate(key)
        print(key, json.dumps({k: RESULTS[key][k] for k in ("test_mAP50", "test_mAP50_95", "fps_fp32", "fps_fp16")}))
    else: print(key, "not trained yet")
''')

md("## 8. Comparison table + choice of detector")
code('''
def table(results):
    head = ("| Model | Family | Params (M) | mAP@0.5 | mAP@0.5:0.95 | " + " | ".join(f"R {c}" for c in CLASSES) +
            f" | R no_helmet @conf {CONF_OP} | R person @conf {CONF_OP} | R no_helmet @P>=0.85 | R person @P>=0.85 | FPS fp32 | FPS fp16 |")
    rows = [head, "|" + "---|" * (head.count("|") - 1)]
    for k, r in results.items():
        R = [f"{r['per_class_ultralytics'].get(c, {}).get('R', float('nan')):.3f}" for c in CLASSES]
        op = r[f"per_class_at_conf_{CONF_OP}"]; rp = r["recall_at_precision"]
        rows.append(f"| {k} | {r['family']} | {r['params_M']} | {r['test_mAP50']:.3f} | {r['test_mAP50_95']:.3f} | " + " | ".join(R) +
                    f" | {op['no_helmet']['recall']:.3f} | {op['person']['recall']:.3f}"
                    f" | {rp['no_helmet']['P>=0.85']['recall']:.3f} | {rp['person']['P>=0.85']['recall']:.3f}"
                    f" | {r['fps_fp32']['fps']} | {r['fps_fp16']['fps']} |")
    return "\\n".join(rows)

def choose(results):
    # compared at matched precision (>= 0.85), so a model is not favoured just because it fires more boxes at conf 0.25
    rp = lambda k, c: results[k]["recall_at_precision"][c]["P>=0.85"]["recall"]
    ok = {k: r for k, r in results.items() if rp(k, "person") >= 0.90 and rp(k, "no_helmet") >= 0.85}
    pool = ok or results
    pick = max(pool, key=lambda k: (pool[k]["fps_fp16"]["fps"] if ok else rp(k, "no_helmet")))
    why = ("meets both recall targets at precision >= 0.85 (person >= 0.90, no_helmet >= 0.85) and is the fastest on the T4" if ok
           else "no model meets both recall targets at precision >= 0.85; picked the highest no_helmet recall at that precision")
    return pick, why

if RESULTS:
    T = table(RESULTS); pick, why = choose(RESULTS)
    text = (f"# Deliverable 1: detector comparison (split {SPLIT_VERSION}, test = {REPORT['splits']['test']['images']} clean Roboflow valid/test photos)\\n\\n"
            f"GPU: {GPU}; batch 1; {IMGSZ} px. Recall 'R <class>' = Ultralytics per-class recall at its max-F1 confidence; "
            f"'@P>=0.85' = best recall while precision stays >= 0.85.\\n\\n"
            + T + f"\\n\\nSuggested choice: **{pick}** ({why}).\\n")
    (DRIVE / f"d1_results_{SPLIT_VERSION}.md").write_text(text)
    (DRIVE / f"d1_results_{SPLIT_VERSION}.json").write_text(json.dumps({"prep": REPORT, "results": RESULTS, "suggested": pick, "why": why, "env": ENV}, indent=1))
    print(text)
''')

md("## 9. Failure examples for the error analysis (missed person / no_helmet), ONNX export, downloads")
code('''
for key, misses in MISSES.items():
    out = DRIVE / "failures" / key
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    for n_miss, p, gt, pr in sorted(misses, key=lambda t: -t[0])[:30]:
        im = cv2.imread(str(p))
        im = draw(im, gt, color=(0, 255, 0), thick=2, xyxy_norm=False)                       # ground truth = green
        im = draw(im, [(c, *b) for c, s, b in pr], color=(0, 0, 255), thick=1, xyxy_norm=False)  # predictions = red
        cv2.imwrite(str(out / f"miss{n_miss}_{p.stem[:40]}.jpg"), im)
    print(key, "failure examples saved:", len(list(out.glob("*.jpg"))))

EXPORT = DRIVE / "export"; EXPORT.mkdir(exist_ok=True)
for key in RESULTS:
    try:
        f = model_cls(key)(str(run_dir(key) / "weights" / "best.pt")).export(format="onnx", imgsz=IMGSZ, simplify=True, dynamic=False)
        shutil.copy2(f, EXPORT / f"{key}_best.onnx"); print("exported", key, Path(f).stat().st_size / 1e6, "MB")
    except Exception as e: print("ONNX export failed for", key, ":", e)
    shutil.copy2(run_dir(key) / "weights" / "best.pt", EXPORT / f"{key}_best.pt")

small = DRIVE / f"d1_results_small_{SPLIT_VERSION}.zip"
with zipfile.ZipFile(small, "w", zipfile.ZIP_DEFLATED) as z:
    for f in [f"d1_results_{SPLIT_VERSION}.md", f"d1_results_{SPLIT_VERSION}.json", f"prep/prep_report_{SPLIT_VERSION}.json",
              "prep/label_check.jpg", f"prep/split_files_{SPLIT_VERSION}.json"]:
        if (DRIVE / f).exists(): z.write(DRIVE / f, f)
    for key in RESULTS:
        for f in (run_dir(key)).glob("*.png"): z.write(f, f"runs/{key}/{f.name}")
        for f in (run_dir(key)).glob("*.csv"): z.write(f, f"runs/{key}/{f.name}")
        for f in (DRIVE / "eval" / key).glob("*"): z.write(f, f"eval/{key}/{f.name}")
        for f in (DRIVE / "failures" / key).glob("*.jpg"): z.write(f, f"failures/{key}/{f.name}")
print(small, f"{small.stat().st_size/1e6:.1f} MB; weights are in Drive", EXPORT)
''')
code('''
# COLAB-ONLY: download the small results zip (weights stay on Drive: PPE-Compliance/export/)
from google.colab import files
files.download(str(DRIVE / f"d1_results_small_{SPLIT_VERSION}.zip"))
''')

nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
      "kernelspec": {"display_name": "Python 3", "name": "python3"}, "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 0}
for c in nb["cells"]:
    c["source"] = [ln + "\n" for ln in c["source"].split("\n")]
    c["source"][-1] = c["source"][-1].rstrip("\n")
OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote", OUT, len(cells), "cells")
