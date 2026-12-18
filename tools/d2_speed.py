"""Deliverable 2: detector-only speed + memory of one model variant, measured in a fresh process.

Each variant runs in its own process so peak memory is not mixed between models.
    python tools/d2_speed.py --weights models/yolo11s_v2_int8.onnx --imgsz 640 --out docs/results/d2/speed_int8.json
Frames: the first --frames frames of a 1080p sample clip (all variants see the same frames).
"""
import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ppe_monitor.detector import Detector  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--video", default="samples/pexels_5434220_workers_walking.mp4")
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    proc = psutil.Process(os.getpid())
    rss0 = proc.memory_info().rss
    cap = cv2.VideoCapture(a.video)
    frames = []
    while len(frames) < a.frames + a.warmup:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    frames_mb = sum(f.nbytes for f in frames) / 1e6
    det = Detector(a.weights, imgsz=a.imgsz)
    for f in frames[:a.warmup]:
        det(f, conf=0.25)
    cpu0, t0 = proc.cpu_times(), time.perf_counter()
    ms = []
    for f in frames[a.warmup:]:
        s = time.perf_counter(); det(f, conf=0.25); ms.append(1000 * (time.perf_counter() - s))
    wall, cpu1 = time.perf_counter() - t0, proc.cpu_times()
    ms = np.asarray(ms)
    mi = proc.memory_info()
    peak = getattr(mi, "peak_wset", mi.rss)
    r = {"weights": Path(a.weights).name, "imgsz": a.imgsz, "file_mb": round(sum(p.stat().st_size for p in ([Path(a.weights)] if Path(a.weights).is_file() else Path(a.weights).glob("*.bin"))) / 1e6, 1),
         "frames": len(ms), "ms_mean": round(float(ms.mean()), 1), "ms_p50": round(float(np.median(ms)), 1),
         "ms_p95": round(float(np.percentile(ms, 95)), 1), "fps": round(1000 / float(ms.mean()), 2),
         # peak working set minus the decoded test frames held in memory = what the model + runtime need
         "peak_mem_mb": round(peak / 1e6, 1), "peak_mem_minus_frames_mb": round(peak / 1e6 - frames_mb, 1),
         "start_mem_mb": round(rss0 / 1e6, 1),
         "cpu_percent_of_all_cores": round(100 * ((cpu1.user - cpu0.user) + (cpu1.system - cpu0.system)) / wall / psutil.cpu_count(), 1),
         "cpu": platform.processor(), "logical_cores": psutil.cpu_count(), "video": a.video,
         "resolution": list(frames[0].shape[1::-1])}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(r, indent=1))
    print(json.dumps({k: r[k] for k in ("weights", "imgsz", "ms_mean", "ms_p95", "fps", "peak_mem_minus_frames_mb", "cpu_percent_of_all_cores")}))


if __name__ == "__main__":
    main()
