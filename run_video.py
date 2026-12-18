"""Run the PPE compliance pipeline on a video file (or camera index) and write an annotated video, an alert log
and face-blurred evidence snapshots.

Example:
    python run_video.py --video samples/site.mp4 --weights models/yolo11s_v2_best.pt --zones configs/zones_pexels_7448386.json
"""
import argparse
import csv
import json
import os
import time
from pathlib import Path

import cv2

from ppe_monitor.config import Config
from ppe_monitor.detector import Detector
from ppe_monitor.pipeline import Monitor, stats
from ppe_monitor.zones import load_zones


def peak_memory_mb():
    try:
        import psutil
        p = psutil.Process(os.getpid())
        mi = p.memory_info()
        return round(getattr(mi, "peak_wset", mi.rss) / 1e6, 1)
    except Exception:
        return None


def run(video, weights, zones=None, out="outputs/run", imgsz=640, device="cpu", alert_after=3.0, max_seconds=None,
        no_video=False, blur_video=False, ppe_conf=None, browser_video=False, progress=None):
    """Run the pipeline and write its outputs to `out`; returns the run summary dict.
    `browser_video=True` also converts annotated.mp4 to annotated_h264.mp4 (H.264, plays in a browser; needs imageio-ffmpeg).
    `progress(frame_idx, n_frames, alerts)` is called every 10 frames if given."""
    a = argparse.Namespace(video=str(video), weights=str(weights), zones=zones, out=str(out), imgsz=imgsz, device=device,
                           alert_after=alert_after, max_seconds=max_seconds, no_video=no_video, blur_video=blur_video)
    summary = _run(a, ppe_conf, progress)
    if browser_video and not no_video:
        to_h264(Path(out) / "annotated.mp4", Path(out) / "annotated_h264.mp4")
    return summary


def to_h264(src, dst):
    """Re-encode an OpenCV mp4v video to H.264 so browsers can play it (OpenCV on Windows has no H.264 encoder)."""
    import subprocess
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)],
                   check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="video path or camera index")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--zones", default=None, help="zones JSON (default: whole frame is one zone)")
    ap.add_argument("--out", default="outputs/run")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--alert-after", type=float, default=3.0, help="seconds of violation inside a zone before an alert")
    ap.add_argument("--max-seconds", type=float, default=None, help="stop after this much video time")
    ap.add_argument("--no-video", action="store_true", help="do not write the annotated video")
    ap.add_argument("--blur-video", action="store_true", help="blur heads in the annotated video too")
    a = ap.parse_args()
    _run(a)


def _run(a, ppe_conf=None, progress=None):
    out = Path(a.out)
    (out / "snapshots").mkdir(parents=True, exist_ok=True)
    src = int(a.video) if a.video.isdigit() else a.video
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit(f"cannot open video {a.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cfg = Config(imgsz=a.imgsz, alert_after_s=a.alert_after)
    if ppe_conf is not None:
        cfg.ppe_conf = ppe_conf
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if a.max_seconds:
        n_frames = min(n_frames, int(a.max_seconds * fps) + 1) if n_frames else int(a.max_seconds * fps) + 1
    zones = load_zones(a.zones, W, H)
    mon = Monitor(Detector(a.weights, imgsz=a.imgsz, device=a.device), zones, fps, cfg)
    writer = None if a.no_video else cv2.VideoWriter(str(out / "annotated.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))

    alerts, decode_ms, draw_ms, frame_ms = [], [], [], []
    mot = open(out / "tracks_mot.txt", "w")   # MOTChallenge format: frame,id,x,y,w,h,conf,-1,-1,-1 (frame from 1)
    try:
        import psutil
        proc = psutil.Process(os.getpid()); cpu0 = proc.cpu_times()
    except Exception:
        proc = None
    idx, t_start = 0, time.perf_counter()
    while True:
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            break
        t1 = time.perf_counter()
        t = idx / fps
        if a.max_seconds is not None and t > a.max_seconds:
            break
        workers, new, items, heads = mon.process(frame, t, idx)
        t2 = time.perf_counter()
        for wk in workers:
            x1, y1, x2, y2 = wk["box"]
            mot.write(f"{idx + 1},{wk['id']},{x1:.1f},{y1:.1f},{x2 - x1:.1f},{y2 - y1:.1f},1,-1,-1,-1\n")
        for al in new:
            name = f"alert_{len(alerts) + 1:04d}_w{al.worker_id}_{al.zone_id}_{al.alert_t:.1f}s.jpg"
            cv2.imwrite(str(out / "snapshots" / name), mon.snapshot(frame, workers, heads, al))
            al.snapshot = f"snapshots/{name}"
            alerts.append(al)
        if writer is not None:
            writer.write(mon.draw(frame, workers, items, t, len(alerts), blur=a.blur_video, heads=heads))
        t3 = time.perf_counter()
        decode_ms.append(1000 * (t1 - t0)); draw_ms.append(1000 * (t3 - t2)); frame_ms.append(1000 * (t3 - t0))
        idx += 1
        if progress is not None and idx % 10 == 0:
            progress(idx, n_frames, len(alerts))
        if idx % 100 == 0:
            print(f"frame {idx}  t={t:.1f}s  {idx / (time.perf_counter() - t_start):.1f} fps  alerts={len(alerts)}")
    wall = time.perf_counter() - t_start
    cpu_pct = None
    if proc is not None and wall > 0:
        c1 = proc.cpu_times()
        cpu_pct = round(100 * ((c1.user - cpu0.user) + (c1.system - cpu0.system)) / wall / psutil.cpu_count(), 1)
    mot.close()
    cap.release()
    if writer is not None:
        writer.release()
    events = mon.viol.finish()

    rows = [al.as_dict() for al in alerts]
    (out / "alerts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with open(out / "alerts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["worker_id"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "missing": "+".join(r["missing"]), "box": " ".join(map(str, r["box"]))})
    video_s = idx / fps
    summary = {
        "video": str(a.video), "resolution": [W, H], "video_fps": fps, "frames": idx, "video_seconds": round(video_s, 2),
        "weights": str(a.weights), "device": a.device, "imgsz": a.imgsz, "zones": [z.id for z in zones],
        "end_to_end_fps": round(idx / wall, 2) if wall > 0 else None,
        "latency_ms": {"decode": stats(decode_ms), "detect": stats(mon.timing["detect"]),
                       "track_and_associate": stats(mon.timing["track_assoc"]), "violation_logic": stats(mon.timing["logic"]),
                       "draw_and_write": stats(draw_ms), "whole_frame": stats(frame_ms)},
        "peak_memory_mb": peak_memory_mb(),
        "cpu_percent_of_all_cores": cpu_pct,
        "alerts": len(alerts), "violation_events": len(events),
        "events_without_alert_(shorter_than_threshold)": sum(not e.alerted for e in events),
        "alerts_per_hour": round(len(alerts) / (video_s / 3600), 1) if video_s > 0 else None,
        "config": {k: v for k, v in vars(cfg).items() if k != "extra"},
    }
    (out / "run_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: summary[k] for k in ("frames", "end_to_end_fps", "alerts", "violation_events", "peak_memory_mb")}, indent=1))
    return summary


if __name__ == "__main__":
    main()
