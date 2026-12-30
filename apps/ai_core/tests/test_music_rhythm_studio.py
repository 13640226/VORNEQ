"""Rhythm patterns and accompaniment: hand-computed notes and an independent MIDI reader."""
from dataclasses import replace
import unittest

from apps.ai_core.music_composer import export_midi
from apps.ai_core.music_composer.errors import ComposerError
from apps.ai_core.music_composer.musicxml import export_musicxml
from apps.ai_core.music_composer.rhythm_studio import FILLS, KINDS, MAINS, PRESETS, Part, Pattern, Rhythm, arrange
from apps.ai_core.music_composer.models import METERS, TimeSignature, validate_score
from apps.ai_core.music_composer.musicxml import MusicXMLError, validate_musicxml
from apps.ai_core.music_composer.validate import validate_midi
from apps.ai_core.music_core.compat import from_c01, to_c01


def read_midi(data):
    """Small reader without the project's code: (format, division, [(tick, bytes)] per track)."""
    assert data[:8] == b"MThd\0\0\0\6"
    tracks, pos = [], 14
    while pos < len(data):
        assert data[pos:pos + 4] == b"MTrk"
        end = pos + 8 + int.from_bytes(data[pos + 4:pos + 8], "big")
        pos, tick, events = pos + 8, 0, []
        while pos < end:
            delta = 0
            while True:
                byte = data[pos]
                pos += 1
                delta = delta * 128 + byte % 128
                if byte < 128:
                    break
            tick += delta
            size = {0xC: 2, 0xF: 3 + data[pos + 2]}.get(data[pos] >> 4, 3)
            events.append((tick, data[pos:pos + size]))
            pos += size
        assert pos == end and events[-1][1] == b"\xff\x2f\0"
        tracks.append(events)
    return int.from_bytes(data[8:10], "big"), int.from_bytes(data[12:14], "big"), tracks


SIMPLE = Rhythm("Test", "pop", (
    Pattern("Main A", drums=((36, "X.......x......."),), bass="R---5-..8.......", chords="x-......o......."),))


class Helpers(unittest.TestCase):
    def refused(self, text, call, *args, **kw):
        with self.assertRaisesRegex(ComposerError, f"^{text}$"):
            call(*args, **kw)

    def track(self, score, name):
        return [(n.pitch, n.velocity, n.start_tick, n.dur_tick)
                for t in score.tracks if t.name == name for n in t.notes]


class RhythmStudioTests(Helpers):
    def test_hand_computed_bar(self):
        score = arrange(SIMPLE, "C major", 100, (Part("Main A", (0, 4)),))
        self.assertEqual(self.track(score, "Drums"), [(36, 110, 0, 100), (36, 80, 960, 100),
                                                      (36, 110, 1920, 100), (36, 80, 2880, 100)])
        # C: root 36, fifth 43, octave 48. G: root 43, fifth 50, octave 55.
        self.assertEqual(self.track(score, "Bass"), [
            (36, 90, 0, 460), (43, 78, 480, 220), (48, 78, 960, 100),
            (43, 90, 1920, 460), (50, 78, 2400, 220), (55, 78, 2880, 100)])
        harmony = self.track(score, "Harmony")
        self.assertEqual([(v, s, d) for _, v, s, d in harmony[::3]], [(65, 0, 220), (35, 960, 100), (65, 1920, 220), (35, 2880, 100)])
        self.assertEqual({p % 12 for p, _, s, _ in harmony if s < 1920}, {0, 4, 7})
        self.assertEqual({p % 12 for p, _, s, _ in harmony if s >= 1920}, {7, 11, 2})

    def test_bass_thirds_follow_the_mode(self):
        rhythm = Rhythm("T", "pop", (Pattern("Main A", bass="3..............."),))
        self.assertEqual(self.track(arrange(rhythm, "A minor", 90, (Part("Main A", (0,)),)), "Bass")[0][0] % 12, 0)
        self.assertEqual(self.track(arrange(rhythm, "A major", 90, (Part("Main A", (0,)),)), "Bass")[0][0] % 12, 1)

    def test_every_key_and_degree_is_exportable(self):
        from apps.ai_core.music_composer.scales import KEYS
        for key in KEYS:
            for name, main in (("pop", "Main B"), ("shuffle", "Main A")):
                score = arrange(PRESETS[name], key, 120, (Part(main, tuple(range(7))),))
                export_midi(score)
                self.assertTrue(all(36 <= p <= 71 for p, *_ in self.track(score, "Bass")))

    def test_complete_song_is_a_standard_midi_file(self):
        parts = (Part("Intro", (0, 0)), Part("Main A", (0, 4, 5, 3) * 2), Part("Fill A", (4,)),
                 Part("Main B", (0, 4, 5, 3), 110), Part("Break", (3,)), Part("Ending", (4, 0), 90))
        score = arrange(PRESETS["pop"], "D major", 100, parts)
        self.assertEqual([(s.name, s.start_bar, s.bars) for s in score.sections],
                         [("Intro", 0, 2), ("Main A", 2, 8), ("Fill A", 10, 1), ("Main B", 11, 4), ("Break", 15, 1), ("Ending", 16, 2)])
        kind, division, tracks = read_midi(export_midi(score))
        self.assertEqual((kind, division, len(tracks)), (1, 480, 4))
        self.assertEqual([(t, int.from_bytes(e[3:], "big")) for t, e in tracks[0] if e[1] == 0x51],
                         [(0, 600000), (11 * 1920, 545455), (16 * 1920, 666667)])
        for name, events in zip(("Harmony", "Bass", "Drums"), tracks[1:]):
            on = sorted((t, e[1], e[2]) for t, e in events if e[0] >> 4 == 9)
            off = [(t, e[1]) for t, e in events if e[0] >> 4 == 8]
            self.assertEqual(on, sorted((s, p, v) for p, v, s, _ in self.track(score, name)))
            self.assertEqual(sorted(off), sorted((s + d, p) for p, _, s, d in self.track(score, name)))
            # Nothing but notes and one program change: no controller, bank select or SysEx.
            self.assertLessEqual({e[0] >> 4 for _, e in events}, {8, 9, 0xC, 0xF})
            self.assertFalse([e for _, e in events if e[0] in (0xF0, 0xF7)])
            self.assertEqual(events[-1][0], score.end_tick)

    def test_presets_use_existing_exports_and_survive_the_core_round_trip(self):
        for name, rhythm in PRESETS.items():
            with self.subTest(name):
                parts = tuple(Part(p.kind, (0,) * p.bars) for p in rhythm.patterns)
                score = arrange(rhythm, "G major", 96, parts)
                self.assertEqual(to_c01(from_c01(score)), score)
                self.assertIn(b"<score-partwise", export_musicxml(score, title=rhythm.name))
                self.assertEqual(export_midi(score), export_midi(arrange(rhythm, "G major", 96, parts)))

    def test_triplet_and_waltz_timing(self):
        rhythm = Rhythm("T", "jazz", (Pattern("Main A", meter=3, steps=3, drums=((51, "x..x.xx.."),)),))
        score = arrange(rhythm, "C major", 100, (Part("Main A", (0, 0)),))
        self.assertEqual([s for _, _, s, _ in self.track(score, "Drums")], [0, 480, 800, 960, 1440, 1920, 2240, 2400])
        self.assertEqual((score.end_tick, len(score.chords[0].pitch_classes)), (2880, 4))

    def test_pattern_repeats_and_keeps_its_own_bars(self):
        rhythm = Rhythm("T", "pop", (Pattern("Main A", bars=2, steps=2, bass="R.......5......."),))
        score = arrange(rhythm, "C major", 100, (Part("Main A", (0, 3, 4, 0)),))
        self.assertEqual([(p % 12, s) for p, _, s, _ in self.track(score, "Bass")], [(0, 0), (0, 1920), (7, 3840), (7, 5760)])

    def test_chords_change_inside_a_longer_pattern(self):
        rhythm = Rhythm("T", "pop", (Pattern("Main A", bars=2, steps=2, chords="x.......x......."),))
        harmony = self.track(arrange(rhythm, "C major", 100, (Part("Main A", (0, 3, 4, 0)),)), "Harmony")
        self.assertEqual([{p % 12 for p, _, s, _ in harmony if s == bar * 1920} for bar in range(4)],
                         [{0, 4, 7}, {5, 9, 0}, {7, 11, 2}, {0, 4, 7}])

    def test_editing_returns_a_new_valid_pattern(self):
        old = SIMPLE.pattern("Main A")
        new = old.with_step(36, 4, "x").with_step(38, 4, "X").with_step("bass", 12, "3").with_step("chords", 15, "o")
        self.assertEqual(new.drums, ((36, "X...x...x......."), (38, "....X...........")))
        self.assertEqual((new.bass, new.chords), ("R---5-..8...3...", "x-......o......o"))
        self.assertEqual(old.drums, ((36, "X.......x......."),))
        self.assertEqual([n for n, _ in old.with_step(35, 0, "x").drums], [35, 36])
        self.assertEqual(Pattern("Break").with_step("bass", 0, "R").bass, "R" + "." * 15)
        self.refused("hold without a note in this bar", old.with_step, "bass", 0, ".")
        for lane, index, value, text in ((36, 16, "x", "invalid step index"), (36, -1, "x", "invalid step index"),
                                         (36, 0, "", "invalid step"), (36, 0, "xx", "invalid step"), (36, 0, "-", "invalid step"),
                                         ("bass", 0, "x", "invalid step"), ("chords", 0, "R", "invalid step"),
                                         (34, 0, "x", "invalid drum lane"), (82, 0, "x", "invalid drum lane"),
                                         (True, 0, "x", "unknown lane"), ("melody", 0, "x", "unknown lane")):
            with self.subTest(lane=lane, value=value):
                self.refused(text, old.with_step, lane, index, value)
        changed = SIMPLE.with_pattern(new).with_pattern(Pattern("Intro", drums=((36, "x" * 16),)))
        self.assertEqual([p.kind for p in changed.patterns], ["Intro", "Main A"])
        self.assertEqual(changed.pattern("Main A"), new)

    def test_invalid_patterns(self):
        good = Pattern("Main A", drums=((36, "x" * 16),))
        for change, text in (({"kind": "Main E"}, "unknown section kind"), ({"bars": 0}, "invalid pattern bars"),
                             ({"bars": 9}, "invalid pattern bars"), ({"meter": 5}, "invalid meter"), ({"meter": 4.0}, "invalid meter"),
                             ({"meter": 6}, "invalid step resolution"), ({"steps": 1}, "invalid step resolution"),
                             ({"steps": 5}, "invalid step resolution"), ({"steps": 4.0}, "invalid step resolution"),
                             ({"drums": ((36.0, "x" * 16),)}, "invalid drum lane"),
                             ({"drums": [(36, "x" * 16)]}, "invalid drum lanes"),
                             ({"drums": tuple((n, "." * 16) for n in range(35, 52))}, "invalid drum lanes"),
                             ({"drums": ((38, "." * 16), (36, "." * 16))}, "drum lanes must ascend"),
                             ({"drums": ((36, "." * 16), (36, "." * 16))}, "drum lanes must ascend"),
                             ({"drums": ((36, "x" * 15),)}, "grid length does not match the pattern"),
                             ({"bass": "R" * 17}, "grid length does not match the pattern"),
                             ({"bass": "-" + "." * 15}, "hold without a note in this bar"),
                             ({"bass": "R.-" + "." * 13}, "hold without a note in this bar"),
                             ({"bars": 2, "drums": (), "chords": "." * 15 + "x-" + "." * 15}, "hold without a note in this bar")):
            with self.subTest(change):
                self.refused(text, replace, good, **change)

    def test_invalid_rhythms_and_arrangements(self):
        main = SIMPLE.pattern("Main A")
        self.refused("duplicate section kind", replace, SIMPLE, patterns=(main, main))
        self.refused("one meter per rhythm required", replace, SIMPLE,
                     patterns=(main, Pattern("Intro", meter=3)))
        self.refused("invalid patterns", replace, SIMPLE, patterns=())
        self.refused("invalid rhythm name or style", replace, SIMPLE, style="persian")
        self.refused("invalid program", replace, SIMPLE, bass_program=128)
        pop = PRESETS["pop"]
        for parts, text in (((), "typed rhythm and parts required"), ([Part("Main A", (0,))], "typed rhythm and parts required"),
                            ((Part("Main A", ()),), "one chord per bar, in whole patterns"),
                            ((Part("Ending", (0,)),), "one chord per bar, in whole patterns"),
                            ((Part("Main A", [0]),), "one chord per bar, in whole patterns"),
                            ((Part("Main A", (7,)),), "invalid chord degree"), ((Part("Main A", ("0",)),), "invalid chord degree"),
                            ((Part("Main D", (0,)),), "rhythm has no such section"),
                            ((Part("Main A", (0,)), Part("Intro", (0,))), "intro must come first and ending last"),
                            ((Part("Ending", (0, 0)), Part("Main A", (0,))), "intro must come first and ending last"),
                            ((Part("Main A", (0,) * 257),), "too many bars"), ((Part("Main A", (0,), 19),), "invalid tempo")):
            with self.subTest(text):
                self.refused(text, arrange, pop, "C major", 100, parts)
        self.refused("invalid tempo", arrange, pop, "C major", 401, (Part("Main A", (0,)),))
        self.refused("unsupported Western key", arrange, pop, "H major", 100, (Part("Main A", (0,)),))
        silent = Rhythm("T", "pop", (Pattern("Break"),))
        self.refused("invalid track count", arrange, silent, "C major", 100, (Part("Break", (0,)),))

    def test_tempo_changes_only_where_they_change_something(self):
        parts = (Part("Main A", (0,), 90), Part("Main A", (0,), 90), Part("Main A", (0,)), Part("Main A", (0,), 95))
        score = arrange(SIMPLE, "C major", 100, parts)
        self.assertEqual([(t.tick, t.bpm) for t in score.tempos], [(0, 90), (5760, 95)])

    def test_longest_song_stays_inside_the_limits(self):
        score = arrange(PRESETS["pop"], "C major", 100, (Part("Main B", (0, 4, 5, 3) * 64),))
        self.assertEqual(score.bars, 256)
        self.assertLess(len(export_midi(score)), 4 * 1024 * 1024)

    def test_section_names(self):
        self.assertEqual((len(KINDS), len(MAINS), len(FILLS)), (11, 4, 4))


class SixEightTests(Helpers):
    """6/8 is two dotted quarters of 720 ticks, never 3/4 with other accents."""
    EIGHTHS = Rhythm("T", "pop", (Pattern("Main A", meter=6, steps=1, drums=((36, "X..x.."), (42, "oooooo")),
                                         bass="R--5--", chords="..x..x"),))
    LONG = (Part("Intro", (0, 0)), Part("Main A", (0, 5, 2, 6)), Part("Fill A", (4,)), Part("Main B", (0, 5, 2, 6), 100),
            Part("Ending", (0,), 80))

    def arrange(self, *parts, tempo=120):
        return arrange(self.EIGHTHS, "A minor", tempo, parts or (Part("Main A", (0, 4)),))

    def test_hand_computed_positions(self):
        score = self.arrange()
        self.assertEqual((score.meter, score.meter.bar_ticks, score.meter.beat_ticks, score.end_tick),
                         (TimeSignature(6, 8), 1440, 720, 2880))
        drums = self.track(score, "Drums")
        self.assertEqual([(v, s) for p, v, s, _ in drums if p == 36], [(110, 0), (80, 720), (110, 1440), (80, 2160)])
        self.assertEqual([s for p, _, s, _ in drums if p == 42], [n * 240 for n in range(12)])
        self.assertEqual([(p % 12, v, s, d) for p, v, s, d in self.track(score, "Bass")],
                         [(9, 90, 0, 700), (4, 84, 720, 700), (4, 90, 1440, 700), (11, 84, 2160, 700)])
        self.assertEqual(sorted({s for _, _, s, _ in self.track(score, "Harmony")}), [480, 1200, 1920, 2640])

    def test_sixteenths(self):
        rhythm = Rhythm("T", "pop", (Pattern("Main A", meter=6, steps=2, drums=((60, "x..x.xx....x"),)),))
        score = arrange(rhythm, "C major", 60, (Part("Main A", (0,)),))
        self.assertEqual([s for _, _, s, _ in self.track(score, "Drums")], [0, 360, 600, 720, 1320])

    def test_midi_signature_tempo_and_length(self):
        _, division, tracks = read_midi(export_midi(self.arrange()))
        conductor = dict((e[1], e[3:]) for _, e in tracks[0])
        self.assertEqual((division, conductor[0x58]), (480, bytes((6, 3, 36, 8))))
        # 120 dotted quarters a minute = 0.5 s for 720 ticks = 333333 us for 480.
        self.assertEqual(int.from_bytes(conductor[0x51], "big"), 333333)
        self.assertEqual({events[-1][0] for events in tracks}, {2880})

    def test_old_signatures_keep_their_exact_bytes(self):
        for meter, expected in ((4, (4, 2, 24, 8)), (3, (3, 2, 24, 8))):
            rhythm = Rhythm("T", "pop", (Pattern("Main A", meter=meter, drums=((36, "x..." * meter),)),))
            _, _, tracks = read_midi(export_midi(arrange(rhythm, "C major", 100, (Part("Main A", (0,)),))))
            self.assertEqual(tracks[0][1][1], b"\xff\x58\x04" + bytes(expected))

    def test_tempo_is_never_rounded(self):
        self.assertEqual([t.bpm for t in self.arrange(tempo=14).tempos], [21])
        self.assertEqual([t.bpm for t in self.arrange(tempo=266).tempos], [399])
        self.refused("a 6/8 tempo must be an even number", self.arrange, tempo=115)
        self.refused("a 6/8 tempo must be an even number", self.arrange, Part("Main A", (0,), 95))
        for tempo in (12, 268, 100.0, True):
            self.refused("invalid tempo", self.arrange, tempo=tempo)

    def test_song_without_drift_through_every_export(self):
        score = arrange(PRESETS["six-eight"], "A minor", 120, self.LONG)
        self.assertEqual([(s.name, s.start_bar, s.bars) for s in score.sections],
                         [("Intro", 0, 2), ("Main A", 2, 4), ("Fill A", 6, 1), ("Main B", 7, 4), ("Ending", 11, 1)])
        self.assertEqual([(t.tick, t.bpm) for t in score.tempos], [(0, 180), (7 * 1440, 150), (11 * 1440, 120)])
        self.assertEqual(to_c01(from_c01(score)), score)
        midi, xml = export_midi(score), export_musicxml(score)
        self.assertEqual((midi, xml), (export_midi(score), export_musicxml(score)))
        self.assertIn(b"<time><beats>6</beats><beat-type>8</beat-type></time>", xml)
        self.assertIn(b"<beat-unit>quarter</beat-unit><beat-unit-dot/><per-minute>120</per-minute>", xml)
        self.assertIn(b'<sound tempo="180"/>', xml)
        on = sorted(t for events in read_midi(midi)[2][1:] for t, e in events if e[0] >> 4 == 9)
        # Every main and fill bar starts exactly on its own bar line.
        self.assertTrue({bar * 1440 for bar in range(12)} <= set(on))
        self.assertEqual({t % 120 for t in on}, {0})
        core = from_c01(score)
        self.assertEqual((core.meter_map.points[0].numerator, core.meter_map.points[0].denominator), (6, 8))

    def test_longest_song_ends_on_the_exact_tick(self):
        score = self.arrange(Part("Main A", (0, 4) * 128))
        self.assertEqual({events[-1][0] for events in read_midi(export_midi(score))[2]}, {256 * 1440})

    def test_exports_of_another_signature_are_refused(self):
        six = self.arrange()
        waltz = replace(six, meter=TimeSignature(3, 4))  # same bar length, other meaning
        self.assertEqual(validate_score(waltz).end_tick, six.end_tick)
        with self.assertRaisesRegex(ComposerError, "meta payload mismatch"):
            validate_midi(export_midi(six), waltz)
        with self.assertRaisesRegex(MusicXMLError, "HEADER_MISMATCH"):
            validate_musicxml(export_musicxml(six), waltz)
        xml = export_musicxml(six)
        for old, new, code in ((b"<per-minute>120", b"<per-minute>121", "TEMPO"), (b"<beat-unit-dot/>", b"", "TEMPO"),
                               (b"<beat-unit-dot/>", b"<beat-unit-dot/>" * 2, "TEMPO"),
                               (b"<beat-type>8", b"<beat-type>4", "METER"), (b"<beats>6", b"<beats>7", "METER")):
            with self.subTest(new=new), self.assertRaisesRegex(MusicXMLError, code):
                validate_musicxml(xml.replace(old, new), six)
        plain = export_musicxml(waltz)
        with self.assertRaisesRegex(MusicXMLError, "TEMPO"):
            validate_musicxml(plain.replace(b"</beat-unit>", b"</beat-unit><beat-unit-dot/>").replace(
                b"<per-minute>180", b"<per-minute>120"), waltz)

    def test_only_listed_signatures(self):
        self.assertEqual(METERS, ((3, 4), (4, 4), (6, 8)))
        score = self.arrange()
        for numerator, denominator in ((6, 4), (2, 4), (3, 8), (12, 8), (7, 8), (0, 8), (6, 0), (6.0, 8), (True, 4), ("6", 8)):
            with self.subTest(numerator=numerator, denominator=denominator):
                self.refused("invalid meter", validate_score, replace(score, meter=TimeSignature(numerator, denominator)))

    def test_mixed_meters_are_refused(self):
        self.refused("one meter per rhythm required", replace, self.EIGHTHS,
                     patterns=(*self.EIGHTHS.patterns, Pattern("Intro")))


if __name__ == "__main__":
    unittest.main()
