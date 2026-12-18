"""Per-worker temporal smoothing, violation timer and one-alert-per-event logic.

Plain idea: a worker must be seen without a helmet (or vest) for most of the last ~0.6 s to count as "missing"
(smoothing). While a missing worker stands inside a danger zone, a timer runs. When it passes 3 s, ONE alert is raised.
Short gaps (< grace_s, e.g. one bad frame or a brief occlusion) do not restart the timer. The event ends when the
worker is compliant or out of the zone for longer than grace_s; a later violation is a new event with a new alert.
"""
from collections import deque
from dataclasses import dataclass, field

from .config import Config


class Smoother:
    """Majority vote over the last `window` observations with hysteresis."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.obs = deque(maxlen=cfg.window)
        self.state = "unknown"

    def update(self, value):        # value: "ok", "bad" or None
        self.obs.append(value)
        known = [v for v in self.obs if v is not None]
        if len(known) < self.cfg.min_known:
            self.state = "unknown"
            return self.state
        bad = sum(v == "bad" for v in known) / len(known)
        if bad >= self.cfg.bad_ratio:
            self.state = "missing"
        elif bad <= self.cfg.ok_ratio:
            self.state = "ok"
        elif self.state == "unknown":
            self.state = "ok"       # undecided start: do not accuse
        return self.state


@dataclass
class Event:
    worker_id: int
    zone_id: str
    start_t: float
    last_bad_t: float
    missing: set = field(default_factory=set)
    alerted: bool = False
    alert_t: float = None


@dataclass
class Alert:
    worker_id: int
    zone_id: str
    missing: list
    start_t: float
    alert_t: float
    frame_idx: int
    box: tuple
    snapshot: str = ""

    def as_dict(self):
        return {"worker_id": self.worker_id, "zone_id": self.zone_id, "missing": self.missing,
                "violation_start_s": round(self.start_t, 2), "alert_time_s": round(self.alert_t, 2),
                "duration_at_alert_s": round(self.alert_t - self.start_t, 2), "frame": self.frame_idx,
                "box": [round(float(v), 1) for v in self.box], "snapshot": self.snapshot}


class ViolationTracker:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.helmet, self.vest = {}, {}      # worker id -> Smoother
        self.events = {}                     # worker id -> open Event
        self.closed = []                     # finished events
        self.last_seen = {}

    def smooth(self, wid, head_status, torso_status):
        h = self.helmet.setdefault(wid, Smoother(self.cfg)).update(head_status)
        v = self.vest.setdefault(wid, Smoother(self.cfg)).update(torso_status)
        return h, v

    def missing_items(self, h, v):
        bad = {"missing", "unknown"} if self.cfg.unknown_is_violation else {"missing"}
        return [name for name, s in (("helmet", h), ("vest", v)) if s in bad]

    def update(self, t, frame_idx, workers):
        """workers: list of dicts {id, box, zone, helmet, vest} (smoothed states). Returns new Alerts."""
        alerts = []
        for w in workers:
            wid = w["id"]
            self.last_seen[wid] = t
            missing = self.missing_items(w["helmet"], w["vest"])
            ev = self.events.get(wid)
            if missing and w["zone"] is not None:
                if ev is None:
                    ev = self.events[wid] = Event(wid, w["zone"], t, t)
                ev.last_bad_t = t
                ev.missing.update(missing)
                if not ev.alerted and t - ev.start_t >= self.cfg.alert_after_s:
                    ev.alerted, ev.alert_t = True, t
                    alerts.append(Alert(wid, w["zone"], sorted(ev.missing), ev.start_t, t, frame_idx, tuple(w["box"])))
            elif ev is not None and t - ev.last_bad_t > self.cfg.grace_s:
                self._close(wid)
        for wid in list(self.events):            # workers no longer tracked
            if t - self.last_seen.get(wid, t) > self.cfg.track_lost_s:
                self._close(wid)
        return alerts

    def _close(self, wid):
        ev = self.events.pop(wid)
        self.closed.append(ev)

    def finish(self):
        for wid in list(self.events):
            self._close(wid)
        return self.closed
