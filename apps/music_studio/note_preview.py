"""Bounded read-only projection of already verified canonical V2 notes."""
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice

from apps.ai_core.music_core.events import NoteEvent
from apps.ai_core.music_core.limits import CENTICENTS_PER_SEMITONE


PREVIEW_LIMIT = 64


@dataclass(frozen=True, slots=True)
class PreviewNote:
    track: str
    start: str
    duration: str
    pitch: str
    velocity: int


def note_preview(version):
    """First 64 notes in canonical track/event order, not global time order.

    Exact rational quarter-note timing and pitch in semitones above MIDI 0.
    No payload copies beyond the bounded projection; never quantize microtones.
    The caller must provide an owner-authorized, integrity-checked version.
    """
    notes = (
        (track, event) for track in version.score.tracks for event in track.events
        if type(event.payload) is NoteEvent
    )
    return tuple(
        PreviewNote(
            track.name,
            str(Fraction(event.at.num, event.at.den)),
            str(Fraction(event.payload.duration.num, event.payload.duration.den)),
            str(Fraction(event.payload.sounding.numerator,
                         event.payload.sounding.denominator * CENTICENTS_PER_SEMITONE)),
            event.payload.velocity,
        )
        for track, event in islice(notes, PREVIEW_LIMIT)
    )
