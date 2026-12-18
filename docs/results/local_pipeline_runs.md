# Local pipeline runs (17 Dec 2026)

Machine: laptop with an AMD Ryzen 5 7430U (CPU only, no NVIDIA GPU), Windows 11, Python 3.13.14, Ultralytics
8.4.243, PyTorch 2.15.0 (CPU).

## Re-run with the split-v2 model (current)

- Detector: YOLO11s trained on split v2 (`models/yolo11s_v2_best.pt`), default settings. Outputs are in
  `outputs/v2_<clip>_<imgsz>/`.

| Clip (Pexels id) | imgsz | End-to-end FPS | Detect mean (p95) ms | Track + assoc ms | Draw + write ms | Peak memory | Events / alerts |
|---|---|---|---|---|---|---|---|
| 12098511 scaffold deck | 640 | 6.42 | 132.8 (145.0) | 5.1 | 16.3 | 606 MB | 7 / 3 |
| 5434220 corridor | 640 | 5.55 | 122.8 (138.4) | 1.4 | 53.3 | 566 MB | 0 / 0 |
| 7448386 site from above | 640 | 5.27 | 126.4 (139.6) | 3.5 | 56.5 | 574 MB | 1 / 0 |
| 7448386 site from above | 1280 | 1.88 | 460.3 (497.5) | 6.3 | 61.0 | 767 MB | 23 / 2 |

Checked by eye on the alert snapshots:

- **Scaffold deck:** the 3 "no vest" alerts are on workers in orange mesh vests under harness straps. These are the
  same false alarms as with the v1 model; the new split did not fix this domain gap.
  - RT-DETR-L v2 on the same clip: `outputs/v2_rtdetr_12098511_640/`, `--no-video`.
    - It gives 3 alerts too, again "no vest" on workers in orange vests with harnesses (one snapshot checked:
      worker 3 at 5.1 s).
    - The more accurate model does not fix it, so the cause is the training data (few orange / harness vests),
      not the model type.
    - Speed on the laptop CPU: 1.19 FPS end to end, detect 835.8 ms mean (p95 908.5 ms), peak memory 782 MB.
      Far from real time.
- **Corridor:** no events and no alerts (correct; v1 had 1 short event).
- **Site from above, 1280 px:** 2 alerts, both look like real violations: a worker in a grey shirt with no hi-vis,
  and a shirtless worker. v1 gave 4 alerts there, one of them doubtful. Most of the 23 events stayed shorter than
  3 s, so the timer and smoothing kept flickering detections from becoming alerts.
- **Speed:** unchanged. It is the same architecture, so the speed table below still applies.

## First runs (v1 model, leaky split; kept for reference)

Detector: fine-tuned YOLO11s v1 (`models/yolo11s_best.pt`, Colab run of 17 Dec 2026).
Command: `run_video.py` with default settings (alert after 3 s, grace 1 s, smoothing window 15 frames). Outputs
(annotated video, alerts, snapshots, `run_summary.json`, `tracks_mot.txt`) are in `outputs/<clip>/`.

The clips have **no ground-truth labels** yet, so alerts below are checked by eye only; no false-alarm rate per hour can
be claimed from them.

## End-to-end speed and per-stage latency (mean ms per frame)

| Clip (Pexels id) | Resolution / fps | Length | imgsz | End-to-end FPS | Decode | Detect (p95) | Track + assoc (median) | Violation logic | Draw + write video | Peak memory |
|---|---|---|---|---|---|---|---|---|---|---|
| 7448386 site from above | 1920x1080 / 30 | 5.8 s | 640 | 4.73 | 3.2 | 134.0 (167.9) | 2.8 | 0.4 | 59.0 | 608 MB |
| 7448386 site from above | 1920x1080 / 30 | 5.8 s | 1280 | 1.98 | 3.1 | 433.0 (468.5) | 5.9 | 0.3 | 59.3 | 799 MB |
| 12098511 scaffold deck | 1280x720 / 50 | 14.7 s | 640 | 6.60 | 1.3 | 130.5 (135.6) | 2.3 | 0.2 | 16.2 | 606 MB |
| 5434220 corridor | 1920x1080 / 24 | 17.5 s | 640 | 5.53 | 2.5 | 121.9 (131.6) | 1.4 | 0.1 | 53.2 | 601 MB |

- Detection is ~90% of the frame time. Writing the annotated 1080p video costs another ~55 ms; with `--no-video`
  (alert log only) the pipeline would run faster (not measured yet).
- The guide's target (>= 10 FPS end to end on a laptop CPU for 1080p) is **not met yet** at 640 px. Detector-only speed
  on this CPU (`tools/benchmark_detector.py`, 100 frames of clip 12098511, `local_detector_benchmark.json`):

| Weights | imgsz | ms / frame (mean) | p95 | FPS |
|---|---|---|---|---|
| yolo11s_best.pt (PyTorch) | 640 | 123.2 | 134.0 | 8.1 |
| yolo11s_best.pt (PyTorch) | 480 | 91.5 | 109.3 | 10.9 |
| yolo11s_best.pt (PyTorch) | 320 | 55.0 | 58.4 | 18.2 |
| yolo11s_best.onnx (ONNX Runtime 1.32 via Ultralytics) | 640 | 172.2 | 176.4 | 5.8 |

  ONNX Runtime was slower than PyTorch here; cause not investigated yet (thread settings / graph optimisation are
  Deliverable 2 work, together with FP16 / INT8 and OpenVINO). Lower input size is faster but costs small-object
  recall (see below); accuracy at 480 / 320 is not measured yet.

## What the alerts show (checked by eye)

- **Corridor (5434220):** 2 workers, both with helmet + vest. 1 violation event started (shorter than 3 s), **0 alerts**
  (correct: the timer + smoothing absorbed a short wrong detection).
- **Scaffold deck (12098511):** 4 alerts, all "no vest", on workers who **do** wear orange mesh vests under harness
  straps. The detector itself scores these vests as `no_vest` with confidence 0.72-0.82 (checked on frames 60, 153,
  400), so association is not the cause. These are **false alarms from domain shift**: training vests are mostly
  lime / yellow without harnesses. One alert per worker per event worked (worker 2 got a second alert only after a
  new event at 11.2 s).
- **Site from above (7448386), CCTV-like high view:** at 640 px the model finds very few workers (workers are ~40 px
  tall). Over 3 test frames: 14 person boxes at 640, 23 at 960, 36 at 1280 (~20 workers visible per frame). At 1280 px:
  26 violation events, 4 alerts ("no vest"); several workers there really wear no hi-vis vest, but at least one alert
  box looks like it may be an object rather than a worker (not confirmed). Small, far-away workers are the main
  accuracy problem for real CCTV.
- Face blurring: every detected person's head area and every helmet box is blurred in snapshots (checked on the
  snapshot images); people the detector misses are not blurred.

## Tracking

`tracks_mot.txt` (MOTChallenge format) is written for every run. MOTA / IDF1 / ID switches need a clip with hand-labelled
person tracks (CVAT "MOT 1.1" export) and `tools/eval_tracking.py`; not done yet.
