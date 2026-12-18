"""All tunable settings of the monitoring pipeline in one place."""
from dataclasses import dataclass, field

CLASSES = ["person", "helmet", "no_helmet", "vest", "no_vest"]
PERSON, HELMET, NO_HELMET, VEST, NO_VEST = range(5)


@dataclass
class Config:
    # detection
    imgsz: int = 640
    person_conf: float = 0.10      # low: ByteTrack uses low-confidence boxes in its second matching round
    ppe_conf: float = 0.25         # helmet / no_helmet / vest / no_vest boxes used for association
    track_conf: float = 0.25       # a new track starts only from a box at least this confident

    # PPE-to-person association (all fractions of the person box)
    min_containment: float = 0.5   # share of the PPE box that must lie inside the (expanded) person box
    head_band: tuple = (0.0, 0.40)  # helmet centre must be in the top 40% of the person box
    torso_band: tuple = (0.10, 0.85)
    head_expand_top: float = 0.15  # person box extended upwards (helmets often stick out above it)

    # temporal smoothing per worker
    window: int = 15               # last N frames of observations (0.6 s at 25 fps)
    min_known: int = 4             # fewer known observations in the window -> status "unknown"
    bad_ratio: float = 0.6         # >= 60% "missing" votes -> missing
    ok_ratio: float = 0.4          # <= 40% "missing" votes -> ok (in between: keep previous status = hysteresis)
    unknown_is_violation: bool = False   # no helmet / vest seen at all (e.g. head out of view) is NOT a violation

    # violation timer and alerts
    alert_after_s: float = 3.0     # violation must last this long inside a danger zone
    grace_s: float = 1.0           # gaps shorter than this do not end an event (flicker, short occlusion)
    track_lost_s: float = 2.0      # an unseen worker's open event is closed after this long

    # tracking (ByteTrack via supervision)
    lost_track_buffer: int = 50    # frames a lost track is kept (2 s at 25 fps)
    match_thresh: float = 0.8

    # privacy
    head_blur_frac: float = 0.25   # top 25% of every person box is blurred in stored snapshots
    extra: dict = field(default_factory=dict)
