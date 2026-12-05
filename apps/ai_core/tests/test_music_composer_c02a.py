"""C02A adversarial generated-subset validation, no operational import."""
import struct
import unittest
from dataclasses import replace
from unittest.mock import patch

from apps.ai_core.music_composer import ComposeSpec, Note, Track, compose, export_midi, validate_midi
from apps.ai_core.music_composer import arrangement, harmony, scales
from apps.ai_core.music_composer.errors import ComposerError, MidiError
from apps.ai_core.music_composer.models import MAX_BYTES, MAX_NOTES, TempoEvent
from apps.ai_core.music_composer.validate import Cursor
from apps.ai_core.tests.test_music_composer_c01 import chunks, replace_chunk


class C02AHardeningTests(unittest.TestCase):
    def setUp(self):
        self.score = compose(ComposeSpec(bars=2, seed=5))
        self.data = export_midi(self.score)

    def test_metadata_flood_rejected_before_chunk_read(self):
        score = compose(ComposeSpec(bars=256))
        data = export_midi(score)
        raw = b"\x00\xff\x03\x00" + b"\x01\xff\x03\x00"*(score.end_tick-1) + b"\x01\xff\x2f\x00"
        attack = replace_chunk(data, 0, raw)
        self.assertLess(len(attack), MAX_BYTES)
        reads = []
        original = Cursor.read
        def observed(cursor, n):
            reads.append(n)
            return original(cursor,n)
        with patch.object(Cursor,"read",observed):
            with self.assertRaisesRegex(MidiError,"track byte budget exceeded"):
                validate_midi(attack,score)
        self.assertEqual(reads,[4,4,2,2,2,4,4])
        self.assertEqual(sum(reads),22)

    def test_small_duplicate_metadata_rejected_immediately(self):
        raw = chunks(self.data)[0]
        # Correct initial name, then unexpected repeated name rather than meter.
        name = b"\x00\xff\x03\x09Conductor"
        self.assertTrue(raw.startswith(name))
        bad = name + b"\x00\xff\x03\x00" + raw[len(name):]
        with self.assertRaisesRegex(MidiError,"unexpected meta event or tick"):
            validate_midi(replace_chunk(self.data,0,bad),self.score)

    def test_meta_length_checked_before_payload(self):
        raw = chunks(self.data)[0]
        bad = raw[:3] + b"\xff\xff\xff\x7f" + raw[4:]
        with self.assertRaisesRegex(MidiError,"unexpected meta length"):
            validate_midi(replace_chunk(self.data,0,bad),self.score)

    def test_input_budget_before_score_validation(self):
        with patch("apps.ai_core.music_composer.validate.validate_score",
                   side_effect=AssertionError("score validation unexpectedly called")):
            for data in (b"", b"x"*(MAX_BYTES+1), bytearray(self.data),memoryview(self.data)):
                with self.subTest(kind=type(data)),self.assertRaisesRegex(MidiError,"invalid byte budget"):
                    validate_midi(data,self.score)

    def test_declared_chunk_size_never_allocated(self):
        bad = self.data[:18]+b"\xff\xff\xff\xff"+self.data[22:]
        with self.assertRaisesRegex(MidiError,"track byte budget exceeded"):
            validate_midi(bad,self.score)

    def test_zero_copy_cursor(self):
        c = Cursor(self.data)
        first = c.read(14)
        self.assertIsInstance(first,memoryview)
        self.assertIs(first.obj,self.data)
        self.assertTrue(first.readonly)
        child = Cursor(c.read(8))
        self.assertIs(child.data.obj,self.data)
        with self.assertRaises(MidiError):
            child.read(2**32)

    def test_exact_music_event_budget(self):
        parts=chunks(self.data)
        raw=parts[1]
        # Insert a duplicate track name before the first program event.
        name = b"\x00\xff\x03\x06Melody"
        self.assertTrue(raw.startswith(name))
        bad=name+b"\x00\xff\x03\x00"+raw[len(name):]
        with self.assertRaises(MidiError):
            validate_midi(replace_chunk(self.data,1,bad),self.score)
        # Truncation and extra EOT rejected, even when within byte cap.
        for raw2 in (raw[:-4],raw+b"\x00\xff\x2f\x00"):
            with self.assertRaises(MidiError):
                validate_midi(replace_chunk(self.data,1,raw2),self.score)

    def test_same_tick_note_on_and_retrigger(self):
        tr=replace(self.score.tracks[0],notes=(Note(60,70,0,100),Note(64,71,0,100),
            Note(60,73,100,100),Note(64,74,100,100)))
        score=replace(self.score,tracks=(tr,))
        data=export_midi(score)
        self.assertEqual(validate_midi(data,score)["notes"],4)
        # Wrong same-tick order (higher pitch on before lower pitch).
        raw=chunks(data)[1]
        marker=b"\x00\x90\x3c\x46\x00\x90\x40\x47"
        self.assertIn(marker,raw)
        changed=raw.replace(marker,marker[4:]+marker[:4],1)
        with self.assertRaises(MidiError):
            validate_midi(replace_chunk(data,1,changed),score)

    def test_note_semantics_checked_at_first_mismatch(self):
        tr=self.score.tracks[0]
        raw=chunks(self.data)[1]
        n=tr.notes[0]
        marker=bytes((0x90|tr.channel,n.pitch,n.velocity))
        i=raw.index(marker)
        bad=raw[:i]+bytes((marker[0],marker[1],marker[2]^1))+raw[i+3:]
        with self.assertRaisesRegex(MidiError,"note-on semantic mismatch"):
            validate_midi(replace_chunk(self.data,1,bad),self.score)

    def test_full_channel_and_tempo_cardinality(self):
        s=compose(ComposeSpec(bars=256))
        tracks=tuple(Track("T"+str(c),c,0,(Note(60,64,0,480),),c==9) for c in range(16))
        tempos=tuple(TempoEvent(i*1920,20+i%381) for i in range(256))
        score=replace(s,tracks=tracks,tempos=tempos)
        d=export_midi(score)
        r=validate_midi(d,score)
        self.assertEqual(r["tracks"],17)
        self.assertEqual(r["notes"],16)

    def test_maximum_note_count(self):
        s=compose(ComposeSpec(bars=256))
        notes=tuple(Note(60,64,i*4,4) for i in range(MAX_NOTES))
        tr=replace(s.tracks[0],notes=notes)
        score=replace(s,tracks=(tr,))
        self.assertEqual(validate_midi(export_midi(score),score)["notes"],MAX_NOTES)
        over=replace(score,tracks=(replace(tr,notes=notes+(Note(60,64,MAX_NOTES*4,4),)),))
        with self.assertRaisesRegex(ComposerError,"note budget exceeded"):
            export_midi(over)

    def test_immutable_style_and_pitch_tables(self):
        for table,key,value in ((arrangement.PROGRAMS,"pop",(0,0,0,0)),
                                (harmony.PROGRESSIONS,"pop",((0,),)),(scales._PC,"C",99)):
            with self.subTest(key=key),self.assertRaises(TypeError):
                table[key]=value
        with self.assertRaises(TypeError):
            harmony.PROGRESSIONS["pop"][0][0]=6
        with self.assertRaises(TypeError):
            arrangement.PROGRAMS["pop"][0]=127

    def test_all_truncation_offsets_small_piece(self):
        score=compose(ComposeSpec(bars=1,style="ambient"))
        data=export_midi(score)
        for end in range(len(data)):
            with self.subTest(end=end),self.assertRaises(MidiError):
                validate_midi(data[:end],score)
