# Deliverable 1: detector comparison (split v2, test = 196 clean Roboflow valid/test photos)

GPU: Tesla T4; batch 1; 640 px. Recall 'R <class>' = Ultralytics per-class recall at its max-F1 confidence; '@P>=0.85' = best recall while precision stays >= 0.85.

| Model | Family | Params (M) | mAP@0.5 | mAP@0.5:0.95 | R person | R helmet | R no_helmet | R vest | R no_vest | R no_helmet @conf 0.25 | R person @conf 0.25 | R no_helmet @P>=0.85 | R person @P>=0.85 | FPS fp32 | FPS fp16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yolo11s_v2 | YOLO (one-stage CNN) | 9.43 | 0.830 | 0.506 | 0.798 | 0.831 | 0.608 | 0.863 | 0.770 | 0.627 | 0.797 | 0.618 | 0.803 | 77.1 | 69.8 |
| rtdetr_l_v2 | RT-DETR (transformer) | 32.82 | 0.891 | 0.570 | 0.856 | 0.936 | 0.700 | 0.931 | 0.804 | 0.773 | 0.906 | 0.746 | 0.876 | 22.0 | 32.0 |

Suggested choice: **rtdetr_l_v2** (no model meets both recall targets at precision >= 0.85; picked the highest no_helmet recall at that precision).
