"""Unit tests for the parts that do not need a model: association, zones, smoothing, violation timer.
Run: python -m pytest tests -q   (or: python tests/test_logic.py)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ppe_monitor.association import associate, status_of
from ppe_monitor.config import Config, HELMET, NO_HELMET, NO_VEST, VEST
from ppe_monitor.violations import Smoother, ViolationTracker
from ppe_monitor.zones import Zone, zone_of

CFG = Config()


def test_helmet_goes_to_its_own_person():
    p = [(0, 0, 100, 300)]
    a = associate(p, [(HELMET, 0.9, (30, -10, 70, 30)), (VEST, 0.8, (20, 80, 80, 180))], CFG)
    assert status_of(a[0]["head"]) == "ok" and status_of(a[0]["torso"]) == "ok"


def test_overlapping_workers_head_band_and_centre_decide():
    # two workers overlap; helmet A is inside both boxes but sits on A's head line and centre
    pa, pb = (0, 0, 100, 300), (60, 40, 160, 340)
    helmet_a = (HELMET, 0.9, (30, 0, 70, 35))        # inside A fully, overlaps B's box only partly
    no_helmet_b = (NO_HELMET, 0.9, (90, 40, 130, 75))
    a = associate([pa, pb], [helmet_a, no_helmet_b], CFG)
    assert a[0]["head"][0] == HELMET and a[1]["head"][0] == NO_HELMET


def test_vest_on_head_line_is_not_a_helmet_slot():
    a = associate([(0, 0, 100, 300)], [(NO_VEST, 0.9, (10, 250, 90, 299))], CFG)   # too low for a torso
    assert a[0]["torso"] is None


def test_one_item_per_slot():
    a = associate([(0, 0, 100, 300)], [(HELMET, 0.9, (30, 0, 70, 30)), (NO_HELMET, 0.5, (32, 2, 70, 32))], CFG)
    assert a[0]["head"][0] == HELMET


def test_zone_uses_feet():
    z = [Zone("Z1", [[0, 200], [100, 200], [100, 400], [0, 400]])]
    assert zone_of((10, 0, 50, 250), z) == "Z1"       # feet at y=250 inside
    assert zone_of((10, 0, 50, 150), z) is None       # feet at y=150 outside


def test_smoother_ignores_single_flicker():
    s = Smoother(CFG)
    states = [s.update(v) for v in ["ok"] * 10 + ["bad"] + ["ok"] * 5]
    assert "missing" not in states


def test_one_alert_per_event_after_3s_with_grace():
    vt = ViolationTracker(CFG)
    fps, alerts = 25, []
    for i in range(int(10 * fps)):               # 10 s of violation inside a zone, with a 0.4 s gap at 2 s
        t = i / fps
        missing = not (2.0 <= t < 2.4)
        w = {"id": 7, "box": (0, 0, 10, 10), "zone": "Z1", "helmet": "missing" if missing else "ok", "vest": "ok"}
        alerts += vt.update(t, i, [w])
    assert len(alerts) == 1
    assert abs(alerts[0].alert_t - 3.0) < 1e-6      # gap shorter than grace did not restart the timer
    assert alerts[0].missing == ["helmet"]


def test_new_event_after_long_compliant_gap():
    vt = ViolationTracker(CFG)
    fps, alerts = 25, []
    for i in range(int(12 * fps)):               # 4 s bad, 3 s ok, 4 s bad -> two events, two alerts
        t = i / fps
        missing = t < 4 or t >= 7
        w = {"id": 1, "box": (0, 0, 10, 10), "zone": "Z1", "helmet": "missing" if missing else "ok", "vest": "ok"}
        alerts += vt.update(t, i, [w])
    assert len(alerts) == 2


def test_no_alert_outside_zone_or_below_threshold():
    vt = ViolationTracker(CFG)
    alerts = []
    for i in range(250):
        t = i / 25
        w = {"id": 1, "box": (0, 0, 10, 10), "zone": None, "helmet": "missing", "vest": "missing"}
        alerts += vt.update(t, i, [w])
    for i in range(250, 300):                    # 2 s inside the zone only
        w = {"id": 1, "box": (0, 0, 10, 10), "zone": "Z1", "helmet": "missing", "vest": "ok"}
        alerts += vt.update(i / 25, i, [w])
    assert alerts == []


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("PASS", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(1 if fails else 0)
