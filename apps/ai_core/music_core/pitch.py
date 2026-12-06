"""Fixed-point microtonal pitch.

SoundingPitch   what is heard: exact rational centi-cents (1/100 cent) above MIDI note 0.
                MIDI 60 (middle C) = 600_000. No float anywhere.
NotatedPitch    what is written: step, octave, accidental id (registry, so koron,
                sori and future accidentals are data, not code) and an optional
                explicit alteration hint.
TuningProfile   resolves NotatedPitch -> SoundingPitch, optionally per octave and
                per context (e.g. a dastgah or gusheh id). Koron/sori have no fixed
                size in the core; their size comes from the active profile.
"""
from .immutable import ContractMeta, sealed_dataclass
from fractions import Fraction
from math import gcd
from types import MappingProxyType

from .errors import CoreError, integer, require, tuple_of
from .ids import optional_id, record_id
from .limits import (CENTICENTS_PER_SEMITONE, MAX_ALTER_CENTICENTS, MAX_SOUNDING_CENTICENTS,
                     MAX_TUNING_ENTRIES, MAX_PITCH_DENOMINATOR)

STEPS = ("C", "D", "E", "F", "G", "A", "B")
STEP_SEMITONES = MappingProxyType({"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11})

# Nominal (12-TET reference) alterations for built-in accidentals. A TuningProfile
# may override any of them; koron/sori nominal values are only a fallback.
NOMINAL_ACCIDENTALS = MappingProxyType({
    "vorneq:accidental:natural": 0,
    "vorneq:accidental:sharp": 10_000,
    "vorneq:accidental:flat": -10_000,
    "vorneq:accidental:double-sharp": 20_000,
    "vorneq:accidental:double-flat": -20_000,
    "vorneq:accidental:quarter-sharp": 5_000,
    "vorneq:accidental:quarter-flat": -5_000,
    "vorneq:accidental:sori": 5_000,
    "vorneq:accidental:koron": -5_000,
})


def _ratio(num, den, limit, code, signed=False):
    integer(den, 1, MAX_PITCH_DENOMINATOR, code)
    integer(num, -limit * den if signed else 0, limit * den, code)
    require(gcd(num, den) == 1, code)


@sealed_dataclass
class SoundingPitch(metaclass=ContractMeta):
    """Canonical exact rational centi-cents above MIDI 0; no dual stored value."""
    numerator: int
    denominator: int = 1

    def __post_init__(self):
        if type(self.denominator) is int and self.denominator == 1:
            n = self.numerator
            if type(n) is not int or not 0 <= n <= MAX_SOUNDING_CENTICENTS:
                raise CoreError("PITCH_RANGE")
        else:
            _ratio(self.numerator, self.denominator, MAX_SOUNDING_CENTICENTS, "PITCH_RANGE")

    @staticmethod
    def from_fraction(value):
        require(type(value) is Fraction, "PITCH_RANGE")
        return SoundingPitch(value.numerator, value.denominator)

    @staticmethod
    def from_semitones(value):
        require(type(value) is Fraction, "PITCH_RANGE")
        require(value.denominator <= MAX_PITCH_DENOMINATOR and 0 <= value <= Fraction(MAX_SOUNDING_CENTICENTS, CENTICENTS_PER_SEMITONE), "PITCH_RANGE")
        return SoundingPitch.from_fraction(value * CENTICENTS_PER_SEMITONE)

    @property
    def centicents(self):
        return self.numerator if self.denominator == 1 else Fraction(self.numerator, self.denominator)

    def fixed_centicents(self):
        """Explicit quantization with exact signed error; round half even."""
        exact = self.centicents
        rounded = round(exact)
        return rounded, rounded - exact

    @staticmethod
    def from_midi(note, cents=0):
        if type(note) is not int or not 0 <= note <= 127 or type(cents) is not int or not -99 <= cents <= 99:
            raise CoreError("PITCH_RANGE")
        return SoundingPitch(note * CENTICENTS_PER_SEMITONE + cents * 100)

    def nearest_midi(self):
        exact = self.centicents
        note = min(127, (exact + 5_000) // CENTICENTS_PER_SEMITONE)
        return note, exact - note * CENTICENTS_PER_SEMITONE

    def is_12tet(self):
        return self.denominator == 1 and self.numerator % CENTICENTS_PER_SEMITONE == 0


@sealed_dataclass
class NotatedPitch(metaclass=ContractMeta):
    step: str
    octave: int
    accidental_id: str = "vorneq:accidental:natural"
    alter_hint_centicents: object = None
    alter_hint_denominator: int = 1

    def __post_init__(self):
        require(type(self.step) is str and self.step in STEP_SEMITONES, "NOTATED_PITCH_INVALID")
        integer(self.octave, -1, 9, "NOTATED_PITCH_INVALID")
        record_id(self.accidental_id, "accidental", "NOTATED_PITCH_INVALID")
        if self.alter_hint_centicents is not None:
            _ratio(self.alter_hint_centicents, self.alter_hint_denominator, MAX_ALTER_CENTICENTS, "NOTATED_PITCH_INVALID", signed=True)
        else:
            require(type(self.alter_hint_denominator) is int and self.alter_hint_denominator == 1, "NOTATED_PITCH_INVALID")

    def natural_centicents(self):
        return ((self.octave + 1) * 12 + STEP_SEMITONES[self.step]) * CENTICENTS_PER_SEMITONE


@sealed_dataclass
class TuningEntry(metaclass=ContractMeta):
    """Offset (centi-cents, relative to 12-TET natural of `step`) for one written
    (step, accidental), optionally limited to one octave and/or one context."""
    step: str
    accidental_id: str
    offset_centicents: int
    octave: object = None
    context_id: object = None
    offset_denominator: int = 1

    def __post_init__(self):
        require(type(self.step) is str and self.step in STEP_SEMITONES, "TUNING_INVALID")
        record_id(self.accidental_id, "accidental", "TUNING_INVALID")
        _ratio(self.offset_centicents, self.offset_denominator, MAX_ALTER_CENTICENTS, "TUNING_INVALID", signed=True)
        if self.octave is not None:
            integer(self.octave, -1, 9, "TUNING_INVALID")
        optional_id(self.context_id, "mode", "TUNING_INVALID")

    def key(self):
        return (self.step, self.accidental_id, -2 if self.octave is None else self.octave,
                "" if self.context_id is None else self.context_id)


TUNING_KINDS = ("EQUAL", "TABLE")


@sealed_dataclass
class TuningProfile(metaclass=ContractMeta):
    """EQUAL: 12-TET with nominal accidentals. TABLE: explicit entries, most
    specific match wins (context+octave > context > octave > generic), falling
    back to the nominal accidental value only if `allow_nominal_fallback`."""
    tuning_id: str
    kind: str
    entries: tuple = ()
    allow_nominal_fallback: bool = True
    reference_a4_centicents_offset: int = 0

    def __post_init__(self):
        record_id(self.tuning_id, "tuning", "TUNING_INVALID")
        require(type(self.kind) is str and self.kind in TUNING_KINDS, "TUNING_INVALID")
        tuple_of(self.entries, TuningEntry, MAX_TUNING_ENTRIES, "TUNING_INVALID")
        require(self.kind == "TABLE" or not self.entries, "TUNING_INVALID")
        require(type(self.allow_nominal_fallback) is bool, "TUNING_INVALID")
        integer(self.reference_a4_centicents_offset, -10_000, 10_000, "TUNING_INVALID")
        keys = [e.key() for e in self.entries]
        require(keys == sorted(keys) and len(set(keys)) == len(keys), "TUNING_ENTRIES_ORDER")

    def resolve(self, notated, context_id=None):
        require(type(notated) is NotatedPitch, "TUNING_INVALID")
        optional_id(context_id, "mode", "TUNING_INVALID")
        offset = None
        if self.kind == "TABLE":
            best = -1
            for e in self.entries:
                if e.step != notated.step or e.accidental_id != notated.accidental_id:
                    continue
                if e.octave is not None and e.octave != notated.octave:
                    continue
                if e.context_id is not None and e.context_id != context_id:
                    continue
                score = (2 if e.context_id is not None else 0) + (1 if e.octave is not None else 0)
                if score > best:
                    best, offset = score, Fraction(e.offset_centicents, e.offset_denominator)
        if offset is None:
            if notated.alter_hint_centicents is not None:
                offset = Fraction(notated.alter_hint_centicents, notated.alter_hint_denominator)
            else:
                nominal = NOMINAL_ACCIDENTALS.get(notated.accidental_id)
                require(nominal is not None and (self.kind == "EQUAL" or self.allow_nominal_fallback),
                        "TUNING_UNRESOLVED")
                offset = nominal
        return SoundingPitch.from_fraction(Fraction(notated.natural_centicents() + offset + self.reference_a4_centicents_offset))


EQUAL_TEMPERAMENT = TuningProfile("vorneq:tuning:12-tet", "EQUAL")
