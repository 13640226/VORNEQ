"""C01 real symbolic generation, deterministic export, adversarial subset reader."""
import hashlib
import random
import struct
import unittest
from dataclasses import replace
from unittest.mock import patch

from apps.ai_core.music_composer import ComposeSpec, Note, compose, export_midi, validate_midi
from apps.ai_core.music_composer.errors import ComposerError, MidiError
from apps.ai_core.music_composer.models import (
    Chord, Key, MAX_BYTES, MAX_NOTES, PPQ, Score, Section, STYLES,
    TempoEvent, TimeSignature, Track, validate_score,
)
from apps.ai_core.music_composer.scales import KEYS, key_info


GOLDEN = {
    "classical": "5b73ba9adf1d0728fc47f5750731f81d77cb7551701d4ceeab21db0e1ea14b69",
    "pop": "a4171d127129d67f43f589bb65e8343b529817fc64f47b0d9754fa26cdaedbd2",
    "ambient": "12bf22d7300bd32c540aa46de425b331fddb47a2618b40f6536f4ae4baef23d7",
    "jazz": "f333abc7a71b6afff2e7525800dd050722079035530b9bc94b0f7943a79515f5",
}


def chunks(data):
    pos=14
    out=[]
    while pos<len(data):
        assert data[pos:pos+4]==b"MTrk"
        n=int.from_bytes(data[pos+4:pos+8],"big")
        out.append(data[pos+8:pos+8+n])
        pos+=8+n
    assert pos==len(data)
    return out


def replace_chunk(data,i,raw):
    parts=chunks(data)
    parts[i]=raw
    return data[:14]+b"".join(b"MTrk"+struct.pack(">I",len(p))+p for p in parts)


class ComposerTests(unittest.TestCase):
    def test_golden_digests_and_repeatability(self):
        for style,expected in GOLDEN.items():
            with self.subTest(style=style):
                spec=ComposeSpec("A minor",style,100,32,42,4)
                a,b=compose(spec),compose(spec)
                self.assertEqual(a,b)
                data=export_midi(a)
                self.assertEqual(data,export_midi(b))
                self.assertEqual(hashlib.sha256(data).hexdigest(),expected)
                self.assertEqual(validate_midi(data,a)["sha256"],expected)

    def test_seed_changes_composition(self):
        a,b=compose(ComposeSpec(seed=42)),compose(ComposeSpec(seed=43))
        self.assertNotEqual(a.tracks[0].notes,b.tracks[0].notes)
        self.assertNotEqual(export_midi(a),export_midi(b))

    def test_all_keys_styles_and_meters(self):
        count=0
        for key in KEYS:
            for style in STYLES:
                for meter in (3,4):
                    with self.subTest(key=key,style=style,meter=meter):
                        spec=ComposeSpec(key,style,100,4,42,meter)
                        score=compose(spec)
                        report=validate_midi(export_midi(score),score)
                        self.assertEqual(report["end_tick"],4*meter*PPQ)
                        self.assertEqual(report["tracks"],6)
                        self.assertEqual(score.chords[0].degree,0)
                        self.assertEqual(score.chords[-1].degree,0)
                        self.assertEqual(score.chords[-2].degree,4)
                        count+=1
        self.assertEqual(count,240)

    def test_theory_and_arrangement(self):
        for style in STYLES:
            s=compose(ComposeSpec("D minor",style,90,17,13,3))
            _,_,_,scale=key_info(s.key.name)
            self.assertEqual(tuple(t.name for t in s.tracks),("Melody","Harmony","Bass","Arpeggio","Drums"))
            self.assertEqual({t.channel for t in s.tracks},{0,1,2,3,9})
            self.assertEqual(sum(sec.bars for sec in s.sections),17)
            self.assertEqual(s.tracks[0].notes[-1].pitch%12,scale[0])
            self.assertEqual(s.tracks[0].notes[-1].start_tick+s.tracks[0].notes[-1].dur_tick,s.end_tick)
            for track in s.tracks[:4]:
                for note in track.notes:
                    self.assertIn(note.pitch%12,scale)
                    bar=note.start_tick//(s.meter.numerator*PPQ)
                    if track.name in ("Harmony","Bass","Arpeggio"):
                        self.assertIn(note.pitch%12,s.chords[bar].pitch_classes)
            self.assertTrue(all(n.pitch in (36,38,42) for n in s.tracks[4].notes))

    def test_size_range_and_stress(self):
        for bars in (1,2,3,4,8,32,128,256):
            for meter in (3,4):
                s=compose(ComposeSpec("F# major","jazz",400,bars,2**31-1,meter))
                result=validate_midi(export_midi(s),s)
                self.assertLessEqual(result["bytes"],MAX_BYTES)
                self.assertLessEqual(result["notes"],MAX_NOTES)
                self.assertEqual(result["end_tick"],bars*meter*PPQ)

    def test_parameter_rejection(self):
        spec=ComposeSpec()
        bad=[{"key":"maqam"}, {"key":None}, {"style":"rock"}, {"style":[]}, {"seed":True},
             {"seed":-1},{"seed":2**31},{"bars":0},{"bars":257},{"bars":True},
             {"tempo_bpm":19},{"tempo_bpm":401},{"tempo_bpm":120.0},{"meter":6},{"meter":True}]
        for change in bad:
            with self.subTest(change=change),self.assertRaises(ComposerError):
                compose(replace(spec,**change))
        for bad in (None,{},object()):
            with self.assertRaises(ComposerError):
                compose(bad)

    def test_pure_without_network_or_files(self):
        # Imports are complete; the composition path itself is in-memory.
        with patch("socket.socket",side_effect=AssertionError("network")), \
             patch("socket.create_connection",side_effect=AssertionError("network")), \
             patch("builtins.open",side_effect=AssertionError("filesystem")):
            s=compose(ComposeSpec(bars=8))
            self.assertTrue(export_midi(s).startswith(b"MThd"))


class ScoreValidationTests(unittest.TestCase):
    def setUp(self):
        self.s=compose(ComposeSpec(bars=2))
        self.tr=self.s.tracks[0]
        self.note=self.tr.notes[0]

    def test_bad_notes(self):
        for change in ({"pitch":128},{"pitch":True},{"velocity":0},{"velocity":128},
                       {"start_tick":-1},{"dur_tick":0},{"dur_tick":True},{"dur_tick":self.s.end_tick+1},
                       {"cents":100},{"cents":False}):
            tr=replace(self.tr,notes=(replace(self.note,**change),))
            with self.subTest(change=change),self.assertRaises(ComposerError):
                export_midi(replace(self.s,tracks=(tr,)))
        micro=replace(self.s,tracks=(replace(self.tr,notes=(replace(self.note,cents=-50),)),))
        self.assertEqual(validate_score(micro),micro)
        with self.assertRaises(ComposerError):
            export_midi(micro)

    def test_overlap_and_retrigger(self):
        first=Note(60,70,0,100)
        bad=replace(self.tr,notes=(first,Note(60,71,99,100)))
        with self.assertRaises(ComposerError):
            export_midi(replace(self.s,tracks=(bad,)))
        good=replace(self.tr,notes=(first,Note(60,71,100,100)))
        s=replace(self.s,tracks=(good,))
        self.assertEqual(validate_midi(export_midi(s),s)["notes"],2)

    def test_track_identity_and_limits(self):
        variants=[(self.tr,self.tr),(replace(self.tr,channel=9),),
                  (replace(self.tr,percussion=True),),(replace(self.tr,channel=True),),
                  (replace(self.tr,program=128),),(replace(self.tr,notes=()),),
                  (replace(self.tr,name="Conductor"),),(replace(self.tr,name="bad\nname"),),
                  tuple(self.tr for _ in range(17)),
                  (replace(self.tr,notes=(self.note,)*(MAX_NOTES+1)),)]
        for tracks in variants:
            with self.subTest(n=len(tracks)),self.assertRaises(ComposerError):
                export_midi(replace(self.s,tracks=tracks))

    def test_metadata_rejected(self):
        for change in ({"ppq":960},{"version":"future"},{"key":Key("unknown")},
                       {"meter":TimeSignature(4,8)},{"tempos":(TempoEvent(1,100),)},
                       {"tempos":(TempoEvent(0,100),TempoEvent(0,90))},
                       {"tempos":(TempoEvent(0,True),)},{"chords":()},
                       {"chords":(Chord(0,0,(0,1,2)),self.s.chords[1])},
                       {"sections":(Section("A",1,1),)},{"sections":(Section("A",0,1),)}):
            with self.subTest(change=change),self.assertRaises(ComposerError):
                export_midi(replace(self.s,**change))

    def test_tempo_map(self):
        s=replace(self.s,tempos=(TempoEvent(0,90),TempoEvent(PPQ*4,120)))
        data=export_midi(s)
        self.assertEqual(validate_midi(data,s)["end_tick"],s.end_tick)
        self.assertIn(b"\xff\x51\x03",chunks(data)[0])


class MidiValidationTests(unittest.TestCase):
    def setUp(self):
        self.s=compose(ComposeSpec(bars=2,seed=5))
        self.data=export_midi(self.s)

    def reject(self,data):
        with self.assertRaises(MidiError):
            validate_midi(data,self.s)

    def test_header_and_chunk_bounds(self):
        for i in (0,4,7,9,11,13,14,18,21):
            changed=bytearray(self.data)
            changed[i]^=1
            self.reject(bytes(changed))
        self.reject(self.data+b"\x00")
        self.reject(self.data[:-1])
        self.reject(b"\x00"*(MAX_BYTES+1))
        self.reject(bytearray(self.data))

    def test_corrupt_eot_and_vlq(self):
        tr=chunks(self.data)[1]
        self.assertTrue(tr.endswith(b"\xff\x2f\x00"))
        for raw in (tr[:-3],tr+b"\x00",tr[:-1]+b"\x01",b"\x80"+tr,
                    b"\x81\x80\x80\x80\x00"+tr[1:]):
            self.reject(replace_chunk(self.data,1,raw))

    def test_forbidden_event_and_missing_note_pair(self):
        tr=chunks(self.data)[1]
        # Replace first note-on status, after known name/program prefix.
        marker=tr.index(bytes((0x90,self.s.tracks[0].notes[0].pitch,self.s.tracks[0].notes[0].velocity)))
        for status in (0xf0,0xf7,0xb0,0xe0,0x70,0x91):
            raw=tr[:marker]+bytes((status,))+tr[marker+1:]
            self.reject(replace_chunk(self.data,1,raw))
        raw=tr[:marker+2]+b"\x00"+tr[marker+3:]
        self.reject(replace_chunk(self.data,1,raw))

    def test_semantic_comparison(self):
        other=compose(replace(ComposeSpec(bars=2,seed=5),tempo_bpm=101))
        with self.assertRaises(MidiError):
            validate_midi(self.data,other)
        other=compose(ComposeSpec(bars=2,seed=6))
        with self.assertRaises(MidiError):
            validate_midi(self.data,other)

    def test_fixed_seed_bit_mutations(self):
        rng=random.Random(6101)
        for _ in range(200):
            i=rng.randrange(len(self.data))
            data=bytearray(self.data)
            data[i]^=1<<rng.randrange(8)
            with self.subTest(index=i):
                self.reject(bytes(data))
