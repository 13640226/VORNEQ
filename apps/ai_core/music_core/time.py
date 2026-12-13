"""Rational musical time, tempo and meter maps, and the four-clock contract.

Clocks are never mixed implicitly:
  MusicTime       exact rational position in quarter notes (score, persisted)
  monotonic ns    live performance, from the local bridge, never persisted as score
  sample frame    audio, integer frames at an explicit sample rate
  UTC             audit only (see ownership.Provenance)
Conversions go only through TempoMap (music <-> seconds) and SyncPoint.

No float is accepted or produced anywhere in this module.
"""
from .immutable import ContractMeta, sealed_dataclass
from fractions import Fraction
from math import gcd
from types import MappingProxyType

from .errors import CoreError, integer, require, tuple_of
from .limits import (DEFAULT_TIME_BASE, MAX_BPM_MILLI, MAX_KEY_POINTS, MAX_LENGTH_QUARTERS,
                     MAX_METER_POINTS, MAX_SAMPLE_RATE, MAX_TEMPO_POINTS, MAX_TIME_BASE,
                     MIN_BPM_MILLI)
from .ids import ascii_label, optional_id

NS_PER_SECOND = 1_000_000_000
_MAX_TIME_NUMERATOR = MAX_LENGTH_QUARTERS * MAX_TIME_BASE


@sealed_dataclass
class TimePolicy(metaclass=ContractMeta):
    """Extensible rule for which rational positions are representable.

    A position num/den (quarters) is valid when `base % den == 0`. Policies must
    keep exact PPQ 480 and 960 (base % 960 == 0) so C01 and C02B stay lossless.
    """
    policy_id: str
    base: int

    def __post_init__(self):
        ascii_label(self.policy_id, "TIME_POLICY_INVALID")
        integer(self.base, 960, MAX_TIME_BASE, "TIME_POLICY_INVALID")
        require(self.base % 960 == 0 and self.base % DEFAULT_TIME_BASE == 0, "TIME_POLICY_INVALID")


DEFAULT_POLICY = TimePolicy("rational-20160", DEFAULT_TIME_BASE)
EXTENDED_POLICY = TimePolicy("rational-2882880", MAX_TIME_BASE)   # adds 11- and 13-tuplets
POLICIES = MappingProxyType({p.policy_id: p for p in (DEFAULT_POLICY, EXTENDED_POLICY)})


def policy(policy_id):
    p = POLICIES.get(policy_id) if type(policy_id) is str else None
    require(p is not None, "TIME_POLICY_UNKNOWN")
    return p


@sealed_dataclass
class MusicTime(metaclass=ContractMeta):
    """Non-negative exact position or duration in quarter notes, always reduced."""
    num: int
    den: int

    def __post_init__(self):
        n, d = self.num, self.den
        if type(n) is not int or not 0 <= n <= _MAX_TIME_NUMERATOR or type(d) is not int or not 1 <= d <= MAX_TIME_BASE:
            raise CoreError("TIME_INVALID")
        if d != 1:
            if (n & 1 == 0) if d in (2, 4, 8) else (gcd(n, d) != 1):
                raise CoreError("TIME_NOT_REDUCED")
            if MAX_TIME_BASE % d:
                raise CoreError("TIME_DENOMINATOR")
        if n > MAX_LENGTH_QUARTERS * d:
            raise CoreError("TIME_RANGE")

    @staticmethod
    def of(num, den=1, time_policy=DEFAULT_POLICY):
        if type(num) is not int or not 0 <= num <= _MAX_TIME_NUMERATOR or type(den) is not int or not 1 <= den <= MAX_TIME_BASE:
            raise CoreError("TIME_INVALID")
        if type(time_policy) is not TimePolicy:
            raise CoreError("TIME_POLICY_INVALID")
        # These exact integer cases are equivalent to gcd reduction.
        # All input and policy type checks above and constructor checks below remain.
        if den == 1 or num == 0:
            den = 1
        elif num != 1:
            if den == 4:
                remainder = num & 3
                if remainder == 0:
                    num, den = num >> 2, 1
                elif remainder == 2:
                    num, den = num >> 1, 2
            else:
                d = gcd(num, den)
                if d != 1:
                    num, den = num // d, den // d
        if time_policy.base % den:
            raise CoreError("TIME_DENOMINATOR")
        return MusicTime(num, den)

    @staticmethod
    def from_fraction(f, time_policy=DEFAULT_POLICY):
        require(type(f) is Fraction and f >= 0, "TIME_INVALID")
        require(type(time_policy) is TimePolicy, "TIME_POLICY_INVALID")
        require(time_policy.base % f.denominator == 0, "TIME_DENOMINATOR")
        return MusicTime(f.numerator, f.denominator)

    @staticmethod
    def from_ticks(ticks, ppq):
        integer(ppq, 1, MAX_TIME_BASE, "TIME_PPQ")
        integer(ticks, 0, MAX_LENGTH_QUARTERS * ppq, "TIME_INVALID")
        return MusicTime.from_fraction(Fraction(ticks, ppq), POLICIES["rational-2882880"])

    def fraction(self):
        return Fraction(self.num, self.den)

    def to_ticks(self, ppq):
        """Exact conversion; raises if this position is not on the PPQ grid."""
        integer(ppq, 1, MAX_TIME_BASE, "TIME_PPQ")
        q = self.num * ppq
        require(q % self.den == 0, "TIME_NOT_ON_GRID")
        return q // self.den

    def to_ticks_rounded(self, ppq):
        """Round half-even to the PPQ grid; returns (ticks, error_fraction_quarters)."""
        integer(ppq, 1, MAX_TIME_BASE, "TIME_PPQ")
        exact = self.fraction() * ppq
        ticks = round(exact)
        return ticks, (Fraction(ticks) - exact) / ppq

    def conforms(self, time_policy):
        return time_policy.base % self.den == 0

    def __add__(self, other):
        require(type(other) is MusicTime, "TIME_INVALID")
        return MusicTime.from_fraction(self.fraction() + other.fraction(), EXTENDED_POLICY)

    def __sub__(self, other):
        require(type(other) is MusicTime, "TIME_INVALID")
        f = self.fraction() - other.fraction()
        require(f >= 0, "TIME_NEGATIVE")
        return MusicTime.from_fraction(f, EXTENDED_POLICY)

    def __lt__(self, other):
        return self.num * other.den < other.num * self.den

    def __le__(self, other):
        return self.num * other.den <= other.num * self.den

    def __gt__(self, other):
        return self.num * other.den > other.num * self.den

    def __ge__(self, other):
        return self.num * other.den >= other.num * self.den

    def sort_key(self):
        return Fraction(self.num, self.den)


ZERO = MusicTime(0, 1)


def music_time(value, code="TIME_INVALID"):
    if type(value) is not MusicTime:
        raise CoreError(code)
    return value


@sealed_dataclass
class TempoPoint(metaclass=ContractMeta):
    at: MusicTime
    bpm_milli: int          # beats (quarters) per minute x 1000

    def __post_init__(self):
        music_time(self.at, "TEMPO_INVALID")
        integer(self.bpm_milli, MIN_BPM_MILLI, MAX_BPM_MILLI, "TEMPO_INVALID")


@sealed_dataclass
class TempoMap(metaclass=ContractMeta):
    points: tuple

    def __post_init__(self):
        tuple_of(self.points, TempoPoint, MAX_TEMPO_POINTS, "TEMPO_MAP_INVALID", 1)
        require(self.points[0].at == ZERO, "TEMPO_MAP_START")
        for a, b in zip(self.points, self.points[1:]):
            require(a.at < b.at, "TEMPO_MAP_ORDER")

    def seconds_at(self, t):
        """Exact elapsed seconds (Fraction) from position 0 to t."""
        music_time(t)
        target = t.fraction()
        total = Fraction(0)
        pts = self.points
        for i, p in enumerate(pts):
            start = p.at.fraction()
            if start >= target:
                break
            end = pts[i + 1].at.fraction() if i + 1 < len(pts) else target
            span = min(end, target) - start
            total += span * Fraction(60_000, p.bpm_milli)
        return total

    def to_ns(self, t):
        """Floor nanoseconds from position 0 (for scheduling against a monotonic clock)."""
        s = self.seconds_at(t) * NS_PER_SECOND
        return s.numerator // s.denominator

    def to_sample_frame(self, t, sample_rate):
        integer(sample_rate, 1, MAX_SAMPLE_RATE, "SAMPLE_RATE_INVALID")
        s = self.seconds_at(t) * sample_rate
        return s.numerator // s.denominator

    def position_at_seconds(self, seconds, time_policy=EXTENDED_POLICY):
        """Inverse map, snapped down to the policy grid (exact Fraction input)."""
        require(type(seconds) is Fraction and seconds >= 0, "TIME_INVALID")
        elapsed = Fraction(0)
        pts = self.points
        for i, p in enumerate(pts):
            start = p.at.fraction()
            per_quarter = Fraction(60_000, p.bpm_milli)
            if i + 1 < len(pts):
                seg = (pts[i + 1].at.fraction() - start) * per_quarter
                if elapsed + seg <= seconds:
                    elapsed += seg
                    continue
            q = start + (seconds - elapsed) / per_quarter
            snapped = Fraction((q * time_policy.base).__floor__(), time_policy.base)
            return MusicTime.from_fraction(snapped, time_policy)
        raise CoreError("TIME_INVALID")


ALLOWED_METER_DENOMINATORS = (1, 2, 4, 8, 16, 32, 64)


@sealed_dataclass
class MeterPoint(metaclass=ContractMeta):
    """Meter change. `grouping` is optional additive grouping (e.g. 7/8 = 2+2+3)."""
    at: MusicTime
    numerator: int
    denominator: int
    grouping: tuple = ()

    def __post_init__(self):
        music_time(self.at, "METER_INVALID")
        integer(self.numerator, 1, 64, "METER_INVALID")
        require(type(self.denominator) is int and self.denominator in ALLOWED_METER_DENOMINATORS, "METER_INVALID")
        tuple_of(self.grouping, int, 32, "METER_GROUPING")
        if self.grouping:
            for g in self.grouping:
                integer(g, 1, 64, "METER_GROUPING")
            require(sum(self.grouping) == self.numerator, "METER_GROUPING")

    def bar_length(self):
        return MusicTime.from_fraction(Fraction(4 * self.numerator, self.denominator), EXTENDED_POLICY)


@sealed_dataclass
class MeterMap(metaclass=ContractMeta):
    points: tuple

    def __post_init__(self):
        tuple_of(self.points, MeterPoint, MAX_METER_POINTS, "METER_MAP_INVALID", 1)
        require(self.points[0].at == ZERO, "METER_MAP_START")
        for a, b in zip(self.points, self.points[1:]):
            require(a.at < b.at, "METER_MAP_ORDER")
            span = b.at.fraction() - a.at.fraction()
            require(span % a.bar_length().fraction() == 0, "METER_CHANGE_NOT_ON_BAR")


@sealed_dataclass
class KeyPoint(metaclass=ContractMeta):
    """Key or mode change. `label` keeps the source text (e.g. C01 "A minor");
    `mode_id` optionally references a registry mode (e.g. a Persian dastgah)."""
    at: MusicTime
    label: str
    mode_id: object = None

    def __post_init__(self):
        music_time(self.at, "KEY_INVALID")
        ascii_label(self.label, "KEY_INVALID")
        optional_id(self.mode_id, "mode", "KEY_INVALID")


@sealed_dataclass
class KeyMap(metaclass=ContractMeta):
    points: tuple

    def __post_init__(self):
        tuple_of(self.points, KeyPoint, MAX_KEY_POINTS, "KEY_MAP_INVALID", 1)
        require(self.points[0].at == ZERO, "KEY_MAP_START")
        for a, b in zip(self.points, self.points[1:]):
            require(a.at < b.at, "KEY_MAP_ORDER")


@sealed_dataclass
class SyncPoint(metaclass=ContractMeta):
    """Anchors one musical position to the live and/or audio clock of a session."""
    at: MusicTime
    monotonic_ns: int
    sample_frame: object = None
    sample_rate: object = None

    def __post_init__(self):
        music_time(self.at, "SYNC_INVALID")
        integer(self.monotonic_ns, 0, 2**63 - 1, "SYNC_INVALID")
        require((self.sample_frame is None) == (self.sample_rate is None), "SYNC_INVALID")
        if self.sample_frame is not None:
            integer(self.sample_frame, 0, 2**63 - 1, "SYNC_INVALID")
            integer(self.sample_rate, 1, MAX_SAMPLE_RATE, "SYNC_INVALID")
