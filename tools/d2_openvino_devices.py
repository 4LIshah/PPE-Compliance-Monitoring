"""Deliverable 2: raw OpenVINO inference time of the exported models on each OpenVINO device (CPU / GPU).

Times only the network (preprocessed 640x640 tensors from a 1080p clip), so device choice can be compared directly.
    python tools/d2_openvino_devices.py
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import openvino as ov

ROOT = Path(__file__).resolve().parents[1]
sys_path = ROOT / "tools"
import sys  # noqa: E402
sys.path.insert(0, str(sys_path))
from quantize_int8 import letterbox  # noqa: E402


def main():
    cap = cv2.VideoCapture(str(ROOT / "samples" / "pexels_5434220_workers_walking.mp4"))
    xs = []
    while len(xs) < 60:
        ok, f = cap.read()
        if not ok:
            break
        xs.append(np.ascontiguousarray(letterbox(f)[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0))
    core = ov.Core()
    out = {"devices": {d: core.get_property(d, "FULL_DEVICE_NAME") for d in core.available_devices}, "results": []}
    print(out["devices"])
    for name in ("yolo11s_v2_openvino_model", "yolo11s_v2_int8_openvino_model"):
        xml = ROOT / "models" / name / (name.replace("_openvino_model", "") .replace("yolo11s_v2_int8", "yolo11s_v2") + ".xml")
        if not xml.exists():
            xml = next((ROOT / "models" / name).glob("*.xml"))
        for dev in core.available_devices:
            try:
                cm = core.compile_model(str(xml), dev, {"PERFORMANCE_HINT": "LATENCY"})
            except Exception as e:  # noqa: BLE001
                out["results"].append({"model": name, "device": dev, "error": str(e)[:200]}); continue
            req = cm.create_infer_request()
            for x in xs[:10]:
                req.infer({0: x})
            ms = []
            for x in xs[10:]:
                t = time.perf_counter(); req.infer({0: x}); ms.append(1000 * (time.perf_counter() - t))
            r = {"model": name, "device": dev, "frames": len(ms), "ms_mean": round(float(np.mean(ms)), 1),
                 "ms_p95": round(float(np.percentile(ms, 95)), 1)}
            out["results"].append(r)
            print(r)
    p = ROOT / "docs" / "results" / "d2" / "openvino_devices.json"
    p.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
