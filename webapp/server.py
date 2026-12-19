"""Hard Hat Heroes web app: a local web server around the PPE compliance pipeline.

Start (from the project folder):
    .\\.venv\\Scripts\\python.exe -m webapp
then open http://localhost:8000 (the command opens it for you).

What it does:
  * Live monitor: runs run_video.run() on a sample or uploaded video in a background thread and streams every
    processed frame (faces blurred) plus the workers, PPE boxes, step times and new alerts to the browser
    (Server-Sent Events). The browser draws the boxes, zones and timers itself.
  * Image check: one picture through the detector, boxes returned as JSON.
  * Run history: every run is saved in outputs/app/<run>/ (annotated video, alerts, face-blurred snapshots, summary).
Everything stays on this computer; the server listens on localhost only.
"""
import asyncio
import base64
import json
import re
import threading
import time
import uuid
import zlib
from pathlib import Path

import cv2
import numpy as np
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ppe_monitor.config import CLASSES, HELMET, NO_HELMET, PERSON, Config
from ppe_monitor.detector import Detector
from ppe_monitor.privacy import blur_heads
from run_video import run

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
OUT = ROOT / "outputs" / "app"
UPLOADS = OUT / "uploads"
THUMBS = OUT / "_thumbs"
MODELS = {
    "yolo11s": {"label": "YOLO11s", "note": "fast, CPU default", "path": ROOT / "models" / "yolo11s_v2_best.pt"},
    "rtdetr": {"label": "RT-DETR-L", "note": "more accurate, slow on CPU", "path": ROOT / "models" / "rtdetr_l_v2_best.pt"},
}
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
LIVE_WIDTH = 960          # live frames are sent at most this wide (JPEG)
SAFE = re.compile(r"[^A-Za-z0-9._-]+")

JOBS = {}                 # job id -> Job
RUN_LOCK = threading.Lock()   # one video job at a time (the laptop CPU is the limit)
_DET = {}
_DET_LOCK = threading.Lock()


def safe_name(name):
    return SAFE.sub("_", Path(name).name)[:80] or "file"


def video_meta(path):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return {"fps": round(fps, 3), "frames": n, "seconds": round(n / fps, 2) if fps else None, "size": [w, h]}


def thumbnail(path, at_s=1.0, width=480):
    """First-second frame of a video as a cached JPEG (faces are not blurred: these are the public sample clips)."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    dst = THUMBS / (safe_name(path.stem) + f"_{zlib.crc32(path.name.encode()):08x}.jpg")
    if not dst.exists() or dst.stat().st_mtime < path.stat().st_mtime:
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_MSEC, at_s * 1000)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            return None
        h, w = frame.shape[:2]
        frame = cv2.resize(frame, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(dst), frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return dst


def zone_for(video_name):
    """The zone file made for a sample (configs/zones_pexels_<id>.json), else None (= whole frame)."""
    for p in sorted((ROOT / "configs").glob("zones_pexels_*.json")):
        if p.stem[len("zones_pexels_"):] in video_name:
            return p
    return None


def videos():
    out = []
    for kind, folder in (("sample", ROOT / "samples"), ("upload", UPLOADS)):
        for p in sorted(folder.glob("*")) if folder.exists() else []:
            if p.suffix.lower() in VIDEO_EXT:
                z = zone_for(p.name)
                title = re.sub(r"^pexels_\d+_", "", p.stem).replace("_", " ").strip().capitalize()
                out.append({"id": f"{kind}:{p.name}", "kind": kind, "name": p.name, "title": title,
                            "zones": z.name if z else None, **video_meta(p)})
    return out


def resolve_video(vid):
    kind, _, name = vid.partition(":")
    folder = {"sample": ROOT / "samples", "upload": UPLOADS}.get(kind)
    p = folder / Path(name).name if folder else None        # Path(..).name: no folders, so nothing outside `folder`
    if p is None or not p.is_file() or p.parent.resolve() != folder.resolve():
        raise FileNotFoundError(vid)
    return p


def detector(key, imgsz):
    with _DET_LOCK:
        if (key, imgsz) not in _DET:
            det = Detector(str(MODELS[key]["path"]), imgsz=imgsz)
            det(np.zeros((imgsz, imgsz, 3), np.uint8), 0.25)       # warm-up, so the first timed picture is a fair time
            _DET[(key, imgsz)] = det
        return _DET[(key, imgsz)]


def jpeg_b64(img, width=LIVE_WIDTH, quality=80):
    h, w = img.shape[:2]
    scale = min(1.0, width / w)
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return base64.b64encode(buf.tobytes()).decode(), scale


# ----------------------------------------------------------------------------------------------- video jobs
class Job:
    def __init__(self, video, params):
        self.id = uuid.uuid4().hex[:10]
        self.video, self.params = video, params
        self.run_name = f"{time.strftime('%Y%m%d_%H%M%S')}_{video.stem[:40]}"
        self.state = "queued"        # queued -> running -> encoding -> done / stopped / error
        self.meta = None             # frame size, fps, frame count, zones (from the first frame)
        self.frame = None            # latest live frame: {info, jpg, scale}
        self.seq = 0                 # bumps with every live frame
        self.alerts = []             # all alerts so far (dicts)
        self.summary, self.error = None, None
        self.stop = threading.Event()
        self.t_start = None
        self.cond = threading.Lock()

    def on_frame(self, info, frame, heads):
        if info["frame"] == 0:
            self.meta = {k: info[k] for k in ("size", "fps", "n_frames", "zones")}
        img = blur_heads(frame, [w["box"] for w in info["workers"]], heads, Config().head_blur_frac) \
            if self.params["blur"] else frame
        jpg, scale = jpeg_b64(img)
        with self.cond:
            self.alerts.extend(info["new_alerts"])
            self.frame = {"info": info, "jpg": jpg, "scale": scale,
                          "wall_fps": round((info["frame"] + 1) / max(1e-6, time.perf_counter() - self.t_start), 2)}
            self.seq += 1

    def work(self):
        with RUN_LOCK:
            if self.stop.is_set():
                self.state = "stopped"
                return
            self.state, self.t_start = "running", time.perf_counter()
            p = self.params
            try:
                out = OUT / self.run_name
                self.summary = run(self.video, MODELS[p["model"]]["path"], zones=p["zones"], out=out, imgsz=p["imgsz"],
                                   alert_after=p["alert_after"], max_seconds=p["max_seconds"], blur_video=p["blur"],
                                   ppe_conf=p["conf"], browser_video=False, on_frame=self.on_frame,
                                   should_stop=self.stop.is_set)
                self.state = "encoding"
                from run_video import to_h264
                to_h264(out / "annotated.mp4", out / "annotated_h264.mp4")
                (out / "webapp.json").write_text(json.dumps({"params": {**p, "zones": Path(p["zones"]).name if p["zones"] else None},
                                                             "source": self.video.name, "stopped": self.stop.is_set()}))
                self.state = "stopped" if self.stop.is_set() else "done"
            except Exception as e:     # shown in the UI
                self.error, self.state = f"{type(e).__name__}: {e}", "error"


async def api_info(request):
    acc = ROOT / "docs" / "results" / "d2" / "accuracy_pt544.json"
    e2e = ROOT / "docs" / "results" / "d2" / "e2e_pt544_run_summary.json"   # copy of outputs/d2/e2e_pt544/run_summary.json
    opt = ROOT / "docs" / "results" / "d2" / "optim_rows.json"   # [variant, detector ms per 1080p frame (mean of 2 runs), no_helmet recall]
    measured = {}
    if acc.exists():
        measured["accuracy"] = json.loads(acc.read_text())
    if opt.exists():
        measured["variants"] = [{"name": r[0], "ms": r[1], "no_helmet": r[2]} for r in json.loads(opt.read_text())]
    if e2e.exists():
        s = json.loads(e2e.read_text())
        measured["end_to_end"] = {k: s[k] for k in ("video", "resolution", "frames", "end_to_end_fps", "peak_memory_mb",
                                                     "cpu_percent_of_all_cores", "latency_ms")}
    try:
        import torch
        device = "CUDA GPU" if torch.cuda.is_available() else "CPU"
    except Exception:
        device = "CPU"
    return JSONResponse({
        "videos": videos(),
        "zones": [p.name for p in sorted((ROOT / "configs").glob("zones_*.json"))],
        "models": [{"key": k, "label": m["label"], "note": m["note"], "available": m["path"].exists()} for k, m in MODELS.items()],
        "classes": CLASSES, "device": device, "defaults": {"conf": 0.25, "imgsz": 544, "alert_after": 3.0, "max_seconds": 0},
        "frames": sorted(p.name for p in (ROOT / "local_dataset" / "images").glob("*.jpg"))[:120],
        "measured": measured,
    })


async def api_thumb(request):
    try:
        p = resolve_video(request.path_params["vid"])
    except FileNotFoundError:
        return Response(status_code=404)
    t = await asyncio.to_thread(thumbnail, p)
    return FileResponse(t) if t else Response(status_code=404)


async def api_source_video(request):
    try:
        return FileResponse(resolve_video(request.path_params["vid"]), media_type="video/mp4")
    except FileNotFoundError:
        return Response(status_code=404)


async def api_upload(request: Request):
    form = await request.form()
    f = form.get("file")
    if f is None or Path(f.filename).suffix.lower() not in VIDEO_EXT:
        return JSONResponse({"error": "Please choose a video file (mp4, avi, mov, mkv, webm)."}, status_code=400)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    dst = UPLOADS / safe_name(f.filename)
    dst.write_bytes(await f.read())
    return JSONResponse({"id": f"upload:{dst.name}", "videos": videos()})


async def api_start(request: Request):
    body = await request.json()
    try:
        video = resolve_video(body["video"])
    except (KeyError, FileNotFoundError):
        return JSONResponse({"error": "Video not found."}, status_code=400)
    model = body.get("model", "yolo11s")
    if model not in MODELS or not MODELS[model]["path"].exists():
        return JSONResponse({"error": f"Model {model} is not installed (see models/README.md)."}, status_code=400)
    zones = body.get("zones", "auto")
    if zones == "auto":
        z = zone_for(video.name)
        zones = str(z) if z else None
    elif zones:
        zp = ROOT / "configs" / safe_name(zones)
        zones = str(zp) if zp.exists() else None
    else:
        zones = None
    params = {"model": model, "zones": zones, "conf": float(body.get("conf", 0.25)), "imgsz": int(body.get("imgsz", 544)),
              "alert_after": float(body.get("alert_after", 3.0)), "max_seconds": float(body.get("max_seconds") or 0) or None,
              "blur": bool(body.get("blur", True))}
    job = Job(video, params)
    JOBS[job.id] = job
    threading.Thread(target=job.work, daemon=True, name=f"job-{job.id}").start()
    return JSONResponse({"job": job.id, "run": job.run_name, "params": {**params, "zones": Path(zones).name if zones else None}})


async def api_stop(request):
    job = JOBS.get(request.path_params["job"])
    if job:
        job.stop.set()
    return JSONResponse({"ok": bool(job)})


async def api_events(request):
    """Server-Sent Events: 'meta' once, 'frame' for the newest frame (older ones are skipped if the browser is slow),
    'alert' for every new alert, 'state' on changes, 'done' with the run summary at the end."""
    job = JOBS.get(request.path_params["job"])
    if job is None:
        return Response(status_code=404)

    async def gen():
        sent_seq, sent_alerts, sent_state, sent_meta = -1, 0, None, False
        while True:
            if await request.is_disconnected():
                return
            with job.cond:
                seq, frame, alerts, state = job.seq, job.frame, list(job.alerts), job.state
            if state != sent_state:
                yield f"event: state\ndata: {json.dumps({'state': state})}\n\n"
                sent_state = state
            if job.meta and not sent_meta:
                yield f"event: meta\ndata: {json.dumps(job.meta)}\n\n"
                sent_meta = True
            for a in alerts[sent_alerts:]:
                yield f"event: alert\ndata: {json.dumps({**a, 'snapshot_url': f'/runs/{job.run_name}/{a['snapshot']}'})}\n\n"
            sent_alerts = len(alerts)
            if seq != sent_seq and frame is not None:
                yield f"event: frame\ndata: {json.dumps(frame)}\n\n"
                sent_seq = seq
            if state in ("done", "stopped", "error"):
                payload = {"state": state, "error": job.error, "run": job.run_name, "summary": job.summary}
                yield f"event: done\ndata: {json.dumps(payload)}\n\n"
                return
            await asyncio.sleep(0.02)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ----------------------------------------------------------------------------------------------- runs + images
def run_record(d):
    s = json.loads((d / "run_summary.json").read_text())
    alerts = [json.loads(l) for l in (d / "alerts.jsonl").read_text().splitlines() if l.strip()] \
        if (d / "alerts.jsonl").exists() else []
    extra = json.loads((d / "webapp.json").read_text()) if (d / "webapp.json").exists() else {}
    for a in alerts:
        a["snapshot_url"] = f"/runs/{d.name}/{a['snapshot']}"
    vid = d / "annotated_h264.mp4"
    return {"name": d.name, "summary": s, "alerts": alerts, "extra": extra,
            "video_url": f"/runs/{d.name}/annotated_h264.mp4" if vid.exists() else None,
            "source": Path(s["video"]).name, "when": d.name[:15]}


async def api_runs(request):
    out = []
    for d in sorted(OUT.glob("2*"), reverse=True) if OUT.exists() else []:
        if (d / "run_summary.json").exists():
            try:
                r = run_record(d)
                out.append({k: r[k] for k in ("name", "source", "when", "video_url")} |
                           {"alerts": len(r["alerts"]), "fps": r["summary"]["end_to_end_fps"],
                            "seconds": r["summary"]["video_seconds"],
                            "thumb": r["alerts"][0]["snapshot_url"] if r["alerts"] else None})
            except Exception:
                continue
    return JSONResponse(out[:60])


async def api_run(request):
    d = OUT / safe_name(request.path_params["name"])
    if not (d / "run_summary.json").exists():
        return Response(status_code=404)
    return JSONResponse(run_record(d))


async def api_detect(request: Request):
    form = await request.form()
    model, imgsz = form.get("model", "yolo11s"), int(form.get("imgsz", 544))
    conf, blur = float(form.get("conf", 0.25)), form.get("blur", "1") == "1"
    if model not in MODELS or not MODELS[model]["path"].exists():
        return JSONResponse({"error": f"Model {model} is not installed."}, status_code=400)
    if form.get("file") is not None:
        f = form["file"]
        if Path(f.filename).suffix.lower() not in IMAGE_EXT:
            return JSONResponse({"error": "Please choose a picture (jpg, png, bmp, webp)."}, status_code=400)
        img = cv2.imdecode(np.frombuffer(await f.read(), np.uint8), cv2.IMREAD_COLOR)
    else:
        p = ROOT / "local_dataset" / "images" / safe_name(form.get("frame", ""))
        img = cv2.imread(str(p)) if p.exists() else None
    if img is None:
        return JSONResponse({"error": "Could not read the picture."}, status_code=400)

    def work():
        det = detector(model, imgsz)
        t0 = time.perf_counter()
        xyxy, scores, cls = det(img, conf)
        ms = 1000 * (time.perf_counter() - t0)
        shown = blur_heads(img, [b for b, c in zip(xyxy, cls) if c == PERSON],
                           [b for b, c in zip(xyxy, cls) if c in (HELMET, NO_HELMET)]) if blur else img
        jpg, scale = jpeg_b64(shown, width=1280, quality=85)
        return {"ms": round(ms, 1), "size": [img.shape[1], img.shape[0]], "scale": scale, "jpg": jpg,
                "boxes": [{"cls": int(c), "name": CLASSES[int(c)], "score": round(float(s), 3),
                           "box": [round(float(v), 1) for v in b]} for b, s, c in zip(xyxy, scores, cls)]}

    return JSONResponse(await asyncio.to_thread(work))


async def api_frame_thumb(request):
    p = ROOT / "local_dataset" / "images" / safe_name(request.path_params["name"])
    if not p.exists():
        return Response(status_code=404)
    THUMBS.mkdir(parents=True, exist_ok=True)
    dst = THUMBS / ("frame_" + p.name)
    if not dst.exists():
        img = cv2.imread(str(p))
        h, w = img.shape[:2]
        cv2.imwrite(str(dst), cv2.resize(img, (240, int(h * 240 / w)), interpolation=cv2.INTER_AREA),
                    [cv2.IMWRITE_JPEG_QUALITY, 78])
    return FileResponse(dst)


async def index(request):
    """index.html with ?v=<file time> on the CSS / JS links, so a reload always gets the newest version."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for name in ("app.css", "app.js"):
        html = html.replace(f"/static/{name}", f"/static/{name}?v={int((STATIC / name).stat().st_mtime)}")
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


OUT.mkdir(parents=True, exist_ok=True)
app = Starlette(routes=[
    Route("/", index),
    Route("/api/info", api_info),
    Route("/api/thumb/{vid:path}", api_thumb),
    Route("/api/source/{vid:path}", api_source_video),
    Route("/api/frame-thumb/{name}", api_frame_thumb),
    Route("/api/upload", api_upload, methods=["POST"]),
    Route("/api/jobs", api_start, methods=["POST"]),
    Route("/api/jobs/{job}/stop", api_stop, methods=["POST"]),
    Route("/api/jobs/{job}/events", api_events),
    Route("/api/runs", api_runs),
    Route("/api/runs/{name}", api_run),
    Route("/api/detect", api_detect, methods=["POST"]),
    Mount("/runs", StaticFiles(directory=str(OUT)), name="runs"),
    Mount("/static", StaticFiles(directory=str(STATIC)), name="static"),
])
