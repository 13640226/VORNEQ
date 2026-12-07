"""MUSIC-STUDIO-01: MusicXML export with round-trip verification."""
import dataclasses
from unittest import skipUnless

from django.test import SimpleTestCase

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.errors import ComposerError
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import (MusicXMLError, export_musicxml, parse_notes,
                                                   validate_musicxml)
from apps.ai_core.music_composer.scales import KEYS

try:
    import music21
except ImportError:          # optional, independent third-party parser (dev only)
    music21 = None


def score(key="C major", style="pop", bars=8, seed=1, meter=4):
    return compose(cm.ComposeSpec(key, style, 100, bars, seed=seed, meter=meter))


def replace_track(s, index, **changes):
    tracks = list(s.tracks)
    tracks[index] = dataclasses.replace(tracks[index], **changes)
    return dataclasses.replace(s, tracks=tuple(tracks))


class MusicXMLExportTests(SimpleTestCase):
    def test_every_style_key_and_meter_round_trips(self):
        for style in cm.STYLES:
            for key in KEYS:
                for meter in (3, 4):
                    with self.subTest(style=style, key=key, meter=meter):
                        s = score(key, style, 4, 7, meter)
                        self.assertTrue(validate_musicxml(export_musicxml(s), s))

    def test_midi_compatibility_same_inputs(self):
        s = score()
        self.assertTrue(export_midi(s))
        self.assertTrue(export_musicxml(s))
        micro = replace_track(s, 0, notes=(dataclasses.replace(s.tracks[0].notes[0], cents=10),)
                              + s.tracks[0].notes[1:])
        for writer in (export_midi, export_musicxml):
            with self.subTest(writer=writer.__name__), self.assertRaises(ComposerError):
                writer(micro)

    def test_deterministic(self):
        s = score(bars=16)
        self.assertEqual(export_musicxml(s, title="T"), export_musicxml(s, title="T"))

    def test_note_across_barline_is_tied_and_restored(self):
        s = score(bars=2)
        long_note = cm.Note(pitch=61, velocity=77, start_tick=3 * 480, dur_tick=3 * 480)  # crosses bar 1->2
        s = replace_track(s, 0, notes=(long_note,))
        x = export_musicxml(s)
        self.assertIn(b'<tie type="start"/>', x)
        self.assertIn(b'<tie type="stop"/>', x)
        self.assertEqual(parse_notes(x)[0]["P1"], [(1440, 61, 1440, 77)])

    def test_chords_and_overlapping_voices(self):
        s = score(bars=1)
        notes = (cm.Note(60, 80, 0, 960), cm.Note(64, 80, 0, 960), cm.Note(67, 70, 0, 1920),
                 cm.Note(72, 90, 480, 480))
        x = export_musicxml(replace_track(s, 0, notes=notes))
        self.assertIn(b"<chord/>", x)
        self.assertIn(b"<backup>", x)
        self.assertEqual(parse_notes(x)[0]["P1"], sorted((n.start_tick, n.pitch, n.dur_tick, n.velocity)
                                                          for n in notes))

    def test_percussion_keeps_exact_drum_keys(self):
        s = score()
        drums = next(i for i, t in enumerate(s.tracks) if t.percussion)
        x = export_musicxml(s)
        self.assertIn(b"<unpitched>", x)
        expected = sorted((n.start_tick, n.pitch, n.dur_tick, n.velocity) for n in s.tracks[drums].notes)
        self.assertEqual(parse_notes(x)[0][f"P{drums + 1}"], expected)

    def test_flat_keys_spell_with_flats(self):
        x = export_musicxml(score("Eb major"))
        self.assertIn(b"<fifths>-3</fifths>", x)
        self.assertIn(b"<alter>-1</alter>", x)
        self.assertNotIn(b"<alter>1</alter>", x)

    def test_tampering_is_detected(self):
        s = score()
        x = export_musicxml(s)
        for old, new in ((b"<duration>", b"<duration>1"), (b"<octave>4</octave>", b"<octave>5</octave>"),
                         (b'dynamics="', b'dynamics="1')):
            with self.subTest(change=old), self.assertRaises(MusicXMLError):
                validate_musicxml(x.replace(old, new, 1), s)

    def test_doctype_and_entities_refused(self):
        x = export_musicxml(score())
        bad = x.replace(b"<score-partwise", b'<!DOCTYPE x [<!ENTITY e "y">]><score-partwise', 1)
        with self.assertRaisesMessage(MusicXMLError, "MUSICXML_DECLARATION"):
            parse_notes(bad)

    def test_utf16_and_other_non_generated_encodings_refused(self):
        x = export_musicxml(score())
        with self.assertRaises(MusicXMLError):
            parse_notes(x.decode("utf-8").encode("utf-16"))

    def test_timeline_and_instrument_metadata_tampering_refused(self):
        s = score()
        x = export_musicxml(s)
        for old, new in ((b"<mode>major</mode>", b"<mode>minor</mode>"),
                         (b"<midi-channel>1</midi-channel>", b"<midi-channel>2</midi-channel>"),
                         (b"<sound tempo=\"100\"/>", b"<sound tempo=\"101\"/>")):
            with self.subTest(field=old):
                self.assertIn(old, x)
                with self.assertRaises(MusicXMLError):
                    validate_musicxml(x.replace(old, new, 1), s)

    def test_title_is_escaped(self):
        x = export_musicxml(score(), title="A & <B>")
        self.assertIn(b"<work-title>A &amp; &lt;B&gt;</work-title>", x)

    @skipUnless(music21 is not None, "music21 not installed (optional cross-check)")
    def test_independent_parser_agrees(self):
        for key, style, meter in (("C major", "pop", 4), ("Eb major", "jazz", 4), ("F# minor", "classical", 3)):
            s = score(key, style, 8, 3, meter)
            parsed = music21.converter.parseData(export_musicxml(s).decode(), format="musicxml")
            heads = 0
            for part in parsed.parts:
                for n in part.recurse().notes:
                    if n.tie is None or n.tie.type == "start":
                        heads += len(n.notes) if n.isChord else 1
            self.assertEqual(heads, sum(len(t.notes) for t in s.tracks))
