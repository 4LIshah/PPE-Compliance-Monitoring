"""Detector-only speed on this machine: same frames, several weight files / input sizes.

    python tools/benchmark_detector.py --video samples/pexels_7448386_site_from_above.mp4 --weights models/yolo11s_v2_best.pt models/yolo11s_v2_best.onnx --imgsz 640 480
Writes a JSON next to --out (default docs/results/local_detector_benchmark.json)."""
import argparse
import json
import platform
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ppe_monitor.detector import Detector  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--weights", nargs="+", required=True)
    ap.add_argument("--imgsz", nargs="+", type=int, default=[640])
    ap.add_argument("--frames", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", default="docs/results/local_detector_benchmark.json")
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    frames = []
    while len(frames) < a.frames:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    rows = []
    for w in a.weights:
        for sz in a.imgsz:
            if w.endswith(".onnx") and sz != 640:
                continue  # exported with a fixed 640 input
            det = Detector(w, imgsz=sz, device=a.device)
            for f in frames[:a.warmup]:
                det(f, conf=0.25)
            ms = []
            for f in frames:
                t0 = time.perf_counter(); det(f, conf=0.25); ms.append(1000 * (time.perf_counter() - t0))
            ms = np.asarray(ms)
            rows.append({"weights": Path(w).name, "imgsz": sz, "frames": len(ms), "ms_mean": round(float(ms.mean()), 1),
                         "ms_p95": round(float(np.percentile(ms, 95)), 1), "fps": round(1000 / float(ms.mean()), 1)})
            print(rows[-1])
    info = {"machine": platform.processor(), "platform": platform.platform(), "video": a.video,
            "resolution": list(frames[0].shape[1::-1]), "device": a.device, "results": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
