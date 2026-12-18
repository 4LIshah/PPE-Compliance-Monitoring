"""Make an INT8 copy of the exported YOLO11s ONNX model with ONNX Runtime static quantisation (QDQ format).

Calibration images = the local Pexels frames in local_dataset/images (deployment-like scenes; not in the test set).
The Detect head (model.23) is left in FP32 because box regression is sensitive to quantisation.

    python tools/quantize_int8.py --model models/yolo11s_v2_best.onnx --out models/yolo11s_v2_int8.onnx
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
import onnx
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
from onnxruntime.quantization.shape_inference import quant_pre_process

ROOT = Path(__file__).resolve().parents[1]


def letterbox(img, size=640):
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    nh, nw = round(h * r), round(w * r)
    out = np.full((size, size, 3), 114, np.uint8)
    top, left = (size - nh) // 2, (size - nw) // 2
    out[top:top + nh, left:left + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    return out


class Frames(CalibrationDataReader):
    def __init__(self, paths, name):
        self.it = iter(paths)
        self.name = name

    def get_next(self):
        p = next(self.it, None)
        if p is None:
            return None
        x = letterbox(cv2.imread(str(p)))[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        return {self.name: np.ascontiguousarray(x)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "models" / "yolo11s_v2_best.onnx"))
    ap.add_argument("--out", default=str(ROOT / "models" / "yolo11s_v2_int8.onnx"))
    ap.add_argument("--calib", default=str(ROOT / "local_dataset" / "images"))
    ap.add_argument("--keep-head-fp32", action="store_true", default=True)
    a = ap.parse_args()
    pre = Path(a.out).with_suffix(".pre.onnx")
    quant_pre_process(a.model, str(pre))
    m = onnx.load(str(pre))
    name = m.graph.input[0].name
    exclude = [n.name for n in m.graph.node if "/model.23/" in n.name] if a.keep_head_fp32 else []
    paths = sorted(Path(a.calib).glob("*.jpg"))
    print(f"calibration images: {len(paths)}, nodes kept in FP32: {len(exclude)}")
    quantize_static(str(pre), a.out, Frames(paths, name), quant_format=QuantFormat.QDQ, per_channel=True,
                    activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8, op_types_to_quantize=["Conv"],
                    nodes_to_exclude=exclude)
    pre.unlink()
    # keep Ultralytics metadata (class names, stride, imgsz) so YOLO() can load the INT8 file directly
    src, q = onnx.load(a.model), onnx.load(a.out)
    del q.metadata_props[:]
    q.metadata_props.extend(src.metadata_props)
    onnx.save(q, a.out)
    print("saved", a.out, f"{Path(a.out).stat().st_size / 1e6:.1f} MB (FP32 {Path(a.model).stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
