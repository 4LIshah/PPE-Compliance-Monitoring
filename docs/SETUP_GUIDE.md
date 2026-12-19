# Setup guide for a technician (Windows laptop, CPU only)

This sets up the PPE monitor on one Windows 10/11 laptop. It needs no internet after installation, and no GPU.
Tested on: AMD Ryzen 5 7430U (6 cores / 12 threads), 11.4 GB RAM, Windows 11, Python 3.13.

## 1. Install (once, about 10 minutes)

1. Install Python 3.13 from python.org. Tick "Add python.exe to PATH".
2. Copy the project folder `PPE-Compliance-Monitoring` to the laptop, for example to `C:\PPE`.
3. Open PowerShell in that folder and run:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Check that the model file is there: `models\yolo11s_v2_best.pt` (19 MB).
5. Run the self-test. All lines must say `PASS`:

   ```powershell
   .\.venv\Scripts\python.exe tests\test_logic.py
   ```

## 2. Draw the danger zones for each camera

A zone file is a small JSON file in `configs\`. Copy `configs\zones_pexels_7448386.json` and edit it.

- Each zone has an `id` (shown in alerts) and a list of corner `points`.
- A point is `[x, y]` as a fraction of the image: `[0, 0]` is the top-left corner and `[1, 1]` is the bottom-right.
- To get the numbers, open one camera frame in Paint. Read the pixel position of each corner and divide by the image
  width (x) and height (y).
- A worker counts as "inside" when their feet (the bottom centre of their box) are inside the polygon.

## 3. Run

**Web app (recommended):**

```powershell
.\.venv\Scripts\python.exe -m webapp
```

This opens http://localhost:8000 in the browser. The page is only reachable from this laptop. Close the PowerShell
window (or press Ctrl+C in it) to stop it. The earlier Streamlit dashboard still works:
`.\.venv\Scripts\python.exe -m streamlit run app.py` (http://localhost:8501).

1. Choose one of the samples or drop in a video file, and the zone file ("Auto" picks the one made for a sample).
2. Settings:
   - **Detector:** keep "YOLO11s" (the fast one).
   - **Input size:** keep 544 (the default). On the test laptop it was 1.3x faster than 640 and lost only 1.8 points of no_helmet recall (Final Report, Table III). Use 640 for small, distant workers; use 480 only if the laptop is too slow (it loses 7.3 points of no_helmet recall).
   - **Alert after:** 3 s by default.
3. Press **Start monitoring**. You see the live picture with every worker's status and alert timer while it runs; at the end the run report shows the annotated video, the alert table, a face-blurred snapshot for each alert, and the speed.

**Command line** (for a long recording, without the page):

```powershell
.\.venv\Scripts\python.exe run_video.py --video D:\cam1.mp4 --weights models\yolo11s_v2_best.pt --zones configs\zones_cam1.json --out outputs\cam1 --no-video
```

- Leave out `--no-video` to also save the annotated video. That is about 30% slower.
- A camera index (`--video 0`) also works for a USB camera.

## 4. Where results are stored

Every run writes one folder: `outputs\app\<date_time_clip>\` from the web app or dashboard, or the `--out` folder from the command line.

| File | Contents |
|---|---|
| `alerts.csv`, `alerts.jsonl` | one row per alert: worker ID, zone ID, missing item, start time, alert time, frame, box, snapshot file |
| `snapshots\` | one evidence picture per alert; heads and faces are always blurred |
| `annotated.mp4` / `annotated_h264.mp4` | the video with boxes, IDs and alerts (only if video writing is on) |
| `run_summary.json` | speed, delay of each stage, memory, CPU use, number of alerts |

## 5. Retention and access (agree these with the site before use)

- Keep alert records and snapshots for **30 days**, then delete them. Run this daily, for example with Task Scheduler:

  ```powershell
  .\.venv\Scripts\python.exe tools\purge_old_alerts.py --days 30
  ```

  Add `--dry-run` first to see what would be deleted.
- Only the site safety officer and the person who maintains the laptop may open the `outputs` folder.
- Use a separate Windows account for the monitor, and do not share the folder on the network.

## 6. Troubleshooting

| Problem | What to do |
|---|---|
| Very slow (< 3 FPS) | Close other programs, set the laptop to "Best performance" power mode, use `--no-video`, or try input size 480 |
| No people found | The camera is too high or too far. Use input size 960 or 1280 (slower), or move the camera closer |
| Orange vests reported as "no vest" | A known model weakness: the training vests are mostly lime or yellow. Report it for re-training with site images |
| The video does not play in the page | `imageio-ffmpeg` is missing: run the `pip install -r requirements.txt` step again |
| `lap` DLL error on start | No action needed. The tracker switches to a built-in matcher automatically |
