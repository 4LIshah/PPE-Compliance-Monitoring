# 👷 Hard Hat Heroes: Real-Time Vision-Based PPE Compliance Monitoring

An AI system that watches construction-site video, checks every worker for a **helmet** and a **high-visibility vest**,
and raises **one alert** when someone is missing their gear inside a danger zone for 3 seconds.
It runs on a normal laptop CPU (about 9 FPS on full-HD video) and blurs faces in the evidence it saves.

![Hard Hat Heroes web app: live monitoring of a real construction clip](docs/webapp/hard_hat_heroes_demo.gif)

*The web app on a real construction clip: each worker is tracked, missing PPE turns their box red, the ring is the 3-second
alert timer, and every alert is saved with a face-blurred snapshot. (Recorded on a laptop CPU while screen-recording,
which slows the model; without the UI it runs at 9.2 FPS on full-HD video.)*

**Team:** Ali Shah and Hassam Ur Rehman, Bahria University Islamabad.
**Instructor:** Ma'am Nabia Khalid.

**See it quickly:**
- 🖥️ Web app demo (1 min): [`docs/webapp/hard_hat_heroes_demo_linkedin.mp4`](docs/webapp/hard_hat_heroes_demo_linkedin.mp4) (1.5x speed, labelled) · real-time version: [`hard_hat_heroes_demo.mp4`](docs/webapp/hard_hat_heroes_demo.mp4)
- 🎬 1:43 explainer video: [`docs/video/Hard_Hat_Heroes_LinkedIn_final.mp4`](docs/video/Hard_Hat_Heroes_LinkedIn_final.mp4)
- 🎤 Interactive presentation: open [`docs/presentation/index.html`](docs/presentation/index.html) in a browser (arrow keys to move)
- 📄 Reports: [`docs/report/Final_Report.pdf`](docs/report/Final_Report.pdf) (8 pages, IEEE style) and [`docs/report/PPE_Project_Report.pdf`](docs/report/PPE_Project_Report.pdf) (full report)

## Quick start

```powershell
git clone <this repo>
cd PPE-Compliance-Monitoring
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m webapp
```

Your browser opens http://localhost:8000. Pick a sample clip and press **Start monitoring**.
The YOLO11s model is included; the larger RT-DETR-L model is on the Releases page (see `models/README.md`).

| Live monitor | Run report |
|---|---|
| ![Live monitor](docs/webapp/webapp_live.png) | ![Run report](docs/webapp/webapp_report.png) |
| **Image check** | **How it works** (numbers read from the result files) |
| ![Image check](docs/webapp/webapp_image.png) | ![How it works](docs/webapp/webapp_about.png) |

## What it does

Detects workers, helmets and high-visibility vests in construction video, links each helmet / vest to the right
worker, tracks workers over time, and raises **one alert per worker per violation** when a worker is missing a helmet
or vest inside a marked danger zone for longer than 3 seconds. Everything runs locally; training runs in Google Colab.

```
video -> detector (person, helmet, no_helmet, vest, no_vest) -> ByteTrack (person IDs)
      -> PPE-to-person association (box overlap rule) -> smoothing (last 15 frames)
      -> danger-zone check (feet point in polygon) -> violation timer (3 s, 1 s grace) -> alert + face-blurred snapshot
```

## Folder layout

| Path | What |
|---|---|
| `notebooks/d1_train_detectors.ipynb` | Colab: dataset download + leak-free split + fine-tune YOLO11s and RT-DETR-L + test-set comparison (built by `build_d1_train.py`) |
| `ppe_monitor/` | pipeline code: `association.py`, `tracking.py`, `zones.py`, `violations.py`, `privacy.py`, `detector.py`, `pipeline.py`, `config.py` |
| `run_video.py` | run the pipeline on a video -> annotated video, `alerts.csv` / `alerts.jsonl`, snapshots, `run_summary.json` |
| `webapp/` | the web app: `server.py` (Starlette: runs the pipeline in a background thread and streams every frame + events to the page) and `static/` (hand-written HTML / CSS / JS, no frameworks, works offline) |
| `app.py` | the earlier Streamlit dashboard, kept because the final report's live-run figures were made with it (`tools/live_app_runs.py`, `tools/screenshot_app.py`) |
| `configs/` | danger-zone polygons (normalised 0..1 coordinates) |
| `tools/` | `extract_frames.py`, `prelabel.py` (local labelled subset) |
| `tests/test_logic.py` | unit tests for association, zones, smoothing, timer, one-alert-per-event |
| `models/` | trained weights (downloaded from Colab / Drive `PPE-Compliance/export/`) |
| `samples/` | 3 free Pexels test clips (not used for training or the local labelled set) |
| `local_dataset/` | >= 100 frames of recreated scenes (Pexels) for local labelling |
| `docs/results/` | real results from the Colab run and local runs |
| `data-notes/dataset.md` | dataset choice, licence, class mapping, counts, imbalance handling |

## Setup (Windows, Python 3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Note for this PC: the `lap` package (used by ByteTrack for matching) is blocked by the Windows Application Control
policy. `ppe_monitor/tracking.py` detects this and switches to Ultralytics' pure-Python matcher automatically.

## Web app

```powershell
.\.venv\Scripts\python.exe -m webapp            # http://localhost:8000 (opens the browser); --port 8080, --no-browser
```

Everything runs on this computer: the server listens on `localhost` only.

- **Live monitor.** Pick a sample clip or drop in your own video, choose the detector, danger zones, confidence, input
  size, alert time and how much of the clip to process, then press **Start monitoring**. While it runs you see:
  - the live picture (faces blurred), with tracked workers, helmet / vest state, the danger zone and each worker's alert timer;
  - the pipeline with the time each step takes on this computer;
  - live counters, a worker list, alerts that pop in with their face-blurred snapshot, and a timeline of every violation.
  - When it finishes, a **run report** shows the measured speed, memory and CPU, where the time goes, the saved
    annotated video, the alert table and the snapshot gallery, with downloads (`alerts.csv`, `run_summary.json`, video).
- **Image check.** Drop a photo or pick one of the 102 local frames to see every box and the count per class.
- **Run history.** Every run is saved in `outputs/app/<run>/` and can be reopened.
- **How it works.** The five steps, plus accuracy and speed read from `docs/results/d2/` (not typed in).

While a run is active the page pauses its decorative animations and redraws the boxes at most 30 times a second,
because the browser and the model share the same CPU. A full-page animation cost the detector about 80 ms per frame
in a test on this laptop (212 ms instead of 134 ms).

`tools/record_webapp_demo.py` records the demo video, GIF and screenshots in `docs/webapp/` (Playwright + installed Edge).
The earlier Streamlit dashboard still works: `.\.venv\Scripts\python.exe -m streamlit run app.py`.

## Run from the command line

```powershell
.\.venv\Scripts\python.exe tests\test_logic.py
.\.venv\Scripts\python.exe run_video.py --video samples\pexels_7448386_site_from_above.mp4 --weights models\yolo11s_v2_best.pt --zones configs\zones_pexels_7448386.json --out outputs\site_from_above
```

Options: `--alert-after 3` (seconds), `--device cpu|0`, `--imgsz 640`, `--blur-video` (blur heads in the annotated video
too; snapshots are always blurred), `--no-video`, `--max-seconds N`.

## Design choices (short)

- **Association rule** (`ppe_monitor/association.py`): an item belongs to a person when at least 50% of the item box is
  inside the person box (extended 15% upwards for helmets), its centre is in the right band (helmet: top 40%; vest:
  10-85% of the height), score = containment x centredness, greedy best-first, one head item and one torso item per
  person. Close / overlapping workers: the band + centredness pick the right person in most cases; it fails when one
  worker is mostly hidden behind another.
- **Smoothing**: majority vote over the last 15 frames with hysteresis (>= 60% "missing" -> missing, <= 40% -> ok).
  No helmet / vest box at all = "unknown", not a violation (head out of view must not trigger alerts).
- **Timer**: starts when a smoothed-missing worker's feet are inside a zone; gaps under 1 s do not restart it; one
  alert at 3 s; the event ends after 1 s compliant / outside / lost (2 s), and a later violation is a new event.
- **Privacy**: stored snapshots blur the top 25% of every person box and every helmet / no_helmet box.

## Results

All numbers come from real runs; the details are in `docs/results/`.

- **Final report (Deliverables 1 + 2, 8 pages, IEEE style):** `docs/report/Final_Report.pdf`.
  - Source: `Final_Report.html` (head) + `final_body_d1.html`, `final_body_d2.html`, `final_body_end.html` + `final_meta.json` (text that depends on results).
  - Build + print: `powershell -File tools\print_final_report.ps1` (runs `tools/build_final_report.py`, which fills every D2 table from `docs/results/d2/*.json` and `outputs/`).
  - Figures: `tools/report_final_figures.py`, `tools/report_live_figures.py`; live dashboard runs `tools/live_app_runs.py`, screenshots `tools/screenshot_app.py --prefix fig_f_app`.
  - D2 measurements: `tools/d2_speed.py`, `tools/d2_eval.py` (accuracy / robust), `tools/d2_streams.py`, `tools/d2_openvino_devices.py`, `tools/quantize_int8.py`; results in `docs/results/d2/`.
- **Technical note (Deliverable 1, 4 pages):** `docs/report/D1_Technical_Note.pdf`.
  - Source: `D1_Technical_Note.html`.
  - Figures: `tools/report_d1_figures.py`.
  - Print to PDF: `tools/print_d1_note.ps1` (Edge headless).

- **Detectors**: see `docs/results/d1_detector_comparison.md`. Test set = 196 clean photos, split v2.

  | | YOLO11s | RT-DETR-L |
  |---|---|---|
  | mAP@0.5 / mAP@0.5:0.95 | 0.830 / 0.506 | 0.891 / 0.570 |
  | no_helmet recall at precision >= 0.85 | 0.618 | 0.746 |
  | person recall at precision >= 0.85 | 0.803 | 0.876 |
  | T4 FPS, fp32 / fp16 | 77.1 / 69.8 | 22.0 / 32.0 |
  | Laptop CPU, 640 px, ms per frame | 110 | 761 |

  Choice: RT-DETR-L when a GPU is available; YOLO11s on a CPU-only laptop (the default here).
- **Local pipeline**: see `docs/results/local_pipeline_runs.md`.
- **Dataset**: see `data-notes/dataset.md`. It covers the licence, class mapping, counts, class imbalance and
  why split v2 was needed: Roboflow's train export is made of mosaics.

## Credits

- Training data: Roboflow "Construction Site Safety" dataset (CC BY 4.0), via the Kaggle mirror
  `snehilsanyal/construction-site-safety-image-dataset-roboflow`. Not stored in this repo; the notebook downloads it.
- Sample and local-test videos: free clips from [Pexels](https://www.pexels.com) (Pexels licence).
- Detectors: [Ultralytics](https://github.com/ultralytics/ultralytics) YOLO11 and RT-DETR (AGPL-3.0);
  tracking: ByteTrack via Ultralytics; web app: Starlette + Uvicorn with plain HTML / CSS / JavaScript (earlier dashboard: Streamlit).
- The background music in the explainer video was generated in code (`docs/video/make_audio.py`);
  the voice-over uses Microsoft Edge neural text-to-speech.
