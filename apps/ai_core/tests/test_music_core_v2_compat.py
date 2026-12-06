"""MUSIC-CORE-V2 compatibility with C01 (byte-exact MIDI) and C02B (summary only)."""
import hashlib
import unittest
from dataclasses import replace

from apps.ai_core.music_composer import ComposeSpec, compose, export_midi, validate_midi
from apps.ai_core.music_composer.intake_lab import inspect_synthetic
from apps.ai_core.music_composer.scales import KEYS
from apps.ai_core.music_core import (AutomationLane, AutomationPoint, AutomationTarget, CoreError, MusicTime,
                                     NotatedPitch, SoundingPitch, dumps, loads, new_version)
from apps.ai_core.music_core.compat import IntakeSummary, from_c01, from_c02b_receipt, to_c01
from apps.ai_core.tests.test_music_composer_c01 import GOLDEN


class C01CompatibilityTests(unittest.TestCase):
    def test_golden_midi_bytes_unchanged_through_v2(self):
        for style, expected in GOLDEN.items():
            with self.subTest(style=style):
                c01_score = compose(ComposeSpec("A minor", style, 100, 32, 42, 4))
                v2 = from_c01(c01_score)
                back = to_c01(v2)
                self.assertEqual(back, c01_score)
                data = export_midi(back)
                self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
                self.assertEqual(validate_midi(data, c01_score)["sha256"], expected)
                rebuilt = loads(dumps(v2))
                self.assertEqual(rebuilt, v2)
                self.assertEqual(hashlib.sha256(export_midi(to_c01(rebuilt))).hexdigest(), expected)

    def test_exact_round_trip_across_keys_meters_styles(self):
        styles = tuple(GOLDEN)
        for i, key in enumerate(KEYS):
            for meter in (3, 4):
                spec = ComposeSpec(key, styles[i % len(styles)], 40 + i, 6, i, meter)
                s = compose(spec)
                v2 = from_c01(s)
                self.assertEqual(to_c01(v2), s)
                self.assertEqual(v2.meter_map.points[0].numerator, meter)
                self.assertEqual(export_midi(to_c01(v2)), export_midi(s))

    def test_maximum_c01_score_and_versioning(self):
        s = compose(ComposeSpec(bars=256, seed=7))
        v2 = from_c01(s)
        self.assertEqual(to_c01(v2), s)
        a, b = new_version(v2), new_version(from_c01(s))
        self.assertEqual(a.version_id, b.version_id)

    def test_v2_only_content_is_refused_by_c01_bridge(self):
        v2 = from_c01(compose(ComposeSpec(bars=2, seed=5)))
        t0 = v2.tracks[0]
        e0 = t0.events[0]
        micro = replace(e0, payload=replace(e0.payload, sounding=SoundingPitch(e0.payload.sounding.centicents + 1)))
        notated = replace(e0, payload=replace(e0.payload, notated=NotatedPitch("C", 4)))
        lane = AutomationLane("cc1", AutomationTarget("CC", 1), (AutomationPoint(MusicTime(0, 1), 0),))
        for bad_track in (replace(t0, events=(micro,) + t0.events[1:]),
                          replace(t0, events=(notated,) + t0.events[1:]),
                          replace(t0, automation=(lane,))):
            with self.assertRaises(CoreError):
                to_c01(replace(v2, tracks=(bad_track,) + v2.tracks[1:]))
        with self.assertRaises(CoreError):
            to_c01(replace(v2, metadata=()))
        with self.assertRaises(CoreError):
            from_c01("not a score")


class C02BCompatibilityTests(unittest.TestCase):
    def test_validated_receipt_becomes_counts_only(self):
        s = compose(ComposeSpec(bars=8, seed=3))
        data = export_midi(s)
        receipt = inspect_synthetic(data, "midi")
        self.assertEqual(receipt.status, "LAB_VALIDATED")
        summary = from_c02b_receipt(receipt)
        self.assertIsInstance(summary, IntakeSummary)
        v2 = from_c01(s)
        self.assertEqual(summary.notes, sum(len(t.events) for t in v2.tracks))
        self.assertEqual(summary.end, v2.length)
        self.assertEqual(summary.tracks_or_parts, len(v2.tracks) + 1)
        self.assertFalse(summary.publication_allowed)
        with self.assertRaises(CoreError):
            dumps(summary)

    def test_quarantined_receipt_carries_no_structure(self):
        summary = from_c02b_receipt(inspect_synthetic(b"MThd\x00", "midi"))
        self.assertEqual(summary.status, "QUARANTINED")
        self.assertIsNone(summary.format)
        self.assertEqual((summary.notes, summary.tracks_or_parts), (0, 0))
        with self.assertRaises(CoreError):
            IntakeSummary("LAB_VALIDATED", "X", "midi", 1, 1, None, None, True)
        with self.assertRaises(CoreError):
            from_c02b_receipt(object())
