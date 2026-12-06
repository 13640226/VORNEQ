"""Independent FIX-01 regression: exact pitch, source order and lossless projection."""
import hashlib
import unittest
from dataclasses import replace
from fractions import Fraction
from unittest.mock import patch

from apps.ai_core.music_core import *
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.compat import from_c01, to_c01
from apps.ai_core.music_composer import ComposeSpec, compose
from apps.ai_core.tests.test_music_core_v2 import score, track, note, T, PROV


class Fix01Tests(unittest.TestCase):
    def test_exact_ninth_and_quantization(self):
        p = SoundingPitch.from_semitones(Fraction(60) + Fraction(1, 9))
        self.assertEqual(p.centicents, Fraction(5410000, 9))
        self.assertEqual(p.fixed_centicents(), (601111, Fraction(-1, 9)))
        self.assertEqual(loads(dumps(p)), p)
        self.assertEqual(p.nearest_midi(), (60, Fraction(10000, 9)))
        self.assertNotEqual(p, SoundingPitch(601111))

    def test_invalid_rational(self):
        for args in ((2, 2), (1, 10001), (True, 1), (1, True), (-1, 2), (12800000, 3)):
            with self.subTest(args=args), self.assertRaises(CoreError):
                SoundingPitch(*args)

    def test_exact_tuning_entry_and_hint(self):
        k = NotatedPitch("E", 4, "vorneq:accidental:koron")
        profile = TuningProfile("vorneq:tuning:synthetic", "TABLE",
            (TuningEntry("E", k.accidental_id, -10000, offset_denominator=9),))
        self.assertEqual(profile.resolve(k).centicents, 640000 - Fraction(10000, 9))
        self.assertEqual(loads(dumps(profile)), profile)
        hint = replace(k, alter_hint_centicents=-10000, alter_hint_denominator=9)
        self.assertEqual(EQUAL_TEMPERAMENT.resolve(hint).centicents, 640000 - Fraction(10000, 9))

    def test_bank_program_order_roundtrip(self):
        events = (MusicEvent(ZERO, ControlEvent(0, 1), 0),
                  MusicEvent(ZERO, ControlEvent(32, 2), 1),
                  MusicEvent(ZERO, ProgramEvent(5), 2),
                  replace(note(ZERO, 60), source_sequence=3))
        self.assertEqual(tuple(sorted(events, key=MusicEvent.sort_key)), events)
        sc = score(tracks=(track(events=events),))
        self.assertEqual(loads(dumps(sc)).tracks[0].events, events)

    def test_mixed_unsequenced_refused(self):
        with self.assertRaises(CoreError):
            score(tracks=(track(events=(MusicEvent(ZERO, ControlEvent(0, 1)),
                MusicEvent(ZERO, ProgramEvent(5)))),))
        with self.assertRaises(CoreError):
            score(tracks=(track(events=(MusicEvent(ZERO, ControlEvent(0, 1), 0),
                MusicEvent(ZERO, ProgramEvent(5)))),))

    def test_duplicate_sequence_refused(self):
        with self.assertRaises(CoreError):
            score(tracks=(track(events=(MusicEvent(ZERO, ControlEvent(0, 1), 0),
                MusicEvent(T(1), ProgramEvent(5), 0))),))

    def test_performed_requires_order(self):
        live = Provenance("LIVE_PERFORMANCE", OwnerRef("user", "u1"), "synthetic")
        for evs in ((note(ZERO, 60),), (replace(note(ZERO, 60), source_sequence=1),
                    replace(note(T(1), 60), source_sequence=0))):
            with self.assertRaises(CoreError):
                score(tracks=(track(events=evs, source_of_truth="PERFORMED", provenance=live),))

    def test_lossless_c01_voice_and_extra_fields(self):
        original = from_c01(compose(ComposeSpec(bars=2)))
        tr = original.tracks[0]
        changed = replace(tr, instrument=replace(tr.instrument, voice_id="vorneq:voice:example"))
        for bad in (replace(original, tracks=(changed,) + original.tracks[1:]),
                    replace(original, title="Other title"),
                    replace(original, genre_ids=("vorneq:genre:pop",))):
            with self.assertRaises(CoreError):
                to_c01(bad)

    def test_fast_serializer_equals_reference(self):
        s = score(tracks=(track(events=(replace(note(ZERO, 60), source_sequence=0),
            replace(note(T(1), 64), payload=NoteEvent(SoundingPitch(5401000, 9), T(1), 65))),),))
        fast = dumps(s)
        with patch.object(serialize, "_fast_plain_note", return_value=False):
            self.assertEqual(dumps(s), fast)
            self.assertEqual(loads(fast), s)
        self.assertEqual(hashlib.sha256(fast).hexdigest(), digest(s))

    def test_integer_grid_and_fraction_reference(self):
        for ppq in (480, 960):
            for tick in range(1000):
                self.assertEqual(MusicTime.of(tick, ppq).fraction(), Fraction(tick, ppq))
