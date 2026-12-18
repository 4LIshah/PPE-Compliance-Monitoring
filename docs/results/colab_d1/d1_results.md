# Deliverable 1: detector comparison (test split, 422 images)

GPU: Tesla T4; batch 1; 640 px. Recall 'R <class>' = Ultralytics per-class recall at its max-F1 confidence.

| Model | Family | Params (M) | mAP@0.5 | mAP@0.5:0.95 | R person | R helmet | R no_helmet | R vest | R no_vest | R no_helmet @conf 0.25 | R person @conf 0.25 | FPS fp32 | FPS fp16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yolo11s | YOLO (one-stage CNN) | 9.43 | 0.819 | 0.580 | 0.818 | 0.750 | 0.699 | 0.717 | 0.763 | 0.733 | 0.843 | 74.4 | 69.4 |
| rtdetr_l | RT-DETR (transformer) | 32.82 | 0.886 | 0.617 | 0.887 | 0.810 | 0.803 | 0.806 | 0.845 | 0.864 | 0.945 | 21.5 | 31.0 |

Suggested choice: **rtdetr_l** (meets both recall targets (person >= 0.90, no_helmet >= 0.85 at conf 0.25) and is the fastest of those).
