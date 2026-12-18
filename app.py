"""Simple web front end for the PPE compliance pipeline (Streamlit).

Start:  .\\.venv\\Scripts\\python.exe -m streamlit run app.py
Video mode: pick or upload a video -> annotated video + alert list with face-blurred snapshots + run stats.
Image mode: pick or upload a picture -> boxes for person / helmet / no_helmet / vest / no_vest.
Everything runs locally; outputs go to outputs/app/<run>/.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import streamlit as st

from ppe_monitor.config import CLASSES, HELMET, NO_HELMET, PERSON
from ppe_monitor.detector import Detector
from ppe_monitor.privacy import blur_heads
from run_video import run

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs" / "app"
MODELS = {"YOLO11s (fast, CPU default)": ROOT / "models" / "yolo11s_v2_best.pt",
          "RT-DETR-L (more accurate, slow on CPU)": ROOT / "models" / "rtdetr_l_v2_best.pt"}
COLORS = {0: (255, 255, 255), 1: (0, 200, 0), 2: (0, 0, 255), 3: (0, 200, 255), 4: (255, 0, 255)}  # BGR per class

st.set_page_config(page_title="PPE Compliance Monitor", layout="wide")
st.title("PPE Compliance Monitor")
st.caption("Detects workers, helmets and hi-vis vests, tracks each worker and raises one alert when a worker is missing "
           "PPE inside a danger zone for longer than the set time. Runs locally; faces are blurred in evidence snapshots.")

with st.sidebar:
    mode = st.radio("Mode", ["Video", "Image"], horizontal=True)
    model_name = st.selectbox("Detector", list(MODELS))
    conf = st.slider("PPE confidence threshold", 0.05, 0.90, 0.25, 0.05,
                     help="Helmet / vest boxes below this confidence are ignored.")
    imgsz = st.select_slider("Input size (px)", [480, 544, 640, 960, 1280], 544,
                             help="Larger finds small, far-away workers but is slower.")
    if mode == "Video":
        alert_after = st.number_input("Alert after (seconds in zone)", 0.5, 30.0, 3.0, 0.5)
        max_s = st.number_input("Process only the first N seconds (0 = whole video)", 0, 600, 10, 1)
        blur_video = st.checkbox("Blur faces in the output video", True)


@st.cache_resource
def get_detector(weights, size):
    return Detector(str(weights), imgsz=size)


def zone_options(video_name):
    opts = {"Whole frame (no zone file)": None}
    for p in sorted((ROOT / "configs").glob("zones_*.json")):
        opts[p.name] = str(p)
    # pick the zone file made for this sample (zones_pexels_<id>.json) when there is one
    default = next((i for i, k in enumerate(opts) if k.startswith("zones_pexels_")
                    and k[len("zones_pexels_"):-len(".json")] in video_name), 0)
    return opts, default


def video_page():
    c1, c2 = st.columns(2)
    with c1:
        src = st.radio("Video source", ["Sample video", "Upload"], horizontal=True)
        if src == "Sample video":
            samples = sorted((ROOT / "samples").glob("*.mp4"))
            path = st.selectbox("Sample", samples, format_func=lambda p: p.name)
        else:
            up = st.file_uploader("Video file", type=["mp4", "avi", "mov", "mkv", "webm"])
            path = None
            if up is not None:
                (OUT / "uploads").mkdir(parents=True, exist_ok=True)
                path = OUT / "uploads" / up.name
                path.write_bytes(up.getbuffer())
    with c2:
        opts, default = zone_options(path.name if path else "")
        zname = st.selectbox("Danger zones", list(opts), index=default,
                             help="Polygon zones in configs/ (normalised x, y). Workers count as inside when their feet are.")
        zup = st.file_uploader("...or upload a zones JSON", type=["json"])
        zones = opts[zname]
        if zup is not None:
            (OUT / "uploads").mkdir(parents=True, exist_ok=True)
            zp = OUT / "uploads" / zup.name
            zp.write_bytes(zup.getbuffer())
            zones = str(zp)

    runs = sorted((d.name for d in OUT.glob("*") if (d / "run_summary.json").exists()), reverse=True) if OUT.exists() else []
    b1, b2 = st.columns([1, 3])
    go = b1.button("Run", type="primary", disabled=path is None)
    prev = b2.selectbox("...or open a previous run", ["(none)"] + runs, label_visibility="collapsed",
                        index=1 + runs.index(st.query_params["run"]) if st.query_params.get("run") in runs else 0)
    if prev != "(none)" and not go and st.session_state.get("_prev") != prev:   # load only when the choice changes
        st.session_state["last_run"] = str(OUT / prev)
        st.session_state["last_summary"] = json.loads((OUT / prev / "run_summary.json").read_text())
    st.session_state["_prev"] = prev

    if go:
        run_dir = OUT / f"{time.strftime('%Y%m%d_%H%M%S')}_{Path(path).stem[:40]}"
        bar = st.progress(0.0, text="Starting...")

        def progress(i, n, alerts):
            bar.progress(min(1.0, i / n) if n else 0.0, text=f"Frame {i} / {n or '?'}  |  alerts so far: {alerts}")

        summary = run(path, MODELS[model_name], zones=zones, out=run_dir, imgsz=imgsz, alert_after=alert_after,
                      max_seconds=max_s or None, blur_video=blur_video, ppe_conf=conf, browser_video=True,
                      progress=progress)
        bar.progress(1.0, text="Done")
        st.session_state["last_run"] = str(run_dir)
        st.session_state["last_summary"] = summary

    if "last_run" in st.session_state:
        show_results(Path(st.session_state["last_run"]), st.session_state["last_summary"])


def show_results(run_dir, s):
    st.subheader("Results")
    m = st.columns(5)
    m[0].metric("Video processed", f"{s['video_seconds']} s", help=f"{s['frames']} frames")
    m[1].metric("Speed", f"{s['end_to_end_fps']} FPS")
    m[2].metric("Alerts", s["alerts"])
    m[3].metric("Violation events", s["violation_events"],
                help=f"{s['events_without_alert_(shorter_than_threshold)']} ended before the alert time (no alert)")
    m[4].metric("Peak memory", f"{s['peak_memory_mb']} MB")
    left, right = st.columns([3, 2])
    with left:
        vid = run_dir / "annotated_h264.mp4"
        if vid.exists():
            st.video(vid.read_bytes(), format="video/mp4")
            st.caption("Labels: track ID, H = helmet, V = vest (o = ok, m = missing, u = unknown); red = violation; "
                       "orange = danger zones.")
    with right:
        alerts = [json.loads(line) for line in (run_dir / "alerts.jsonl").read_text().splitlines() if line.strip()]
        if not alerts:
            st.info("No alerts in this run.")
        else:
            df = pd.DataFrame([{"worker": a["worker_id"], "zone": a["zone_id"], "missing": ", ".join(a["missing"]),
                                "start (s)": a["violation_start_s"], "alert (s)": a["alert_time_s"]}
                               for a in alerts])
            st.dataframe(df, hide_index=True, use_container_width=True)
            for a in alerts:
                st.image(str(run_dir / a["snapshot"]), use_container_width=True,
                         caption=f"Worker {a['worker_id']} | {a['zone_id']} | no {' + '.join(a['missing'])} | t = {a['alert_time_s']} s")
        d1, d2 = st.columns(2)
        d1.download_button("alerts.csv", (run_dir / "alerts.csv").read_bytes(), "alerts.csv")
        d2.download_button("run_summary.json", (run_dir / "run_summary.json").read_bytes(), "run_summary.json")
    st.caption(f"Saved in {run_dir.relative_to(ROOT)}")


def image_page():
    src = st.radio("Picture source", ["Local frame", "Upload"], horizontal=True)
    img = None
    if src == "Local frame":
        frames = sorted((ROOT / "local_dataset" / "images").glob("*.jpg"))
        p = st.selectbox("Frame", frames, format_func=lambda x: x.name)
        img = cv2.imread(str(p)) if p else None
    else:
        up = st.file_uploader("Picture", type=["jpg", "jpeg", "png", "bmp"])
        if up is not None:
            img = cv2.imdecode(np.frombuffer(up.getvalue(), np.uint8), cv2.IMREAD_COLOR)
    blur = st.checkbox("Blur faces", True)
    if img is None:
        return
    det = get_detector(MODELS[model_name], imgsz)
    t0 = time.perf_counter()
    xyxy, scores, cls = det(img, conf)
    ms = 1000 * (time.perf_counter() - t0)
    out = img.copy()
    if blur:
        out = blur_heads(out, [b for b, c in zip(xyxy, cls) if c == PERSON],
                         [b for b, c in zip(xyxy, cls) if c in (HELMET, NO_HELMET)])
    for b, s, c in zip(xyxy, scores, cls):
        x1, y1, x2, y2 = map(int, b)
        cv2.rectangle(out, (x1, y1), (x2, y2), COLORS[int(c)], 2)
        cv2.putText(out, f"{CLASSES[int(c)]} {s:.2f}", (x1, max(14, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLORS[int(c)], 2)
    a, b = st.columns([3, 1])
    a.image(out[:, :, ::-1], use_container_width=True)
    counts = {c: int((cls == i).sum()) for i, c in enumerate(CLASSES)}
    b.metric("Detection time", f"{ms:.0f} ms")
    b.dataframe(pd.DataFrame({"class": list(counts), "boxes": list(counts.values())}), hide_index=True)
    b.caption("White = person, green = helmet, red = no_helmet, yellow = vest, magenta = no_vest.")


if mode == "Video":
    video_page()
else:
    image_page()
