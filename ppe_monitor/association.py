"""PPE-to-person association with a bounding-box overlap rule.

Plain idea: a helmet belongs to the person whose box contains it AND whose head area it sits in; a vest belongs to
the person whose torso area it sits in. Each person gets at most one head item (helmet or no_helmet) and one torso
item (vest or no_vest); each item goes to at most one person (greedy, best score first).

Score for item i and person p:
    containment = area(i inside p') / area(i)          p' = person box extended upwards by head_expand_top
    0 if containment < min_containment, or the item centre is outside the head / torso band of p
    else containment * (0.5 + 0.5 * centredness)      centredness = 1 at the person's vertical centre line, 0 at the edge

Why the extra terms: when workers stand close together, a helmet can lie inside two person boxes. Containment alone
cannot separate them; the band (head must be near the top of the box) and centredness (a head is near the middle of
its own body) pick the right one in most cases. It still fails when one person is mostly hidden behind another
(their box is mostly the front person's body): see the error analysis.
"""
import numpy as np

from .config import Config, HELMET, NO_HELMET, VEST, NO_VEST

HEAD_ITEMS, TORSO_ITEMS = (HELMET, NO_HELMET), (VEST, NO_VEST)


def _inter(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def pair_score(item_box, item_cls, person_box, cfg: Config):
    px1, py1, px2, py2 = person_box
    pw, ph = px2 - px1, py2 - py1
    if pw <= 0 or ph <= 0:
        return 0.0
    expanded = (px1, py1 - cfg.head_expand_top * ph, px2, py2)
    area = max(1e-9, (item_box[2] - item_box[0]) * (item_box[3] - item_box[1]))
    cont = _inter(item_box, expanded) / area
    if cont < cfg.min_containment:
        return 0.0
    cx, cy = (item_box[0] + item_box[2]) / 2, (item_box[1] + item_box[3]) / 2
    rel_y, rel_x = (cy - py1) / ph, (cx - px1) / pw
    lo, hi = cfg.head_band if item_cls in HEAD_ITEMS else cfg.torso_band
    if item_cls in HEAD_ITEMS:
        lo -= cfg.head_expand_top          # a helmet centre may be slightly above the person box
    if not lo <= rel_y <= hi:
        return 0.0
    centred = max(0.0, 1.0 - 2.0 * abs(rel_x - 0.5))
    return cont * (0.5 + 0.5 * centred)


def associate(person_boxes, items, cfg: Config):
    """person_boxes: list of xyxy. items: list of (cls, conf, xyxy) for PPE classes.

    Returns a list (one per person) of dicts {"head": (cls, conf) or None, "torso": (cls, conf) or None}.
    """
    out = [{"head": None, "torso": None} for _ in person_boxes]
    cand = []
    for i, (c, conf, box) in enumerate(items):
        if c not in HEAD_ITEMS + TORSO_ITEMS:
            continue
        for p, pb in enumerate(person_boxes):
            s = pair_score(box, c, pb, cfg)
            if s > 0:
                cand.append((s * conf, i, p))
    used = set()
    for s, i, p in sorted(cand, key=lambda t: -t[0]):
        if i in used:
            continue
        c, conf, _ = items[i]
        slot = "head" if c in HEAD_ITEMS else "torso"
        if out[p][slot] is None:
            out[p][slot] = (c, float(conf))
            used.add(i)
    return out


def status_of(slot_value):
    """'ok' (helmet / vest), 'bad' (no_helmet / no_vest) or None (nothing associated)."""
    if slot_value is None:
        return None
    return "ok" if slot_value[0] in (HELMET, VEST) else "bad"


def boxes_to_arrays(boxes):
    return np.asarray(boxes, dtype=float).reshape(-1, 4)
