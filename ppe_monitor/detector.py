"""Detector wrapper. Loads a fine-tuned Ultralytics model (.pt, or an exported .onnx / OpenVINO folder) and returns
plain numpy arrays so the rest of the pipeline does not depend on the model library."""
from pathlib import Path

import numpy as np


class Detector:
    def __init__(self, weights, imgsz=640, device="cpu", half=False):
        from ultralytics import RTDETR, YOLO
        w = str(weights)
        is_detr = "detr" in Path(w).name.lower()
        self.model = RTDETR(w) if is_detr else YOLO(w, task="detect")
        self.imgsz, self.device, self.half = imgsz, device, half
        self.names = None

    def __call__(self, frame, conf):
        kw = {"half": True} if self.half else {}
        r = self.model.predict(frame, imgsz=self.imgsz, conf=conf, device=self.device, verbose=False, **kw)[0]
        self.names = r.names
        b = r.boxes
        if b is None or len(b) == 0:
            return np.zeros((0, 4)), np.zeros(0), np.zeros(0, dtype=int)
        return b.xyxy.cpu().numpy(), b.conf.cpu().numpy(), b.cls.cpu().numpy().astype(int)
