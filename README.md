# 👷 Hard Hat Heroes: Real-Time Vision-Based PPE Compliance Monitoring

An AI system that watches construction-site video, checks every worker for a **helmet** and a **high-visibility vest**,
and raises **one alert** when someone is missing their gear inside a danger zone for 3 seconds.
It runs on a normal laptop CPU (about 9 FPS on full-HD video) and blurs faces in the evidence it saves.

![Live output on a real construction video](docs/presentation/assets/img/live_scaffold_frame.jpg)

**Team:** Ali Shah and Hassam Ur Rehman, Bahria University Islamabad.
**Instructor:** Ma'am Nabia Khalid.

**See it quickly:**
- 🎬 1:43 explainer video: [`docs/video/Hard_Hat_Heroes_LinkedIn_final.mp4`](docs/video/Hard_Hat_Heroes_LinkedIn_final.mp4)
- 🎤 Interactive presentation: open [`docs/presentation/index.html`](docs/presentation/index.html) in a browser (arrow keys to move)
- 📄 Reports: [`docs/report/Final_Report.pdf`](docs/report/Final_Report.pdf) (8 pages, IEEE style) and [`docs/report/PPE_Project_Report.pdf`](docs/report/PPE_Project_Report.pdf) (full report)

## Quick start

```powershell
git clone <this repo>
cd PPE-Compliance-Monitoring
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open http://localhost:8501, pick a sample video and press **Run**.
The YOLO11s model is included; the larger RT-DETR-L model is on the Releases page (see `models/README.md`).

![Streamlit dashboard](docs/report/figures/fig_f_app_video.png)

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
| `app.py` | Streamlit web front end (video and image modes); `tools/screenshot_app.py` takes its report screenshots |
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

## Web front end

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

This opens http://localhost:8501. It has two modes:

- **Video mode.** Pick a sample or upload a video, then choose the detector, confidence, input size, danger-zone file and alert time.
  - Output: the annotated video (playable in the page), the alert table with face-blurred snapshots, and the speed and memory stats.
  - Saved in `outputs/app/<run>/`. Earlier runs can be reopened from the list next to **Run**.
- **Image mode.** Upload a picture, or pick a local frame, to see its boxes and the count for each class.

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
  tracking: ByteTrack via Ultralytics; front end: Streamlit.
- The background music in the explainer video was generated in code (`docs/video/make_audio.py`);
  the voice-over uses Microsoft Edge neural text-to-speech.
