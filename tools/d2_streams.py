"""Deliverable 2 (optional 5.6): run 1, 2 and 4 pipeline processes at the same time on the same machine.

Each stream is a separate run_video.py process on a 1080p clip (no video writing), so the numbers show what one
laptop can carry. Writes docs/results/d2/streams.json.
    python tools/d2_streams.py --weights models/yolo11s_v2_best.pt --imgsz 480
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="models/yolo11s_v2_best.pt")
    ap.add_argument("--imgsz", type=int, default=480)
    ap.add_argument("--video", default="samples/pexels_5434220_workers_walking.mp4")
    ap.add_argument("--zones", default="configs/zones_pexels_5434220.json")
    ap.add_argument("--seconds", type=float, default=12)
    ap.add_argument("--counts", type=int, nargs="+", default=[1, 2, 4])
    a = ap.parse_args()
    rows = []
    for n in a.counts:
        outs = [ROOT / "outputs" / "d2" / f"streams_{n}_{i}" for i in range(n)]
        t0 = time.perf_counter()
        procs = [subprocess.Popen([sys.executable, "run_video.py", "--video", a.video, "--weights", a.weights,
                                   "--imgsz", str(a.imgsz), "--zones", a.zones, "--out", str(o), "--no-video",
                                   "--max-seconds", str(a.seconds)], cwd=ROOT, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) for o in outs]
        sysmem_peak, cpu = 0, []
        while any(p.poll() is None for p in procs):
            cpu.append(psutil.cpu_percent(interval=0.5))
            used = 0
            for p in procs:
                try:
                    used += psutil.Process(p.pid).memory_info().rss
                except psutil.Error:
                    pass
            sysmem_peak = max(sysmem_peak, used)
        wall = time.perf_counter() - t0
        s = [json.loads((o / "run_summary.json").read_text()) for o in outs]
        rows.append({"streams": n, "fps_per_stream": [x["end_to_end_fps"] for x in s],
                     "fps_total": round(sum(x["end_to_end_fps"] for x in s), 2),
                     "detect_ms_mean": [x["latency_ms"]["detect"]["mean"] for x in s],
                     "peak_mem_per_process_mb": [x["peak_memory_mb"] for x in s],
                     # NOTE: on Windows the venv python.exe is a launcher, so this only measures the launchers;
                     # use the sum of peak_mem_per_process_mb (reported by each pipeline process) instead
                     "launcher_rss_peak_mb": round(sysmem_peak / 1e6, 1),
                     "system_cpu_percent_mean": round(sum(cpu) / max(1, len(cpu)), 1), "wall_s": round(wall, 1)})
        print(rows[-1])
    p = ROOT / "docs" / "results" / "d2" / "streams.json"
    p.write_text(json.dumps({"weights": a.weights, "imgsz": a.imgsz, "video": a.video, "seconds_per_stream": a.seconds,
                             "results": rows}, indent=1))


if __name__ == "__main__":
    main()
