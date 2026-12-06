"""FIX-02 differential validation of canonical streaming codec."""
import unittest
import hashlib
from dataclasses import replace
from fractions import Fraction
from apps.ai_core.music_core import *
from apps.ai_core.music_core import serialize
from apps.ai_core.tests.test_music_core_v2 import score, track, note, T
from apps.ai_core.music_core.taxonomy import core_registry

class Fix02Tests(unittest.TestCase):
    def test_reference_equivalence(self):
        objects = (score(),core_registry(),new_version(score()),T(1,7),
                   SoundingPitch.from_semitones(Fraction(541,9)),(True,None,123,"\u0645\u0648\u0633\u06cc\u0642\u06cc"))
        for obj in objects:
            b=dumps(obj)
            self.assertEqual(loads(b),serialize._loads_reference(b))
            self.assertEqual(digest(obj),hashlib.sha256(b).hexdigest())
    def test_note_fast_path_validation(self):
        ev=note(T(1),60)
        raw=dumps(ev)
        for a,b in ((b'600000,1',b'600000,0'),(b'600000,1',b'600000,10001'),
                    (b'600000,1',b'600000,01'),(b'600000,1',b'600000.0,1')):
            bad=raw.replace(a,b)
            self.assertNotEqual(bad,raw)
            for fn in (loads,serialize._loads_reference):
                with self.assertRaises(CoreError):fn(bad)
    def test_order_and_budget(self):
        for bad in ((note(T(1),60),note(T(0),64)),(note(T(0),60,T(2)),note(T(1),60))):
            tr=replace(track(),events=bad)
            with self.assertRaises(CoreError):score(tracks=(tr,))
    def test_canonical_rejection(self):
        raw=dumps(T(1,2))
        for bad in (raw+b" ",raw.replace(b'"f":[',b'"f":[ '),raw.replace(b'[1,2]',b'[01,2]'),raw.replace(b'[1,2]',b'[2,4]')):
            for fn in (loads,serialize._loads_reference):
                with self.assertRaises(CoreError):fn(bad)
    def test_stream_hash_large_tuple(self):
        obj=tuple(note(T(i,4),60) for i in range(5000))
        data=dumps(obj)
        self.assertEqual(digest(obj),hashlib.sha256(data).hexdigest())
        self.assertEqual(loads(data),obj)
