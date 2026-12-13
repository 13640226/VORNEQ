"""Step sequencer contract (acid, rolling bass, arpeggiated and drum patterns).

A StepPattern is pure data. `expand` turns it into NoteEvents deterministically:
probability uses an integer SplitMix64 stream seeded explicitly, so the same
pattern, seed and range always produce byte-identical events.

Parameter locks name abstract parameters (registry param ids); turning them
into CC or synth parameters is an adapter/renderer concern.
"""
from .immutable import ContractMeta, sealed_dataclass
from fractions import Fraction

from .errors import CoreError, boolean, integer, require, tuple_of
from .events import MusicEvent, NoteEvent
from .ids import record_id, slug
from .limits import MAX_LOCKS_PER_STEP, MAX_NOTES, MAX_PATTERN_REPEATS, MAX_STEPS
from .pitch import SoundingPitch
from .time import EXTENDED_POLICY, MusicTime, ZERO, music_time

_MASK = (1 << 64) - 1


def splitmix64(state):
    """Return (next_state, value). Pure integer arithmetic, platform independent."""
    state = (state + 0x9E3779B97F4A7C15) & _MASK
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
    return state, z ^ (z >> 31)


@sealed_dataclass
class ParameterLock(metaclass=ContractMeta):
    param_id: str
    value: int

    def __post_init__(self):
        record_id(self.param_id, "param", "STEP_LOCK_INVALID")
        integer(self.value, -1_000_000, 1_000_000, "STEP_LOCK_INVALID")


@sealed_dataclass
class Step(metaclass=ContractMeta):
    """`gate_permille` is note length as a share of the step (1..4000, so ties
    across up to four steps are allowed). `slide` legato-connects to the next
    sounding step. A step without pitch is a rest that may still carry locks."""
    pitch: object = None
    velocity: int = 100
    gate_permille: int = 500
    accent: bool = False
    slide: bool = False
    probability_permille: int = 1000
    locks: tuple = ()

    def __post_init__(self):
        require(self.pitch is None or type(self.pitch) is SoundingPitch, "STEP_INVALID")
        integer(self.velocity, 1, 127, "STEP_INVALID")
        integer(self.gate_permille, 1, 4000, "STEP_INVALID")
        boolean(self.accent, "STEP_INVALID")
        boolean(self.slide, "STEP_INVALID")
        integer(self.probability_permille, 0, 1000, "STEP_INVALID")
        tuple_of(self.locks, ParameterLock, MAX_LOCKS_PER_STEP, "STEP_INVALID")
        ids = [l.param_id for l in self.locks]
        require(ids == sorted(set(ids)), "STEP_LOCKS_ORDER")


@sealed_dataclass
class StepPattern(metaclass=ContractMeta):
    pattern_id: str
    step_length: MusicTime
    steps: tuple
    swing_permille: int = 0            # delay of every second step, share of a step (0..500)
    accent_velocity: int = 127
    root_relative: bool = False        # pitches are offsets from a chord root at expansion

    def __post_init__(self):
        record_id(self.pattern_id, "pattern", "PATTERN_INVALID")
        music_time(self.step_length, "PATTERN_INVALID")
        require(self.step_length != ZERO, "PATTERN_INVALID")
        tuple_of(self.steps, Step, MAX_STEPS, "PATTERN_INVALID", 1)
        integer(self.swing_permille, 0, 500, "PATTERN_INVALID")
        integer(self.accent_velocity, 1, 127, "PATTERN_INVALID")
        boolean(self.root_relative, "PATTERN_INVALID")

    def length(self):
        return MusicTime.from_fraction(self.step_length.fraction() * len(self.steps), EXTENDED_POLICY)


def expand(pattern, start, repeats, seed, transpose_centicents=0):
    """Expand into NoteEvent MusicEvents. Deterministic for (pattern, start, repeats, seed)."""
    require(type(pattern) is StepPattern, "PATTERN_INVALID")
    music_time(start, "PATTERN_INVALID")
    integer(repeats, 1, MAX_PATTERN_REPEATS, "PATTERN_INVALID")
    integer(seed, 0, _MASK, "PATTERN_INVALID")
    integer(transpose_centicents, -1_270_000, 1_270_000, "PATTERN_INVALID")
    step = pattern.step_length.fraction()
    swing = step * pattern.swing_permille / 1000
    out = []
    state = seed
    n = len(pattern.steps)
    for r in range(repeats):
        for i, s in enumerate(pattern.steps):
            state, value = splitmix64(state)
            if s.pitch is None:
                continue
            if s.probability_permille < 1000 and value % 1000 >= s.probability_permille:
                continue
            pos = start.fraction() + step * (r * n + i) + (swing if i % 2 == 1 else 0)
            gate = step * s.gate_permille / 1000
            if s.slide:
                gate = max(gate, step)
            vel = pattern.accent_velocity if s.accent else s.velocity
            pitch = SoundingPitch.from_fraction(Fraction(s.pitch.centicents + transpose_centicents))
            g = _grid(gate)
            require(g > 0, "PATTERN_GATE_TOO_SHORT")
            out.append(MusicEvent(MusicTime.from_fraction(_grid(pos), EXTENDED_POLICY),
                                  NoteEvent(pitch, MusicTime.from_fraction(g, EXTENDED_POLICY), vel)))
            require(len(out) <= MAX_NOTES, "PATTERN_NOTE_BUDGET")
    return tuple(sorted(out, key=MusicEvent.sort_key))


def _grid(f):
    """Snap to the extended policy grid (floor) so swing/gate stay representable."""
    base = EXTENDED_POLICY.base
    return Fraction((f * base).__floor__(), base)
