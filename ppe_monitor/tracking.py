"""Worker tracking with ByteTrack (Zhang et al., 2022), using the implementation shipped with Ultralytics
(ultralytics.trackers.byte_tracker.BYTETracker). Only person boxes are tracked; PPE items are attached to tracked
persons every frame by the association rule.

ByteTrack in one sentence: match confident boxes to existing tracks first (Kalman-predicted positions + IoU), then try
to rescue unmatched tracks with the low-confidence boxes (often partly hidden workers) before declaring them lost."""
from types import SimpleNamespace

import numpy as np


class _Dets:
    """The minimal 'Boxes-like' object BYTETracker expects: conf, cls, xywh and boolean indexing."""

    def __init__(self, xyxy, conf):
        self.xyxy = np.asarray(xyxy, dtype=np.float32).reshape(-1, 4)
        self.conf = np.asarray(conf, dtype=np.float32).reshape(-1)
        self.cls = np.zeros(len(self.conf), dtype=np.float32)
        x1, y1, x2, y2 = self.xyxy.T
        self.xywh = np.stack([(x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1], axis=1)

    def __len__(self):
        return len(self.conf)

    def __getitem__(self, m):
        return _Dets(self.xyxy[m], self.conf[m])


def _use_lap_or_fallback():
    """ByteTrack's matcher uses the `lap` package (compiled). If it cannot load (on this Windows PC an Application
    Control policy blocks its DLL), switch Ultralytics to its own pure-Python linear_sum_assignment."""
    try:
        from lap import lapjv  # noqa: F401
        return "lap"
    except Exception:
        from ultralytics.trackers.utils import matching
        if not getattr(matching.linear_assignment, "_ppe_fallback", False):
            orig = matching.linear_assignment

            def la(cost_matrix, thresh, use_lap=True):
                return orig(cost_matrix, thresh, use_lap=False)
            la._ppe_fallback = True
            matching.linear_assignment = la
        return "ultralytics-python"


class PersonTracker:
    def __init__(self, fps, cfg):
        from ultralytics.trackers.byte_tracker import BYTETracker
        self.matcher = _use_lap_or_fallback()
        args = SimpleNamespace(tracker_type="bytetrack", track_high_thresh=cfg.track_conf, track_low_thresh=cfg.person_conf,
                               new_track_thresh=cfg.track_conf, track_buffer=cfg.lost_track_buffer,
                               match_thresh=cfg.match_thresh, fuse_score=True)
        self.tracker = BYTETracker(args)

    def update(self, boxes, confs):
        """boxes: (N,4) xyxy, confs: (N,). Returns (M,4) boxes, (M,) track ids, (M,) confs."""
        out = self.tracker.update(_Dets(boxes, confs))
        if out is None or len(out) == 0:
            return np.zeros((0, 4)), np.zeros(0, dtype=int), np.zeros(0)
        out = np.asarray(out)
        return out[:, :4], out[:, 4].astype(int), out[:, 5]
