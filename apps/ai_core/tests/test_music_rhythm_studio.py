"""Rhythm patterns and accompaniment: hand-computed notes and an independent MIDI reader."""
from dataclasses import replace
import unittest

from apps.ai_core.music_composer import export_midi
from apps.ai_core.music_composer.errors import ComposerError
from apps.ai_core.music_composer.musicxml import export_musicxml
from apps.ai_core.music_composer.rhythm_studio import FILLS, KINDS, MAINS, PRESETS, Part, Pattern, Rhythm, arrange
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


class RhythmStudioTests(unittest.TestCase):
    def refused(self, text, call, *args, **kw):
        with self.assertRaisesRegex(ComposerError, f"^{text}$"):
            call(*args, **kw)

    def track(self, score, name):
        return [(n.pitch, n.velocity, n.start_tick, n.dur_tick)
                for t in score.tracks if t.name == name for n in t.notes]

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
                             ({"bars": 9}, "invalid pattern bars"), ({"meter": 6}, "invalid meter"),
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


if __name__ == "__main__":
    unittest.main()
