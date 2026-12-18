"""Video -> detection -> tracking -> association -> smoothing -> zone + timer -> alerts. One call per frame."""
import time

import cv2
import numpy as np

from .association import associate, status_of
from .config import CLASSES, Config, HELMET, NO_HELMET, PERSON
from .privacy import blur_heads
from .tracking import PersonTracker
from .violations import ViolationTracker
from .zones import draw_zones, zone_of

COL = {"ok": (0, 200, 0), "missing": (0, 0, 255), "unknown": (160, 160, 160)}


class Monitor:
    def __init__(self, detector, zones, fps, cfg: Config = None):
        self.cfg = cfg or Config()
        self.det, self.zones, self.fps = detector, zones, fps
        self.tracker = PersonTracker(fps, self.cfg)
        self.viol = ViolationTracker(self.cfg)
        self.timing = {"detect": [], "track_assoc": [], "logic": []}

    def process(self, frame, t, frame_idx):
        cfg = self.cfg
        t0 = time.perf_counter()
        boxes, confs, cls = self.det(frame, conf=min(cfg.person_conf, cfg.ppe_conf))
        t1 = time.perf_counter()
        pm = cls == PERSON
        tb, tid, tconf = self.tracker.update(boxes[pm], confs[pm])
        items = [(int(c), float(s), tuple(b)) for b, s, c in zip(boxes, confs, cls) if c != PERSON and s >= cfg.ppe_conf]
        assoc = associate([tuple(b) for b in tb], items, cfg)
        t2 = time.perf_counter()
        workers = []
        for b, i, a in zip(tb, tid, assoc):
            h, v = self.viol.smooth(int(i), status_of(a["head"]), status_of(a["torso"]))
            workers.append({"id": int(i), "box": tuple(map(float, b)), "zone": zone_of(b, self.zones),
                            "helmet": h, "vest": v, "raw": a})
        alerts = self.viol.update(t, frame_idx, workers)
        t3 = time.perf_counter()
        self.timing["detect"].append(1000 * (t1 - t0))
        self.timing["track_assoc"].append(1000 * (t2 - t1))
        self.timing["logic"].append(1000 * (t3 - t2))
        heads = [tuple(it[2]) for it in items if it[0] in (HELMET, NO_HELMET)]
        return workers, alerts, items, heads

    def snapshot(self, frame, workers, heads, alert):
        """Evidence image: all heads blurred, the alerted worker outlined."""
        img = blur_heads(frame, [w["box"] for w in workers], heads, self.cfg.head_blur_frac)
        x1, y1, x2, y2 = map(int, alert.box)
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 3)
        cv2.putText(img, f"worker {alert.worker_id} | zone {alert.zone_id} | no {'+'.join(alert.missing)} | t={alert.alert_t:.1f}s",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        return img

    def draw(self, frame, workers, items, t, active_alerts, blur=False, heads=()):
        img = blur_heads(frame, [w["box"] for w in workers], heads, self.cfg.head_blur_frac) if blur else frame.copy()
        draw_zones(img, self.zones)
        for c, s, b in items:
            x1, y1, x2, y2 = map(int, b)
            col = (0, 200, 0) if c in (1, 3) else (0, 0, 255)
            cv2.rectangle(img, (x1, y1), (x2, y2), col, 1)
        for w in workers:
            x1, y1, x2, y2 = map(int, w["box"])
            bad = "missing" in (w["helmet"], w["vest"])
            ev = self.viol.events.get(w["id"])
            col = COL["missing"] if bad else COL["ok"] if (w["helmet"], w["vest"]) == ("ok", "ok") else COL["unknown"]
            cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
            label = f"ID {w['id']} H:{w['helmet'][0]} V:{w['vest'][0]}"
            if ev is not None:
                label += f" {t - ev.start_t:.1f}s" + (" ALERT" if ev.alerted else "")
            cv2.putText(img, label, (x1, max(15, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
        cv2.putText(img, f"t={t:6.1f}s  alerts={active_alerts}", (10, img.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (255, 255, 255), 2)
        return img


def stats(ms):
    a = np.asarray(ms, dtype=float)
    if a.size == 0:
        return None
    return {"mean": round(float(a.mean()), 2), "median": round(float(np.median(a)), 2),
            "p95": round(float(np.percentile(a, 95)), 2), "max": round(float(a.max()), 2)}


__all__ = ["Monitor", "stats", "CLASSES"]
