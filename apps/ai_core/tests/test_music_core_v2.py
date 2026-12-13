"""MUSIC-CORE-V2 contract LAB: synthetic data only, no I/O, no network, no hardware."""
import hashlib
import json
import unittest
from dataclasses import replace
from fractions import Fraction
from unittest.mock import patch

from apps.ai_core.music_core import (
    AutomationLane, AutomationPoint, AutomationTarget, ArrangementSection, ChordSymbol, ControlEvent,
    CoreError, DEFAULT_POLICY, EQUAL_TEMPERAMENT, EXTENDED_POLICY, InstrumentAssignment, KeyMap, KeyPoint,
    MarkerEvent, MeterMap, MeterPoint, MusicEvent, MusicTime, NotatedPitch, NoteEvent, OwnerRef,
    ParameterLock, PitchBendEvent, PressureEvent, ProgramEvent, Provenance, RawMidiEvent, Registry, Score,
    ScoreVersion, SoundingPitch, Step, StepPattern, SYNTHETIC_OWNER, SyncPoint, TempoMap, TempoPoint,
    TimePolicy, Track, TuningEntry, TuningProfile, ZERO, digest, dumps, expand, loads, new_version,
)
from apps.ai_core.music_core import limits
from apps.ai_core.music_core.ids import display_names, display_text, record_id
from apps.ai_core.music_core.registry import (
    ArticulationSpec, DeviceCapability, GenreProfile, GrooveProfile, LicenseRecord, ModeProfile, RecordMeta,
    REQUIRED_DENY, SectionKind, SoundSourceIdentity, StyleProfile, StyleRole, StyleSection, SysexTemplate,
    TrackRole, UsagePolicy, VoiceFamily, VoiceProfile,
)
from apps.ai_core.music_core.taxonomy import SYSTEM, core_records, core_registry

T = MusicTime.of
PROV = Provenance("SYNTHETIC_TEST", SYNTHETIC_OWNER, "core-v2-test")


def meta(en="Synthetic", owner=SYSTEM, status="PROPOSED", evidence=()):
    return RecordMeta((("en", en),), owner, status, evidence)


def note(at, midi, dur=T(1), vel=100, **kw):
    return MusicEvent(at, NoteEvent(SoundingPitch.from_midi(midi), dur, vel, **kw))


def track(tid="t0", events=(), **kw):
    base = dict(track_id=tid, name=tid.upper(), role_id="vorneq:role:generic", source_of_truth="AUTHORED",
                instrument=InstrumentAssignment(0, 0), events=tuple(sorted(events, key=MusicEvent.sort_key)))
    base.update(kw)
    return Track(**base)


def score(tracks=None, length=T(16), **kw):
    base = dict(title="Synthetic", provenance=PROV, length=length,
                tempo_map=TempoMap((TempoPoint(ZERO, 120_000),)),
                meter_map=MeterMap((MeterPoint(ZERO, 4, 4),)),
                key_map=KeyMap((KeyPoint(ZERO, "C major"),)),
                tracks=tracks if tracks is not None else (track(events=(note(ZERO, 60), note(T(1), 64))),))
    base.update(kw)
    return Score(**base)


def code(cm):
    return cm.exception.code


class TimeTests(unittest.TestCase):
    def test_rational_time_is_reduced_exact_and_strict(self):
        self.assertEqual(T(2, 4), MusicTime(1, 2))
        self.assertEqual(T(0, 7), ZERO)
        for bad in (lambda: MusicTime(2, 4), lambda: MusicTime(0, 3), lambda: MusicTime(1.0, 2),
                    lambda: MusicTime(True, 1), lambda: T(1, 0), lambda: T(-1, 2), lambda: MusicTime(1, 17)):
            with self.assertRaises(CoreError):
                bad()
        self.assertTrue(T(1, 3) < T(1, 2) <= T(2, 4) < T(1))
        self.assertEqual(T(1, 3) + T(1, 6), T(1, 2))
        with self.assertRaises(CoreError):
            T(1, 3) - T(1, 2)

    def test_policy_grid_and_extensibility(self):
        for den in (2, 3, 4, 5, 6, 7, 8, 12, 16, 24, 480, 960, 20160):
            self.assertTrue(T(1, den).conforms(DEFAULT_POLICY))
        with self.assertRaises(CoreError):
            T(1, 11)
        t11 = T(1, 11, EXTENDED_POLICY)
        self.assertFalse(t11.conforms(DEFAULT_POLICY))
        self.assertTrue(t11.conforms(EXTENDED_POLICY))
        for bad in (("x", 20160 * 11 * 13 * 2), ("bad base", 1000), ("bad", 960)):
            with self.assertRaises(CoreError):
                TimePolicy(*bad)

    def test_ppq_480_and_960_round_trip_exact(self):
        for ppq in (480, 960):
            for tick in list(range(0, 5000)) + [491_520, 65_536 * ppq]:
                t = MusicTime.from_ticks(tick, ppq)
                self.assertTrue(t.conforms(DEFAULT_POLICY))
                self.assertEqual(t.to_ticks(ppq), tick)
        with self.assertRaises(CoreError):
            T(1, 7).to_ticks(480)
        ticks, err = T(1, 7).to_ticks_rounded(480)
        self.assertEqual(ticks, 69)
        self.assertEqual(err, (Fraction(69) - Fraction(480, 7)) / 480)

    def test_tempo_map_exact_seconds_ns_frames_and_inverse(self):
        tm = TempoMap((TempoPoint(ZERO, 120_000), TempoPoint(T(4), 60_000), TempoPoint(T(6), 90_000)))
        self.assertEqual(tm.seconds_at(T(4)), 2)
        self.assertEqual(tm.seconds_at(T(5)), 3)
        self.assertEqual(tm.seconds_at(T(7)), Fraction(14, 3))
        self.assertEqual(tm.to_ns(T(1, 3)), 166_666_666)
        self.assertEqual(tm.to_sample_frame(T(1), 48_000), 24_000)
        for q in (T(0), T(1, 3), T(4), T(11, 2), T(7)):
            self.assertEqual(tm.position_at_seconds(tm.seconds_at(q)), q)
        for bad in ((TempoPoint(T(1), 120_000),), (TempoPoint(ZERO, 120_000), TempoPoint(ZERO, 90_000)), ()):
            with self.assertRaises(CoreError):
                TempoMap(bad)
        with self.assertRaises(CoreError):
            TempoPoint(ZERO, 999)
        with self.assertRaises(CoreError):
            tm.position_at_seconds(1.5)

    def test_meter_map_compound_and_additive_meters(self):
        for num, den, grouping in ((6, 8, (3, 3)), (7, 8, (2, 2, 3)), (5, 8, (3, 2)), (9, 8, (2, 2, 2, 3)),
                                   (12, 8, (3, 3, 3, 3)), (3, 4, ()), (4, 4, ())):
            m = MeterPoint(ZERO, num, den, grouping)
            self.assertEqual(m.bar_length().fraction(), Fraction(4 * num, den))
        MeterMap((MeterPoint(ZERO, 7, 8, (2, 2, 3)), MeterPoint(T(7), 4, 4)))
        with self.assertRaises(CoreError):
            MeterMap((MeterPoint(ZERO, 7, 8), MeterPoint(T(3), 4, 4)))   # not on a 7/8 bar line
        for bad in ((7, 8, (2, 2, 2)), (4, 3, ()), (0, 4, ()), (4, 4, (4.0,))):
            with self.assertRaises(CoreError):
                MeterPoint(ZERO, *bad)

    def test_sync_point_clock_separation(self):
        SyncPoint(T(4), 2_000_000_000, 96_000, 48_000)
        with self.assertRaises(CoreError):
            SyncPoint(T(4), 1, 96_000)
        with self.assertRaises(CoreError):
            SyncPoint(T(4), -1)


class PitchTests(unittest.TestCase):
    def test_fixed_point_sounding_pitch(self):
        self.assertEqual(SoundingPitch.from_midi(60).centicents, 600_000)
        self.assertEqual(SoundingPitch.from_midi(60, -30).centicents, 597_000)
        self.assertEqual(SoundingPitch(597_000).nearest_midi(), (60, -3_000))
        self.assertEqual(SoundingPitch(605_000).nearest_midi(), (61, -5_000))
        for bad in (-1, limits.MAX_SOUNDING_CENTICENTS + 1, 600_000.0, True):
            with self.assertRaises(CoreError):
                SoundingPitch(bad)

    def test_koron_and_sori_resolved_by_profile_not_by_core(self):
        koron = NotatedPitch("E", 4, "vorneq:accidental:koron")
        self.assertEqual(EQUAL_TEMPERAMENT.resolve(koron).centicents, 640_000 - 5_000)
        # Synthetic profile values: NOT musicological data, only contract behaviour.
        prof = TuningProfile("vorneq:tuning:synthetic-test", "TABLE", tuple(sorted((
            TuningEntry("E", "vorneq:accidental:koron", -3_600),
            TuningEntry("E", "vorneq:accidental:koron", -3_000, 5),
            TuningEntry("E", "vorneq:accidental:koron", -4_000, None, "user.lab:mode:synthetic-a"),
            TuningEntry("F", "vorneq:accidental:sori", 4_000),
        ), key=TuningEntry.key)), allow_nominal_fallback=False)
        self.assertEqual(prof.resolve(koron).centicents, 640_000 - 3_600)
        self.assertEqual(prof.resolve(replace(koron, octave=5)).centicents, 760_000 - 3_000)
        self.assertEqual(prof.resolve(koron, "user.lab:mode:synthetic-a").centicents, 640_000 - 4_000)
        self.assertEqual(prof.resolve(NotatedPitch("F", 4, "vorneq:accidental:sori")).centicents, 654_000)
        with self.assertRaises(CoreError):
            prof.resolve(NotatedPitch("A", 4, "vorneq:accidental:flat"))
        hinted = NotatedPitch("A", 4, "user.lab:accidental:custom", -2_500)
        self.assertEqual(prof.resolve(hinted).centicents, 690_000 - 2_500)
        with self.assertRaises(CoreError):
            TuningProfile("vorneq:tuning:x", "TABLE", (TuningEntry("F", "vorneq:accidental:sori", 1),
                                                         TuningEntry("E", "vorneq:accidental:koron", 1)))
        with self.assertRaises(CoreError):
            TuningProfile("vorneq:tuning:x", "EQUAL", (TuningEntry("E", "vorneq:accidental:koron", 1),))


class EventTests(unittest.TestCase):
    def test_payload_validation(self):
        NoteEvent(SoundingPitch(1), T(1, 960), 1, NotatedPitch("C", -1), 15, "vorneq:articulation:slide", 127)
        for bad in (lambda: NoteEvent(SoundingPitch(1), ZERO, 1), lambda: NoteEvent(SoundingPitch(1), T(1), 0),
                    lambda: NoteEvent(SoundingPitch(1), T(1), 1, voice_index=16), lambda: ControlEvent(120, 0),
                    lambda: PitchBendEvent(8192), lambda: PressureEvent(128), lambda: ProgramEvent(0, 128),
                    lambda: MarkerEvent("x‮y"), lambda: MusicEvent(ZERO, "note")):
            with self.assertRaises(CoreError):
                bad()

    def test_raw_midi_is_bounded_and_never_score_content(self):
        RawMidiEvent(b"\x90\x3c\x40", "USB Port 1", "session-0001", 10)
        RawMidiEvent(b"\xf8", "USB Port 1", "session-0001", 10)
        for data in (b"\xf0\x43\x10\xf7", b"\x3c\x40", b"\x90\x3c", b"\x90\x3c\x80", b"\xf2\x00\x00", b"", b"\x90" * 4):
            with self.assertRaises(CoreError):
                RawMidiEvent(data, "USB Port 1", "session-0001", 10)
        raw = RawMidiEvent(b"\x90\x3c\x40", "USB Port 1", "session-0001", 10)
        with self.assertRaises(CoreError) as cm:
            Track("t0", "T0", "vorneq:role:generic", "AUTHORED", InstrumentAssignment(), (raw,))
        self.assertEqual(code(cm), "TRACK_RAW_MIDI_REFUSED")
        with self.assertRaises(CoreError):
            dumps(raw)


class ScoreTests(unittest.TestCase):
    def test_valid_score_and_source_of_truth_rules(self):
        s = score()
        self.assertEqual(s.tracks[0].source_of_truth, "AUTHORED")
        live = Provenance("LIVE_PERFORMANCE", OwnerRef("user", "u1"), "session-1")
        score(tracks=(track("a", (note(ZERO, 60),)),
                      track("b", (replace(note(ZERO, 62), source_sequence=0),), source_of_truth="PERFORMED", provenance=live),
                      track("c", (), source_of_truth="DERIVED", derived_from="a")))
        with self.assertRaises(CoreError) as cm:
            track("b", source_of_truth="PERFORMED")
        self.assertEqual(code(cm), "TRACK_PERFORMED_PROVENANCE")
        with self.assertRaises(CoreError):
            track("c", source_of_truth="DERIVED")
        with self.assertRaises(CoreError):
            track("a", derived_from="b")
        with self.assertRaises(CoreError):
            track("x", source_of_truth="EDITED")
        with self.assertRaises(CoreError) as cm:
            score(tracks=(track("a", source_of_truth="DERIVED", derived_from="b"),
                          track("b", source_of_truth="DERIVED", derived_from="a")))
        self.assertEqual(code(cm), "TRACK_DERIVED_CYCLE")
        with self.assertRaises(CoreError):
            score(tracks=(track("a", source_of_truth="DERIVED", derived_from="zz"),))

    def test_event_order_overlap_range_and_policy(self):
        with self.assertRaises(CoreError) as cm:
            score(tracks=(Track("t0", "T0", "vorneq:role:generic", "AUTHORED",
                                                    InstrumentAssignment(), (note(T(1), 60), note(ZERO, 60))),))
        self.assertEqual(code(cm), "TRACK_EVENT_ORDER")
        with self.assertRaises(CoreError) as cm:
            score(tracks=(track(events=(note(ZERO, 60, T(2)), note(T(1), 60))),))
        self.assertEqual(code(cm), "TRACK_NOTE_OVERLAP")
        score(tracks=(track(events=(note(ZERO, 60, T(2)), note(T(1), 60, voice_index=1))),))
        with self.assertRaises(CoreError) as cm:
            score(tracks=(track(events=(note(T(15), 60, T(2)),)),))
        self.assertEqual(code(cm), "TRACK_EVENT_RANGE")
        with self.assertRaises(CoreError) as cm:
            score(tracks=(track(events=(note(T(1, 11, EXTENDED_POLICY), 60),)),))
        self.assertEqual(code(cm), "TIME_POLICY_VIOLATION")
        score(tracks=(track(events=(note(T(1, 11, EXTENDED_POLICY), 60),)),), time_policy_id="rational-2882880")
        with self.assertRaises(CoreError):
            score(time_policy_id="rational-unknown")

    def test_sections_harmony_automation_and_metadata(self):
        secs = (ArrangementSection("intro", "vorneq:section:intro", ZERO, T(4), "Intro 1", "1"),
                ArrangementSection("main-a", "vorneq:section:main", T(4), T(8), "Main A", "a"),
                ArrangementSection("drop", "vorneq:section:drop", T(12), T(4)))
        harm = (ChordSymbol(ZERO, T(4), (0, 4, 7), 0, "C"), ChordSymbol(T(4), T(4), (9, 0, 4), 5, "Am"))
        lane = AutomationLane("cutoff", AutomationTarget("PATCH_PARAM", param_id="vorneq:param:filter-cutoff"),
                              (AutomationPoint(ZERO, 0), AutomationPoint(T(4), 1000, "STEP")))
        s = score(sections=secs, harmony=harm, tracks=(track(events=(note(ZERO, 60),), automation=(lane,)),),
                  genre_ids=("vorneq:genre:psytrance-full-on",), metadata=(("a", "1"), ("b", "")))
        self.assertEqual(lane.value_at(T(2)), 500)
        self.assertEqual(lane.value_at(T(5)), 1000)
        for kw in (dict(sections=(secs[1], secs[0])), dict(sections=(secs[0], secs[0])),
                   dict(harmony=(harm[0], ChordSymbol(T(3), T(1), (0,))),),
                   dict(sections=(ArrangementSection("x", "vorneq:section:main", T(14), T(4)),)),
                   dict(metadata=(("b", "1"), ("a", "1"))), dict(genre_ids=("vorneq:genre:b", "vorneq:genre:a"))):
            with self.assertRaises(CoreError):
                replace(s, **kw)
        for bad in (lambda: AutomationLane("x", AutomationTarget("CC", 74), (AutomationPoint(ZERO, 128),)),
                    lambda: AutomationLane("x", AutomationTarget("CC", 74), (AutomationPoint(T(1), 1), AutomationPoint(T(1), 2))),
                    lambda: AutomationTarget("CC"), lambda: AutomationTarget("MIX", mix_param="volume"),
                    lambda: ChordSymbol(ZERO, T(1), (0, 0, 7))):
            with self.assertRaises(CoreError):
                bad()

    def test_note_budget_exact_boundary(self):
        n = limits.MAX_NOTES
        per = n // 4
        def mk(count, offset):
            return tuple(MusicEvent(T(i, 4), NoteEvent(SoundingPitch.from_midi(36 + offset), T(1, 8), 90))
                         for i in range(count))
        tracks = tuple(track("t%d" % k, mk(per, k)) for k in range(4))
        s = score(tracks=tracks, length=T(per // 4 + 1))
        self.assertEqual(sum(len(t.events) for t in s.tracks), n)
        with self.assertRaises(CoreError) as cm:
            score(tracks=tracks + (track("t9", mk(1, 9)),), length=T(per // 4 + 1))
        self.assertEqual(code(cm), "SCORE_NOTE_BUDGET")

    def test_score_version_chain_and_tamper_detection(self):
        a = new_version(score())
        b = new_version(score(title="Synthetic 2"), a)
        self.assertEqual(b.parent_id, a.version_id)
        self.assertEqual(new_version(score()).version_id, a.version_id)
        self.assertNotEqual(a.version_id, b.version_id)
        with self.assertRaises(CoreError) as cm:
            ScoreVersion(a.version_id, None, score(title="Tampered"))
        self.assertEqual(code(cm), "SCORE_VERSION_MISMATCH")
        with self.assertRaises(CoreError):
            ScoreVersion(b.version_id, None, b.score)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = core_registry()

    def test_core_taxonomy_dag(self):
        self.assertGreaterEqual(len(self.reg.ids("genre")), 190)
        anc = self.reg.ancestors("vorneq:genre:persian-psytrance")
        for g in ("psytrance", "persian", "trance", "psychedelic", "fusion"):
            self.assertIn("vorneq:genre:" + g, anc)
        self.assertIn("vorneq:genre:kurdish", self.reg.ids("genre"))
        self.assertEqual(self.reg.ancestors("vorneq:genre:pop"), ())
        for sec in ("intro", "main", "fill-in", "break", "ending", "build-up", "drop", "breakdown", "daramad", "forud"):
            self.assertIn("vorneq:section:" + sec, self.reg.ids("section"))
        for inst in ("tar", "setar", "santur", "kamancheh", "ney", "tombak", "daf"):
            self.assertIn("vorneq:instrument:" + inst, self.reg.ids("instrument"))
        self.assertEqual(self.reg.ids("mode"), ())    # Persian modes await expert stage C03B/C03D
        names = dict(self.reg.get("vorneq:genre:persian").meta.names)
        self.assertEqual(names["fa"], "موسیقی ایرانی")

    def test_extension_without_code_change(self):
        u = OwnerRef("user", "lab1")
        g = GenreProfile("user.lab1:genre:my-fusion", meta("My fusion", u),
                         ("vorneq:genre:persian-classical", "vorneq:genre:psytrance-forest"))
        reg = core_registry((g,))
        self.assertIn("vorneq:genre:persian", reg.ancestors("user.lab1:genre:my-fusion"))

    def test_cycles_depth_dangling_and_namespace(self):
        recs = core_records()
        a = GenreProfile("vorneq:genre:zz-a", meta(), ("vorneq:genre:zz-b",))
        b = GenreProfile("vorneq:genre:zz-b", meta(), ("vorneq:genre:zz-a",))
        with self.assertRaises(CoreError) as cm:
            Registry(recs + (a, b))
        self.assertEqual(code(cm), "GENRE_CYCLE")
        chain = [GenreProfile("vorneq:genre:d0", meta())]
        for i in range(1, 10):
            chain.append(GenreProfile("vorneq:genre:d%d" % i, meta(), ("vorneq:genre:d%d" % (i - 1),)))
        Registry(tuple(chain[:9]))
        with self.assertRaises(CoreError) as cm:
            Registry(tuple(chain))
        self.assertEqual(code(cm), "GENRE_DEPTH")
        with self.assertRaises(CoreError) as cm:
            Registry((GenreProfile("vorneq:genre:x", meta(), ("vorneq:genre:missing",)),))
        self.assertEqual(code(cm), "REGISTRY_DANGLING_REFERENCE")
        with self.assertRaises(CoreError):
            Registry((GenreProfile("user.mallory:genre:x", meta()),))       # system owner in user namespace
        with self.assertRaises(CoreError):
            Registry((GenreProfile("vorneq:genre:x", meta(owner=OwnerRef("user", "mallory"))),))
        with self.assertRaises(CoreError):
            Registry((GenreProfile("device.yamaha.genos:genre:x", meta()),))
        with self.assertRaises(CoreError):
            Registry((GenreProfile("vorneq:genre:x", meta()), GenreProfile("vorneq:genre:x", meta())))
        with self.assertRaises(CoreError):
            GenreProfile("vorneq:genre:x", meta(), ("vorneq:genre:x",))
        with self.assertRaises(CoreError):
            Registry((GenreProfile("vorneq:style:x", meta()),))
        reg = self.reg
        with self.assertRaises(CoreError):
            reg._records = {}

    def test_ids_and_display_text(self):
        for good in ("vorneq:genre:1960s", "user.a-1:style:my/style.v2", "device.yamaha.genos:voice:bass/finger-bass"):
            record_id(good)
        for bad in ("vorneq:genre:Pop", "vorneq:unknown:x", "VORNEQ:genre:x", "vorneq:genre:", "vorneq:genre:a//b",
                    "vorneq:genre:pоp", "vorneq:genre:" + "a" * 200, "device.yamaha:genre:x"):
            with self.assertRaises(CoreError):
                record_id(bad)
        display_text("موسیقی‌الکترونیک")
        for bad in ("a‮b", "a‍b", "é", " pad", "x\x00", "a" * 121):
            with self.assertRaises(CoreError):
                display_text(bad)
        with self.assertRaises(CoreError):
            display_names((("fa", "x"), ("en", "y")))

    def test_style_contract_arranger_and_electronic(self):
        u = OwnerRef("user", "lab1")
        pats = tuple(StepPattern("user.lab1:pattern:p-%s" % r, T(1, 4), (Step(SoundingPitch.from_midi(36)),) * 16)
                     for r in ("bass", "drums", "chord-1"))
        roles = (StyleRole("vorneq:role:bass", "ROOT", 280_000, 600_000),
                 StyleRole("vorneq:role:chord-1", "CHORD_TONES", 480_000, 840_000),
                 StyleRole("vorneq:role:drums", "FIXED", 0, limits.MAX_SOUNDING_CENTICENTS))
        rp = (("vorneq:role:bass", pats[0].pattern_id), ("vorneq:role:chord-1", pats[2].pattern_id),
              ("vorneq:role:drums", pats[1].pattern_id))
        secs = []
        for kind, variants in (("intro", ("1", "2", "3")), ("main", ("a", "b", "c", "d")),
                               ("fill-in", ("a", "b", "c", "d")), ("break", ("1",)), ("ending", ("1", "2", "3")),
                               ("build-up", ("1",)), ("drop", ("1",)), ("breakdown", ("1",))):
            for v in variants:
                secs.append(StyleSection("vorneq:section:" + kind, v, T(16), rp))
        style = StyleProfile("user.lab1:style:synthetic-arranger", meta("Synthetic arranger", u),
                             ("vorneq:genre:persian-psytrance",), roles, tuple(secs), (4, 4), 145_000,
                             adapter_targets=("device.yamaha.genos:device:genos",))
        reg = core_registry(pats + (style,))
        self.assertEqual(len(reg.get(style.record_id).sections), 18)
        with self.assertRaises(CoreError):
            core_registry((style,))      # patterns missing
        with self.assertRaises(CoreError) as cm:
            replace(style, sections=(StyleSection("vorneq:section:main", "a", T(4),
                                                  (("vorneq:role:lead", pats[0].pattern_id),)),))
        self.assertEqual(code(cm), "STYLE_SECTION_UNKNOWN_ROLE")
        with self.assertRaises(CoreError):
            replace(style, sections=(secs[0], secs[0]))
        with self.assertRaises(CoreError):
            replace(style, roles=(roles[1], roles[0]))

    def test_voice_sound_license_policy(self):
        dev_owner = OwnerRef("user", "owner1")
        lic = LicenseRecord("user.owner1:license:genos-eula", meta("Genos EULA", dev_owner), "EULA", "Yamaha",
                            "VERIFIED", None, "a" * 64)
        pol = UsagePolicy("user.owner1:policy:hw", meta("hw", dev_owner), True, True, False, False, False,
                          "OWNER_ONLY", True)
        snd = SoundSourceIdentity("device.yamaha.genos:sound:finger-bass", meta("Finger bass", dev_owner),
                                  "HARDWARE_VOICE", pol.record_id, lic.record_id,
                                  "device.yamaha.genos:device:genos", 0, 0, 33)
        voice = VoiceProfile("user.owner1:voice:finger-bass", meta("Finger bass", dev_owner), "vorneq:family:bass",
                             "MONO", None, (ArticulationSpec("vorneq:articulation:slap", "VELOCITY", 120),
                                            ArticulationSpec("vorneq:articulation:slide", "LEGATO")),
                             1200, "SCALE_TABLE_12", (snd.record_id,))
        reg = core_registry((lic, pol, snd, voice))
        self.assertTrue(reg.renderable(snd.record_id, dev_owner, dev_owner))
        self.assertFalse(reg.renderable(snd.record_id, OwnerRef("user", "other"), dev_owner))
        self.assertFalse(reg.renderable(snd.record_id, dev_owner, None))
        pending = replace(lic, verification="PENDING")
        self.assertFalse(core_registry((pending, pol, snd, voice)).renderable(snd.record_id, dev_owner, dev_owner))
        open_pol = replace(pol, allow_multisample_capture=True)
        with self.assertRaises(CoreError) as cm:
            core_registry((lic, open_pol, snd))
        self.assertEqual(code(cm), "SOUND_HARDWARE_POLICY_TOO_OPEN")
        with self.assertRaises(CoreError):
            replace(snd, license_id=None)
        with self.assertRaises(CoreError):
            replace(snd, program=None)
        with self.assertRaises(CoreError):
            SoundSourceIdentity("vorneq:sound:synth", meta(), "VIRTUAL_SYNTH", "vorneq:policy:user-created",
                                "vorneq:license:unknown", program=1)
        with self.assertRaises(CoreError):
            LicenseRecord("vorneq:license:x", meta(), "UNKNOWN", "X", "VERIFIED")
        with self.assertRaises(CoreError):
            LicenseRecord("vorneq:license:x", meta(), "EULA", "X", "VERIFIED")
        with self.assertRaises(CoreError):
            UsagePolicy("vorneq:policy:x", meta(), False, True, False, False, False, "PUBLIC")
        with self.assertRaises(CoreError):   # sound in another device's namespace
            core_registry((lic, pol, replace(snd, record_id="device.korg.pa5x:sound:finger-bass")))

    def test_device_capability_closed_by_default(self):
        genos = self.reg.get("device.yamaha.genos:device:genos")
        self.assertFalse(genos.audio_over_usb)
        self.assertEqual(genos.qualification_state, "UNVERIFIED")
        self.assertEqual(genos.sysex_allowlist, ())
        self.assertTrue(set(REQUIRED_DENY) <= set(genos.forbidden_operations))
        self.assertTrue(genos.meta.evidence)
        self.assertNotIn("BANK_SELECT", genos.output_messages)    # not yet confirmed from the Data List
        tpl = SysexTemplate("sub-scale", "f043??f7", "scale-tune-sub")
        with self.assertRaises(CoreError) as cm:
            replace(genos, sysex_allowlist=(tpl,))
        self.assertEqual(code(cm), "DEVICE_SYSEX_REQUIRES_AUTHORIZATION")
        with self.assertRaises(CoreError):
            replace(genos, sysex_allowlist=(tpl,), authorization_ref="OWNER-AUTH-X")
        replace(genos, sysex_allowlist=(tpl,), authorization_ref="OWNER-AUTH-X", qualification_state="MOCK_QUALIFIED")
        with self.assertRaises(CoreError) as cm:
            replace(genos, forbidden_operations=tuple(sorted(set(REQUIRED_DENY) - {"FIRMWARE_UPDATE"})))
        self.assertEqual(code(cm), "DEVICE_DENY_LIST_WEAKENED")
        with self.assertRaises(CoreError):
            replace(genos, qualification_state="HARDWARE_QUALIFIED", meta=meta())
        with self.assertRaises(CoreError):
            replace(genos, audio_over_usb=True)
        for bad in ("f0f7", "f043", "4310f7", "f04380f7", "f0" + "00" * 63 + "f7"):
            with self.assertRaises(CoreError):
                SysexTemplate("x", bad, "x")

    def test_groove_mode_and_role_records(self):
        g = GrooveProfile("vorneq:groove:synthetic-16", meta(), 16, (120,) + (80,) * 15, 0, T(1, 96), 8)
        m = ModeProfile("user.lab1:mode:synthetic-a", meta(owner=OwnerRef("user", "lab1")),
                        (("E", "vorneq:accidental:koron"), ("F", "vorneq:accidental:natural")), None, (), 0, 1)
        core_registry((g, m))
        with self.assertRaises(CoreError):
            replace(g, accent_velocities=(1,) * 15)
        with self.assertRaises(CoreError):
            replace(g, humanize_timing_max=T(1))
        with self.assertRaises(CoreError):
            replace(m, shahed=5)


class SequencerTests(unittest.TestCase):
    def pattern(self, **kw):
        steps = tuple(Step(SoundingPitch.from_midi(36 + (i % 3)), 90, 500, i % 4 == 0, i == 7,
                           1000 if i % 2 == 0 else 500,
                           (ParameterLock("vorneq:param:filter-cutoff", i * 10),)) for i in range(16))
        base = dict(pattern_id="vorneq:pattern:synthetic-rolling", step_length=T(1, 4), steps=steps)
        base.update(kw)
        return StepPattern(**base)

    def test_deterministic_expansion(self):
        p = self.pattern()
        a = expand(p, ZERO, 8, 42)
        self.assertEqual(a, expand(p, ZERO, 8, 42))
        self.assertNotEqual(a, expand(p, ZERO, 8, 43))
        self.assertEqual(sum(1 for e in a if e.payload.velocity == 127), 32)   # accents always fire
        slide = [e for e in a if e.at == T(7, 4)]
        if slide:
            self.assertEqual(slide[0].payload.duration, T(1, 4))
        sw = expand(self.pattern(swing_permille=500), ZERO, 1, 1)
        self.assertEqual(sw[0].at, ZERO)
        odd = [e.at for e in sw if e.at.fraction() % Fraction(1, 2) != 0]
        self.assertTrue(all(t.fraction() % Fraction(1, 2) == Fraction(3, 8) for t in odd))
        self.assertEqual(p.length(), T(4))

    def test_pattern_validation(self):
        with self.assertRaises(CoreError):
            Step(locks=(ParameterLock("vorneq:param:b", 1), ParameterLock("vorneq:param:a", 1)))
        with self.assertRaises(CoreError):
            Step(probability_permille=1001)
        with self.assertRaises(CoreError):
            self.pattern(steps=())
        with self.assertRaises(CoreError):
            self.pattern(swing_permille=501)
        with self.assertRaises(CoreError):
            expand(self.pattern(), ZERO, limits.MAX_PATTERN_REPEATS + 1, 1)


class SerializationTests(unittest.TestCase):
    def test_round_trip_and_determinism(self):
        lane = AutomationLane("bend", AutomationTarget("PITCH_BEND"), (AutomationPoint(ZERO, -8192, "STEP"),))
        evs = (note(ZERO, 60, notated=NotatedPitch("C", 4)), MusicEvent(ZERO, ProgramEvent(33, 0, 0)),
               MusicEvent(ZERO, ControlEvent(64, 127)), MusicEvent(T(1, 3), PitchBendEvent(-100)),
               MusicEvent(T(1, 3), PressureEvent(10, SoundingPitch(600_000))), MusicEvent(T(2), MarkerEvent("دراَمد")))
        s = score(tracks=(track(events=tuple(replace(e, source_sequence=i) for i, e in enumerate(evs)), automation=(lane,)),), title="قطعه‌ی آزمایشی")
        for obj in (s, new_version(s), core_registry(), s.tempo_map, TuningProfile("vorneq:tuning:x", "EQUAL")):
            data = dumps(obj)
            self.assertEqual(loads(data), obj)
            self.assertEqual(dumps(loads(data)), data)
        self.assertEqual({digest(s) for _ in range(3)}, {digest(s)})
        self.assertEqual(digest(s), hashlib.sha256(dumps(s)).hexdigest())

    def test_adversarial_documents(self):
        s = score()
        good = dumps(s)
        doc = json.loads(good)
        variants = [
            good + b" ", b" " + good, json.dumps(doc).encode(), good.replace(b'"version":2', b'"version":2.0'),
            good.replace(b'"version":2', b'"version":true'), good.replace(b"600000", b"600000.0"),
            good.replace(b"600000", b"NaN"), good.replace(b'"@":"Score"', b'"@":"Evil"'),
            good.replace(b'"@":"Track"', b'"@":"RawMidiEvent"'), good.replace(b'"format":', b'"format":1,"format":'),
            good.replace(b'"f":[', b'"f":[0,', 1), "[" .encode() * 10_000 + b"]" * 10_000,
            good.replace(b"Synthetic", "Synthétic".encode()), b"\xff\xfe", b"",
            good.replace(b"600000", b"9" * 40), good.replace(b'"root":', b'"extra":0,"root":'),
            good.replace(b'"C major"', b'"C major\\u0000"'),
            b'{"format":"vorneq-music-core","root":' + b"[" * 200 + b"]" * 200 + b',"version":1}',
            b'{"format":"vorneq-music-core","root":{"@":"MusicTime","f":[1,2],"x":1},"version":1}',
            b'{"format":"vorneq-music-core","root":{"@":"MusicTime","f":[2,4]},"version":1}',
        ]
        for i, bad in enumerate(variants):
            with self.subTest(i=i):
                with self.assertRaises(CoreError):
                    loads(bad)

    def test_dumps_refuses_foreign_values(self):
        for bad in (1.5, Fraction(1, 2), b"x", {"a": 1}, [1], object(), 2**70, "é"):
            with self.assertRaises(CoreError):
                dumps(bad)


class PurityTests(unittest.TestCase):
    def test_no_network_or_files(self):
        with patch("socket.socket", side_effect=AssertionError("network")), \
             patch("socket.create_connection", side_effect=AssertionError("network")), \
             patch("builtins.open", side_effect=AssertionError("file io")):
            reg = core_registry()
            s = score()
            v = new_version(s)
            self.assertEqual(loads(dumps(v)), v)
            self.assertEqual(loads(dumps(reg)).ids(), reg.ids())

    def test_limits_are_explicit_and_immutable(self):
        self.assertEqual(limits.LIMITS["MAX_NOTES"], 100_000)
        self.assertEqual(limits.LIMITS["DEFAULT_TIME_BASE"] % 960, 0)
        with self.assertRaises(TypeError):
            limits.LIMITS["MAX_NOTES"] = 1
