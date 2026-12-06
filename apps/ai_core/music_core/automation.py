"""Automation lanes: parameter curves on MusicTime.

A lane targets an abstract parameter (a MIDI CC, pitch bend, a SoundPatch
parameter id or a mix parameter). Device-specific messages are produced only at
render time by an adapter; the score never stores raw CC bytes for automation.
"""
from .immutable import ContractMeta, sealed_dataclass

from .errors import CoreError, integer, require, tuple_of
from .ids import optional_id, slug
from .time import MusicTime, music_time
from .limits import MAX_AUTOMATION_POINTS

TARGET_KINDS = ("CC", "PITCH_BEND", "PATCH_PARAM", "MIX")
CURVES = ("STEP", "LINEAR", "EXPONENTIAL", "LOGARITHMIC")
MIX_PARAMS = ("gain", "pan", "send-a", "send-b", "mute")


@sealed_dataclass
class AutomationTarget(metaclass=ContractMeta):
    kind: str
    controller: object = None      # CC number for kind CC
    param_id: object = None        # registry param id for PATCH_PARAM
    mix_param: object = None       # one of MIX_PARAMS for MIX

    def __post_init__(self):
        require(type(self.kind) is str and self.kind in TARGET_KINDS, "AUTOMATION_TARGET_INVALID")
        used = (self.controller is not None, self.param_id is not None, self.mix_param is not None)
        if self.kind == "CC":
            require(used == (True, False, False), "AUTOMATION_TARGET_INVALID")
            integer(self.controller, 0, 119, "AUTOMATION_TARGET_INVALID")
        elif self.kind == "PITCH_BEND":
            require(used == (False, False, False), "AUTOMATION_TARGET_INVALID")
        elif self.kind == "PATCH_PARAM":
            require(used == (False, True, False), "AUTOMATION_TARGET_INVALID")
            optional_id(self.param_id, "param", "AUTOMATION_TARGET_INVALID")
        else:
            require(used == (False, False, True) and type(self.mix_param) is str and self.mix_param in MIX_PARAMS, "AUTOMATION_TARGET_INVALID")

    def value_range(self):
        if self.kind == "CC":
            return 0, 127
        if self.kind == "PITCH_BEND":
            return -8192, 8191
        return -1_000_000, 1_000_000       # parameter units are declared by the patch schema


@sealed_dataclass
class AutomationPoint(metaclass=ContractMeta):
    at: MusicTime
    value: int
    curve: str = "LINEAR"          # shape of the segment that starts at this point

    def __post_init__(self):
        music_time(self.at, "AUTOMATION_POINT_INVALID")
        integer(self.value, -1_000_000, 1_000_000, "AUTOMATION_POINT_INVALID")
        require(type(self.curve) is str and self.curve in CURVES, "AUTOMATION_POINT_INVALID")


@sealed_dataclass
class AutomationLane(metaclass=ContractMeta):
    lane_id: str
    target: AutomationTarget
    points: tuple

    def __post_init__(self):
        slug(self.lane_id, "AUTOMATION_LANE_INVALID")
        require(type(self.target) is AutomationTarget, "AUTOMATION_LANE_INVALID")
        tuple_of(self.points, AutomationPoint, MAX_AUTOMATION_POINTS, "AUTOMATION_LANE_INVALID", 1)
        lo, hi = self.target.value_range()
        prev = None
        for p in self.points:
            require(lo <= p.value <= hi, "AUTOMATION_VALUE_RANGE")
            require(prev is None or prev < p.at, "AUTOMATION_ORDER")
            prev = p.at

    def value_at(self, t):
        """Value at t for STEP and LINEAR segments; exact integer (floor) result.
        Other curves are evaluated by the renderer; here they behave as STEP."""
        music_time(t)
        pts = self.points
        if t < pts[0].at:
            return pts[0].value
        for a, b in zip(pts, pts[1:]):
            if a.at <= t < b.at:
                if a.curve != "LINEAR":
                    return a.value
                span = b.at.fraction() - a.at.fraction()
                pos = t.fraction() - a.at.fraction()
                v = a.value + (b.value - a.value) * pos / span
                return v.numerator // v.denominator
        return pts[-1].value


def lanes(value, max_count, code="AUTOMATION_LANES_INVALID"):
    tuple_of(value, AutomationLane, max_count, code)
    ids = [l.lane_id for l in value]
    if ids != sorted(set(ids)):
        raise CoreError(code)
    return value
