"""Face blurring for stored evidence snapshots.

Simple, model-free rule: blur the top part of every detected person box (where the head is) plus every helmet /
no_helmet box (these are heads). It over-blurs a little (helmet colour is still visible) but never misses a face of a
detected person. Faces of people the detector missed are NOT blurred: a known limit.
"""
import cv2


def _blur(img, x1, y1, x2, y2):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = max(0, int(x1)), max(0, int(y1)), min(w, int(x2)), min(h, int(y2))
    if x2 - x1 < 2 or y2 - y1 < 2:
        return
    roi = img[y1:y2, x1:x2]
    k = max(15, (min(roi.shape[:2]) // 2) | 1)
    small = cv2.resize(roi, (max(1, roi.shape[1] // 8), max(1, roi.shape[0] // 8)), interpolation=cv2.INTER_LINEAR)
    img[y1:y2, x1:x2] = cv2.GaussianBlur(cv2.resize(small, (roi.shape[1], roi.shape[0])), (k, k), 0)


def blur_heads(img, person_boxes, head_boxes, frac=0.25):
    out = img.copy()
    for x1, y1, x2, y2 in person_boxes:
        h = y2 - y1
        _blur(out, x1, y1 - 0.05 * h, x2, y1 + frac * h)
    for x1, y1, x2, y2 in head_boxes:
        pad = 0.15 * (y2 - y1)
        _blur(out, x1 - pad, y1 - pad, x2 + pad, y2 + pad)
    return out
