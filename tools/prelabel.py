"""Pre-label the local frames with the trained detector so a person only has to CORRECT boxes, not draw them all.

Writes:
  <dataset>/labels/<image>.txt            YOLO format (class cx cy w h, normalised), classes = person, helmet, no_helmet, vest, no_vest
  <dataset>/data.yaml + classes.txt       for Roboflow / Ultralytics
  <dataset>/cvat_yolo_prelabels.zip       CVAT "YOLO 1.1" import (obj.names, obj.data, train.txt, obj_train_data/*.txt)
  <dataset>/preview/<image>.jpg           pre-labels drawn on the image (quick visual check)

IMPORTANT: these are MODEL predictions. They must be checked and corrected by a person before the set is used for
evaluation; the corrected labels replace these files.

    python tools/prelabel.py --dataset local_dataset --weights models/yolo11s_v2_best.pt
"""
import argparse
import sys
import zipfile
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ppe_monitor.config import CLASSES  # noqa: E402

COL = [(255, 255, 255), (0, 200, 0), (0, 0, 255), (0, 200, 255), (255, 0, 255)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--imgsz", type=int, default=640)
    a = ap.parse_args()
    from ultralytics import RTDETR, YOLO
    w = a.weights
    model = RTDETR(w) if "detr" in Path(w).name.lower() else YOLO(w, task="detect")
    ds = Path(a.dataset)
    imgs = sorted((ds / "images").glob("*.jpg"))
    (ds / "labels").mkdir(exist_ok=True)
    (ds / "preview").mkdir(exist_ok=True)
    counts = [0] * 5
    for p in imgs:
        r = model.predict(str(p), imgsz=a.imgsz, conf=a.conf, verbose=False)[0]
        lines, img = [], cv2.imread(str(p))
        for c, xywhn, xyxy in zip(r.boxes.cls.tolist(), r.boxes.xywhn.tolist(), r.boxes.xyxy.tolist()):
            c = int(c)
            counts[c] += 1
            lines.append(f"{c} " + " ".join(f"{v:.6f}" for v in xywhn))
            x1, y1, x2, y2 = map(int, xyxy)
            cv2.rectangle(img, (x1, y1), (x2, y2), COL[c], 2)
            cv2.putText(img, CLASSES[c], (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COL[c], 1)
        (ds / "labels" / (p.stem + ".txt")).write_text("\n".join(lines))
        cv2.imwrite(str(ds / "preview" / p.name), img)
    (ds / "classes.txt").write_text("\n".join(CLASSES))
    (ds / "data.yaml").write_text("path: .\ntrain: images\nval: images\nnames:\n" + "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASSES)))
    with zipfile.ZipFile(ds / "cvat_yolo_prelabels.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("obj.names", "\n".join(CLASSES) + "\n")
        z.writestr("obj.data", f"classes = {len(CLASSES)}\nnames = obj.names\ntrain = train.txt\n")
        z.writestr("train.txt", "".join(f"obj_train_data/{p.name}\n" for p in imgs))
        for p in imgs:
            z.write(ds / "labels" / (p.stem + ".txt"), f"obj_train_data/{p.stem}.txt")
    print(f"{len(imgs)} images pre-labelled with {Path(w).name} at conf {a.conf}:",
          dict(zip(CLASSES, counts)))


if __name__ == "__main__":
    main()
