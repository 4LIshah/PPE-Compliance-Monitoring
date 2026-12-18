# Models

Included in the repo:

- `yolo11s_v2_best.pt`: YOLO11s fine-tuned on the 5 PPE classes (default model, about 110 ms per frame on a laptop CPU).
- `yolo11s_v2_int8_openvino_model/`: the same model as OpenVINO INT8.

Download from the GitHub Release (too big for the repo):

- `rtdetr_l_v2_best.pt`: RT-DETR-L fine-tuned on the same data (more accurate, about 760 ms per frame on CPU).
  Put it in this folder to use it from `app.py` or `run_video.py --weights models/rtdetr_l_v2_best.pt`.

All weights were fine-tuned from the COCO-pretrained Ultralytics checkpoints (`yolo11s.pt`, `rtdetr-l.pt`)
with `notebooks/d1_train_detectors.ipynb` in Google Colab (T4).
