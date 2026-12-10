"""Shared synthetic fixture; no Django imports or database access."""
from apps.ai_core.music_core import (ZERO, InstrumentAssignment, KeyMap, KeyPoint, MeterMap, MeterPoint,
    MusicEvent, MusicTime, NoteEvent, Score, SoundingPitch, TempoMap, TempoPoint, Track)
from apps.ai_core.music_core.ownership import OwnerRef, Provenance

UNICODE_TITLE = "R2 synthetic — فارسی 音楽 🎵"

def make_score(owner_pk, *, tracks=2, notes=64, title=UNICODE_TITLE):
    trs = tuple(Track("t%02d" % k, "Track %d" % k, "vorneq:role:generic", "AUTHORED",
                      InstrumentAssignment(k % 16, k),
                      tuple(MusicEvent(MusicTime.of(i, 4),
                                       NoteEvent(SoundingPitch.from_midi(40 + k * 5, (i % 7) - 3),
                                                 MusicTime.of(1, 8), 1 + (i % 127)))
                            for i in range(notes)))
                for k in range(tracks))
    return Score(title, Provenance("USER_AUTHORED", OwnerRef("user", f"user-{owner_pk}")),
                 MusicTime.of(notes // 4 + 4), TempoMap((TempoPoint(ZERO, 120000),)),
                 MeterMap((MeterPoint(ZERO, 4, 4),)), KeyMap((KeyPoint(ZERO, "C major"),)), trs)
