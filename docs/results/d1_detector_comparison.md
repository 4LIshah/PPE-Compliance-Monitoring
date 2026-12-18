# Deliverable 1: detector comparison (split v2, 17 Dec 2026)

Colab notebook: `notebooks/d1_train_detectors.ipynb` (builder `notebooks/build_d1_train.py`). Colab copy with saved
outputs: `d1_train_detectors_v2.ipynb` in the Drive "Colab Notebooks" folder (kept private). Raw results: `docs/results/colab_d1_v2/`
(`d1_results_v2.json`, `eval/<model>/metrics.json`, training curves in `runs/`, failure pictures in `failures/`).
Weights: `models/yolo11s_v2_best.pt`, `models/yolo11s_v2_best.onnx`, `models/rtdetr_l_v2_best.pt` (the RT-DETR ONNX
file, 131 MB, stays on Drive `PPE-Compliance/export/`).

Environment: Colab, Tesla T4, Python 3.13.18, PyTorch 2.14.1+cu130, Ultralytics 8.4.244 (local machine: 8.4.243).

## Setup

- Data: Construction Site Safety (Roboflow, CC BY 4.0), 5 classes, **split v2** (see `data-notes/dataset.md`):
  train 2,180 / val 385 / test **196 clean photos** (Roboflow's own valid + test images, never inside a training mosaic).
- Both models start from COCO pre-trained weights and are fine-tuned at 640 px:
  - YOLO11s (`yolo11s.pt`): 60 epochs, batch 16, 0.69 h on the T4.
  - RT-DETR-L (`rtdetr-l.pt`): 30 epochs, batch 8, 1.29 h.
  - Best epoch chosen by val mAP (Ultralytics default).
- All numbers below are on the 196 test photos.
- Test set size: 340 person, 189 helmet, 110 no_helmet, 102 vest and 196 no_vest boxes. With only 110 `no_helmet`
  boxes, one missed box moves recall by ~0.9 points, so differences of a few points are within noise.

## Results

| | YOLO11s | RT-DETR-L |
|---|---|---|
| Parameters | 9.43 M | 32.82 M |
| mAP@0.5 | 0.830 | **0.891** |
| mAP@0.5:0.95 | 0.506 | **0.570** |
| AP@0.5 no_helmet | 0.661 | **0.778** |
| Recall at precision >= 0.85: person | 0.803 | **0.876** |
| Recall at precision >= 0.85: helmet | 0.878 | **0.947** |
| Recall at precision >= 0.85: **no_helmet** | 0.618 | **0.746** |
| Recall at precision >= 0.85: vest | 0.892 | **0.931** |
| Recall at precision >= 0.85: no_vest | 0.796 | **0.842** |
| Recall / precision at conf 0.25: person | 0.797 / 0.869 | 0.906 / 0.668 |
| Recall / precision at conf 0.25: no_helmet | 0.627 / 0.831 | 0.773 / 0.675 |
| FPS on the T4, batch 1, fp32 / fp16 (full predict call) | **77.1 / 69.8** | 22.0 / 32.0 |
| Laptop CPU (Ryzen 5 7430U), 640 px, ms per frame | **110 (9.1 FPS)** | 761 (1.3 FPS) |
| Full local pipeline, scaffold clip, end-to-end FPS | **6.42** | 1.19 (no video writing) |

- How the columns were measured:
  - "Recall at precision >= 0.85" is the fair comparison: each model's confidence threshold is set separately, so that
    85% of its boxes are correct.
  - At one shared threshold (0.25), RT-DETR returns many more boxes, so it gets more recall but lower precision.
  - Ultralytics' own per-class P / R at the max-F1 threshold are in `d1_results_v2.md`.
- The laptop CPU times were measured with the v1 weights of the same two architectures
  (`docs/results/local_cpu_yolo_vs_rtdetr.json`, 60 frames). Speed depends on the architecture, not on the trained
  weights.
- YOLO11s fp16 is not faster than fp32 at batch 1 on the T4. RT-DETR gains 45% from fp16.

### Are 60 / 30 epochs enough? (validation curves in `runs/<model>/results.csv`)

| Run | Best val mAP@0.5:0.95 (epoch) | Gain over last 5 epochs | Gain over last 10 epochs | Last 6 epochs |
|---|---|---|---|---|
| YOLO11s v2 (60 ep) | 0.5805 (ep 60) | +0.010 | +0.025 | 0.570 0.574 0.576 0.577 0.579 0.580 |
| RT-DETR-L v2 (30 ep) | 0.626 (ep 29; ep 30 equal) | +0.024 | +0.051 | 0.602 0.613 0.615 0.618 0.626 0.626 |
| YOLO11s v1 (60 ep) | 0.561 (ep 60) | +0.017 | +0.028 | 0.544 0.546 0.553 0.558 0.558 0.561 |
| RT-DETR-L v1 (30 ep) | 0.607 (ep 30) | +0.026 | +0.055 | 0.581 0.590 0.585 0.600 0.602 0.607 |

- **Neither model had fully levelled off.** In every run the best validation score came in the last one or two epochs.
- **YOLO11s is close to its plateau.** It gained only +0.010 over the last 5 epochs.
- **RT-DETR-L was clearly still improving.** It gained +0.05 over its last 10 epochs, so 30 epochs is too short for it.
- **Part of this end-of-training gain is built into the schedule.** Ultralytics lowers the learning rate towards
  zero and turns off its own mosaic augmentation for the last 10 epochs (`close_mosaic` = 10). That alone lifts the
  final epochs, so the gain does not prove that more epochs would help by the same amount.
- **Suggestion (not tested):** a longer RT-DETR-L run, for example 60 epochs, about 2.6 h on a T4, is the most
  promising change. YOLO11s may gain a little from about 100 epochs.

### Compared with split v1 (leaky)

The first run used a random split whose test set contained 385 Roboflow training mosaics (see
`data-notes/dataset.md`). On the clean v2 test set the scores are lower:

| Metric | YOLO11s v1 → v2 | RT-DETR-L v1 → v2 |
|---|---|---|
| mAP@0.5:0.95 | 0.580 → 0.506 | 0.617 → 0.570 |
| Recall `no_helmet` at max-F1 | 0.699 → 0.608 | 0.803 → 0.700 |

The v2 numbers are the ones to report. The v1 numbers are kept in `docs/results/colab_d1/` for reference only.

## Which detector

- **Accuracy:** RT-DETR-L wins on every class.
  - At the same precision it finds 12.8 points more `no_helmet` boxes (0.746 vs 0.618) and 7.3 points more persons.
  - It also handles crowded and small-person scenes much better. Only 23 of 196 test images had a missed person or
    `no_helmet` box, with at most 1 miss per image. YOLO11s missed up to 16 boxes in one image.
- **Speed:**
  - On the T4, YOLO11s is 2.4-3.5x faster. RT-DETR at 32 FPS (fp16) is still enough for one real-time stream.
  - On the laptop CPU, YOLO11s is ~7x faster. RT-DETR at 1.3 FPS cannot run the pipeline in real time there.
- **Choice:**
  - **GPU box available → RT-DETR-L.** It has better recall for the class that matters most.
  - **Laptop / CPU-only deployment (what we run locally now) → YOLO11s.** It is the only one of the two that comes
    near real time (~9 FPS detector-only at 640 px).
  - The local pipeline uses YOLO11s v2 by default. RT-DETR-L can be used by passing
    `--weights models/rtdetr_l_v2_best.pt`.
- **Neither model meets a `no_helmet` recall target of 0.85 at precision 0.85.** Next steps to close the gap:
  - more `no_helmet` data, for example SH17 head boxes (CC BY-NC-SA);
  - a larger input size for small heads;
  - for CPU: OpenVINO / INT8 (Deliverable 2), which may make a bigger model affordable.

## Error analysis (failure cases)

Green = ground truth and red = prediction in the failure pictures (`docs/results/colab_d1_v2/failures/<model>/`).
The local video cases are from `docs/results/local_pipeline_runs.md`.

1. **Small, far-away people.**
   - Test picture: a street (`miss16_02728_YouTube_FreeStockFootage...`) with ~100 px tall pedestrians, labelled
     person + no_helmet + no_vest. YOLO11s missed 16 boxes there; RT-DETR missed none.
   - Same effect on local CCTV-like video (Pexels 7448386, workers ~40 px tall): 14 person boxes at 640 px vs 36 at
     1280 px over 3 frames.
   - Cause: small objects lose detail at 640 px.
   - Fix: larger input or tiles for high cameras, or RT-DETR.
2. **Crowds seen from above with heavy overlap.**
   - Test picture: a top-down crowd of helmets (`miss11_02693_-3766-...`) with dozens of overlapping person,
     helmet and vest boxes. YOLO11s missed 11. NMS and overlapping boxes make this hard for a one-stage detector.
3. **Cut-off people (only legs or a body part in the frame).**
   - Test picture: legs next to a dog (`miss1_00012_2009_000496...`, a non-construction photo). The predicted
     box covers only part of the labelled box (IoU < 0.5), so it counts as a miss.
   - Partial people at the image edge are common in CCTV too.
4. **Head at the image border.**
   - Test picture: a worker on a ladder (`miss1_00035_class2_131...`). The head is cut by the top edge, and the
     `no_helmet` box is tiny and missed, although the person was found.
   - The pipeline then sees "helmet unknown", which is not counted as a violation by default
     (`unknown_is_violation = False`), so this becomes a missed alert.
5. **Look-alike vests (domain shift).**
   - Local video: Pexels 12098511, a scaffold deck. Orange mesh vests worn under harness straps are scored as
     `no_vest` (confidence 0.72-0.82), which gave 4 false "no vest" alerts.
   - RT-DETR-L v2 gave 3 false alerts of the same kind on this clip, so a better model alone does not help.
   - The training set has mostly lime or yellow vests without harnesses.
   - Fix: local labelled frames (the 102 Pexels frames, once corrected) and more vest colours.
6. **Non-construction images in the dataset.**
   - The dataset contains pictures from other sources: a pet photo, street scenes, mask datasets.
   - They add label styles that differ from site footage, for example pedestrians labelled `no_helmet`. This is noise
     for both training and test.
   - Filtering them, or weighting site images higher, is a possible clean-up.
