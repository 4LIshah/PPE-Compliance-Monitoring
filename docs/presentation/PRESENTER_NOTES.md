# Hard Hat Heroes: presenter notes

**Open it:** double-click `index.html` in this folder. It opens in Chrome or Edge, works offline, and needs no server.
- Press F11 for full screen.
- Keep the whole `presentation` folder together: `assets/` holds the pictures, videos and data.
- If a browser blocks something on file://, run this from the folder and open http://127.0.0.1:8000:

  `python -m http.server 8000 --bind 127.0.0.1`

## Controls
| Key | What it does |
|---|---|
| → / Space / Enter | Next. On walkthrough slides it goes to the next step first. |
| ← / Backspace | Back |
| Home / End | First / last slide |
| M | Site map: jump to any slide |
| ? | Help |
| Esc | Close the map, help or a zoomed picture |

You can also click pictures with a zoom cursor to enlarge them. The address bar shows `#5`, and so on, so you can open a slide directly.

## Slides (16)
1. **Title.** Hattie (the hard-hat mascot) says hi. Helmets fall from the sky.
2. **Problem + targets.** A wall of 9 cameras with fake "NO HELMET!" pop-ups shows why "beep every frame" fails. Lists the guide's 4 targets.
3. **Pipeline conveyor belt.** Press → to move the parcel through 6 stations, or click a station.
4. **Walkthrough 1: real frame.** A real test photo with the real YOLO11s output. Five steps: raw → detect → match → ID + verdict → face blur.
5. **Walkthrough 2: matching.** Drag the dashed helmet or vest box. The scores use the same formula as `ppe_monitor/association.py`.
6. **Walkthrough 3: 3-second rule.** Drag the worker into the red zone and press "Take helmet OFF". After about 3 s you get ONE alert, while the "naive beep" counter shoots past 100. Turn on "flaky camera" to show that the 15-frame vote and the 1 s grace survive noisy detections. Uses the `config.py` values.
7. **Data.** The mosaic leak story: the first, leaky split overstated no_helmet recall (0.699 → 0.608 on clean photos). Shows the split v2 table.
8. **Pre-training + fine-tuning.** Press → to "train": the COCO classes fade out and helmet / vest classes appear. Shows the real epoch curves.
9. **Face-off.** YOLO11s vs RT-DETR-L bars (Table II). RT-DETR is more accurate, but 761 vs 110 ms on the laptop CPU, so YOLO11s is deployed.
10. **Walkthrough 4: confidence dial.** A slider over a REAL sweep on all 196 test photos (computed for this deck). It shows found / false boxes / precision per class, and boxes on the photo disappear as the threshold rises.
11. **Speed-ups.** Click an engine to see Table III numbers, the 5-point limit bar and a speedometer (full-pipeline FPS where it was measured). The camera chips show 1 / 2 / 4 streams.
12. **Walkthrough 5: weather machine.** Clean / low light / motion blur / noise, with an "apply the fix" switch. The pictures are the real stressed test images, and the boxes are the model's real output on each one. Table V numbers sit next to them.
13. **Front end.** Click the screenshots to shuffle them.
14. **Live results.** Real annotated videos from the dashboard runs and the saved alerts. Click "Plot twist" to reveal that all 4 alerts were orange vests.
15. **Scoreboard.** Each target is stamped MET / NOT MET / SO CLOSE / NOT MEASURED / NOT TESTED.
16. **Shift over.** Confetti and the conclusion. Click the big Hattie for more confetti.

## Easter eggs (secret, for you)
1. **Konami code** ↑ ↑ ↓ ↓ ← → ← → B A: "Safety party". Colours cycle and 40 helmets rain down. It doesn't change the slide.
2. **Click Hattie** (bottom-right mascot) **5 times quickly**: sunglasses "cool mode". Later clicks tell hard-hat jokes. 5 more quick clicks take the shades off.
3. **Type `helmet`** anywhere: the mouse cursor becomes a hard hat. Type it again to undo.
4. **Type `orange`**: every heading wobbles, and a warning says the model might think you're not wearing a vest. This is a joke about the real orange-vest false alarms.
5. **Press `F`**: fire drill. A siren glow and a screen shake, then "just kidding".
6. **Face-off slide: click the referee 🧑‍⚖️ 3 times**: a secret contender, "Human with a clipboard". This is a joke, not a measurement.
7. **Title slide: catch 10 falling helmets** (click them): "Hard Hat Collector" trophy plus a helmet rain.

## Where the numbers come from
- **Slides 2, 7–9, 11, 12, 14 and 15:** `docs/report/Final_Report.html`, Tables I–IX. The copies are in `app.js` and `index.html`.
- **Slides 4, 5, 10 and 12 (photos and boxes):** real YOLO11s v2 output at 544 px on test photo `02696_00596`, plus a confidence sweep on the 196 clean test photos. Both are in `assets/data/` (`demo.json`, `threshold_sweep.json`, bundled into `data.js`). The sweep's numbers match the report: no_helmet recall 0.60 at precision ≥ 0.85.
- **Slide 14 videos:** `outputs/app/20261217_151402_*` and `20261217_151806_*`, the annotated H.264 videos from the dashboard. Faces are blurred.
- **Slide 6:** a simulation of the alert rule, not real footage. It uses the same settings and the same logic as `ppe_monitor/violations.py`.
