"""Synthetic C02B structural admission tests; no real media or hosted paths."""
import hashlib
import io
import random
import struct
import unittest
import zipfile
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from apps.ai_core.music_composer import ComposeSpec, compose, export_midi
from apps.ai_core.music_composer.intake_lab import inspect_synthetic
from apps.ai_core.music_composer.intake_types import MAX_INPUT, MAX_XML, MAX_NOTES


def smf(*tracks, fmt=1, ppq=480):
    return b"MThd"+struct.pack(">IHHH",6,fmt,len(tracks),ppq)+b"".join(
        b"MTrk"+struct.pack(">I",len(t))+t for t in tracks)

EOT=b"\x00\xff\x2f\x00"
NOTE=b"\x00\x90\x3c\x40\x01\x80\x3c\x00"
ATTR=b"<attributes><divisions>4</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
PITCH=b"<pitch><step>C</step><octave>4</octave></pitch>"
NOTE_XML=b"<note>"+PITCH+b"<duration>16</duration></note>"
REST_XML=b"<note><rest/><duration>16</duration></note>"

def xml_score(body=ATTR+NOTE_XML, extra_part=b"", extra_list=b""):
    return (b'<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0">'
        b'<part-list><score-part id="P1"><part-name>Piano</part-name></score-part>'+extra_list+
        b'</part-list><part id="P1"><measure number="1">'+body+
        b'</measure></part>'+extra_part+b'</score-partwise>')

class MusicC02BTests(unittest.TestCase):
    def accept(self,data,kind,notes):
        r=inspect_synthetic(data,kind)
        self.assertEqual(r.status,"LAB_VALIDATED",r)
        self.assertFalse(r.publication_allowed)
        self.assertEqual(r.sha256,hashlib.sha256(data).hexdigest())
        self.assertEqual(r.structure.notes,notes)
        return r

    def reject(self,data,kind,reason=None):
        r=inspect_synthetic(data,kind)
        self.assertEqual(r.status,"QUARANTINED",r)
        self.assertFalse(r.publication_allowed)
        self.assertIsNone(r.structure)
        if reason:self.assertEqual(r.reason,reason)
        return r

    def test_receipt_immutable_and_no_publication(self):
        r=self.accept(smf(NOTE+EOT,fmt=0),"midi",1)
        with self.assertRaises(FrozenInstanceError):r.publication_allowed=True
        with self.assertRaises(FrozenInstanceError):r.structure.notes=0
        self.assertEqual(self.reject(b"not midi","midi").size,8)

    def test_type_format_and_size_reject(self):
        with patch("apps.ai_core.music_composer.intake_lab.hashlib.sha256",side_effect=AssertionError("unexpected hashing")):
            for d in (bytearray(b"x"),memoryview(b"x"),b"",b"x"*(MAX_INPUT+1)):
                self.assertIsNone(self.reject(d,"midi").sha256)
        self.reject(b"x","mp3","FORMAT_DISABLED")
        self.reject(b"x"*(MAX_XML+1),"musicxml","XML_SIZE")

    def test_generated_midi_styles(self):
        for style in ("classical","pop","ambient","jazz"):
            s=compose(ComposeSpec(bars=256,style=style))
            d=export_midi(s)
            r=self.accept(d,"midi",sum(len(t.notes) for t in s.tracks))
            self.assertEqual(r.structure.tracks_or_parts,6)
            self.assertEqual(r.structure.end_tick,s.end_tick)

    def test_midi_format_zero_velocity_off(self):
        r=self.accept(smf(b"\x00\xc0\x00\x00\x90\x3c\x40\x01\x90\x3c\x00"+EOT,fmt=0),"midi",1)
        self.assertEqual(r.structure.end_tick,1)
        self.assertEqual(r.structure.events,4)

    def test_midi_header_division_and_chunks(self):
        for d in (b"",b"MThd",smf(NOTE+EOT,fmt=2),smf(NOTE+EOT,fmt=0,ppq=0),
                  smf(NOTE+EOT,fmt=0,ppq=0xE728),smf(EOT,NOTE+EOT,fmt=0),
                  smf(NOTE+EOT,fmt=0)+b"junk",
                  smf(NOTE+EOT,fmt=0)[:18]+b"\xff\xff\xff\xff"+NOTE+EOT):
            self.reject(d,"midi")

    def test_midi_note_pairing(self):
        for t in (b"\x00\x80\x3c\x00"+EOT,b"\x00\x90\x3c\x40"+EOT,
                  b"\x00\x90\x3c\x40\x00\x90\x3c\x40"+EOT,
                  b"\x00\x90\x3c\x40\x00\x80\x3c\x00"+EOT,
                  b"\x00\x90\xff\x40"+EOT,b"\x00\x90\x3c\xff"+EOT):
            self.reject(smf(t,fmt=0),"midi")

    def test_midi_commands_and_vlq(self):
        for t in (b"\x00\xf0\x00",b"\x00\xb0\x7b\x00",b"\x00\xe0\x00\x40",
                  b"\x00\x3c\x40",b"\x80\x00\x90\x3c\x40",b"\x81\x81\x81\x81\x00",
                  b"\xff\xff\xff\x7f\x90\x3c\x40"):
            self.reject(smf(t+NOTE+EOT,fmt=0),"midi")

    def test_midi_cross_track_and_eot(self):
        self.reject(smf(EOT,NOTE+EOT,NOTE+EOT),"midi","MIDI_CHANNEL_COLLISION")
        self.reject(smf(NOTE+EOT,NOTE+EOT),"midi","MIDI_STATUS_UNSUPPORTED")
        for t in (NOTE,NOTE+EOT+EOT,NOTE+b"\x00\xff\x2f\x01x"):
            self.reject(smf(t,fmt=0),"midi")

    def test_midi_metadata_flood_and_limits(self):
        # Original flood scale: first name itself violates strict grammar.
        raw=b"\x00\xff\x03\x00"+b"\x01\xff\x03\x00"*491519+EOT
        self.reject(smf(raw,NOTE+EOT),"midi","MIDI_META_NAME")
        # Otherwise valid strictly increasing tempo events exceed aggregate limit.
        tempo=b"\x00\xff\x51\x03\x07\xa1\x20"+b"\x01\xff\x51\x03\x07\xa1\x20"*512
        self.reject(smf(tempo+EOT,NOTE+EOT),"midi","MIDI_META_BUDGET")
        self.reject(smf(b"\x00\xff\x03\x81\x80\x01"+EOT,NOTE+EOT),"midi","MIDI_META_BUDGET")

    def test_midi_maximum_notes_and_excess(self):
        self.accept(smf(NOTE*MAX_NOTES+EOT,fmt=0),"midi",MAX_NOTES)
        self.reject(smf(NOTE*(MAX_NOTES+1)+EOT,fmt=0),"midi","MIDI_NOTE_BUDGET")

    def test_midi_all_truncations(self):
        d=smf(NOTE+EOT,fmt=0)
        for i in range(len(d)):self.reject(d[:i],"midi")

    def test_musicxml_valid_plain_score(self):
        r=self.accept(xml_score(),"musicxml",1)
        self.assertEqual(r.structure.tracks_or_parts,1)
        self.assertEqual(r.structure.division,960)
        self.assertEqual(r.structure.end_tick,3840)

    def test_musicxml_parts_and_rest(self):
        x=xml_score(extra_list=b'<score-part id="P2"><part-name>Bass</part-name></score-part>',
                    extra_part=b'<part id="P2"><measure number="1">'+ATTR+REST_XML+b'</measure></part>')
        self.assertEqual(self.accept(x,"musicxml",1).structure.tracks_or_parts,2)

    def test_xml_dtd_entity_expansion_external_and_pi(self):
        base=xml_score().split(b"?>",1)[1]
        cases=(b'<!DOCTYPE score-partwise [<!ENTITY a "1234567890"><!ENTITY b "&a;&a;&a;&a;">]>',
               b'<!DOCTYPE score-partwise SYSTEM "file:///synthetic-denied.xml">',
               b'<!DOCTYPE score-partwise [<!ENTITY ext SYSTEM "https://invalid.example/test">]>',
               b'<?untrusted data?>',b'<!--comment-->')
        for prefix in cases:self.reject(prefix+base,"musicxml","XML_FORBIDDEN_DECLARATION")
        self.reject(base.replace(b"Piano",b"<![CDATA[Piano]]>"),"musicxml","XML_FORBIDDEN_DECLARATION")

    def test_xml_encoding_namespace_and_attributes(self):
        d=xml_score()
        for bad in (d.decode().encode("utf-16"),d.replace(b"UTF-8",b"ISO-8859-1"),
                    d.replace(b'version="4.0"',b'version="4.0" xmlns="https://invalid.example"'),
                    d.replace(b'<note>',b'<note unknown="x">'),d.replace(b'Piano',b'\xff')):
            self.reject(bad,"musicxml")

    def test_xml_semantics_and_grammar(self):
        for body in (ATTR+NOTE_XML.replace(b"16",b"15"),ATTR+NOTE_XML.replace(b"16",b"17"),
                     NOTE_XML,ATTR+NOTE_XML+ATTR,ATTR+NOTE_XML.replace(b"<step>C",b"<step>H"),
                     ATTR+NOTE_XML.replace(b"<octave>4",b"<octave>999999999"),
                     ATTR+NOTE_XML.replace(b"<pitch>",b"<pitch><step>C</step>"),
                     ATTR+NOTE_XML.replace(b"<duration>",b"<voice>1</voice><duration>"),
                     ATTR+REST_XML):
            self.reject(xml_score(body),"musicxml")
        self.reject(xml_score().replace(b'<part id="P1">',b'<part id="P2">'),"musicxml")
        self.reject(xml_score(extra_list=b'<score-part id="P1"><part-name>Duplicate</part-name></score-part>'),"musicxml")

    def test_xml_limits_and_trailing(self):
        d=xml_score()
        self.reject(d.replace(b"Piano",b"x"*129),"musicxml","XML_LEAF_BUDGET")
        self.reject(d.replace(b"<part-list>",b" "*65537+b"<part-list>"),"musicxml","XML_TEXT_BUDGET")
        self.reject(d+b"<other/>","musicxml")
        self.reject(d.replace(b"<pitch>",b"<pitch>"*20),"musicxml")
        # 256 measures * 16 notes each -> node count exceeds structural cap.
        tiny=NOTE_XML.replace(b"16",b"1")
        measures=b"".join(b'<measure number="'+str(i).encode()+b'">'+(ATTR if i==1 else b"")+tiny*16+b'</measure>' for i in range(1,257))
        prefix=d.split(b'<measure number="1">',1)[0]
        attack=prefix+measures+b"</part></score-partwise>"
        self.reject(attack,"musicxml","XML_STRUCTURE_BUDGET")

    def test_zip_bomb_and_archive_path_never_decompressed(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("../synthetic.xml",b"0"*(8*1024*1024))
        data=f.getvalue()
        with patch("zipfile.ZipFile",side_effect=AssertionError("archive opened")):
            for kind in ("musicxml","midi"):self.reject(data,kind,"ARCHIVE_DISABLED")
        self.reject(b"\x1f\x8bsynthetic","musicxml","ARCHIVE_DISABLED")

    def test_independent_mutations_fail_closed(self):
        rng=random.Random(20261205)
        for kind,d in (("midi",smf(NOTE+EOT,fmt=0)),("musicxml",xml_score())):
            for _ in range(200):
                i=rng.randrange(len(d));bad=d[:i]+bytes([d[i]^(1<<rng.randrange(8))])+d[i+1:]
                r=inspect_synthetic(bad,kind)
                self.assertIn(r.status,("LAB_VALIDATED","QUARANTINED"))
                self.assertFalse(r.publication_allowed)
                if r.status=="QUARANTINED":self.assertIsNone(r.structure)

    def test_direct_scanner_guards_and_immutable_grammar(self):
        from apps.ai_core.music_composer import intake_midi, intake_xml
        from apps.ai_core.music_composer.intake_types import Rejected
        for scanner, limit in ((intake_midi.scan,MAX_INPUT),(intake_xml.scan,MAX_XML)):
            for data in (b"",bytearray(b"x"),b"x"*(limit+1)):
                with self.assertRaises(Rejected):scanner(data)
        for table in (intake_xml.CHILDREN,intake_xml.ATTRS):
            with self.assertRaises(TypeError):table["score-partwise"]=()

    def test_no_io_and_cross_format(self):
        midi=smf(NOTE+EOT,fmt=0);xml=xml_score()
        with patch("builtins.open",side_effect=AssertionError("file IO")),patch("socket.socket",side_effect=AssertionError("network IO")):
            self.accept(midi,"midi",1);self.accept(xml,"musicxml",1)
            self.reject(midi,"musicxml");self.reject(xml,"midi")
