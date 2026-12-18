"""Polygon danger zones. A worker is inside a zone when the bottom-centre of their box (their feet) is inside it."""
import json
from pathlib import Path

import cv2
import numpy as np


class Zone:
    def __init__(self, zone_id, points):
        self.id = zone_id
        self.points = np.asarray(points, dtype=np.float32).reshape(-1, 2)

    def contains(self, x, y):
        return cv2.pointPolygonTest(self.points, (float(x), float(y)), False) >= 0


def load_zones(path, width, height):
    """JSON: {"zones": [{"id": "Z1", "points": [[x, y], ...], "normalized": true}]}.
    Normalised points (0..1) are scaled to the frame size. No file -> one zone covering the whole frame."""
    if path is None:
        return [Zone("FULL_FRAME", [[0, 0], [width, 0], [width, height], [0, height]])]
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    zones = []
    for z in data["zones"]:
        pts = np.asarray(z["points"], dtype=np.float32)
        if z.get("normalized", True):
            pts = pts * np.array([width, height], dtype=np.float32)
        zones.append(Zone(z["id"], pts))
    return zones


def foot_point(box):
    return (box[0] + box[2]) / 2.0, box[3]


def zone_of(box, zones):
    x, y = foot_point(box)
    for z in zones:
        if z.contains(x, y):
            return z.id
    return None


def draw_zones(img, zones, color=(0, 140, 255)):
    for z in zones:
        pts = z.points.astype(np.int32).reshape(-1, 1, 2)
        overlay = img.copy()
        cv2.fillPoly(overlay, [pts], color)
        cv2.addWeighted(overlay, 0.15, img, 0.85, 0, img)
        cv2.polylines(img, [pts], True, color, 2)
        x, y = pts[0, 0]
        cv2.putText(img, z.id, (int(x) + 4, int(y) + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return img
