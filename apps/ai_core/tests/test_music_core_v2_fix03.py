"""FIX-03: exact bounds, adversarial canonical streaming and deterministic output."""
import hashlib
import unittest
from unittest.mock import patch
from fractions import Fraction
from dataclasses import replace
from apps.ai_core.music_core import *
from apps.ai_core.music_core import serialize, limits
from apps.ai_core.tests.test_music_core_v2 import score, track, note, T

class Fix03Tests(unittest.TestCase):
    def test_strict_numeric_types(self):
        class IntSubclass(int): pass
        for bad in (True, False, 1.0, IntSubclass(1)):
            for fn in (lambda: MusicTime.of(bad), lambda: MusicTime.of(1,bad),
                       lambda: SoundingPitch.from_midi(bad), lambda: SoundingPitch.from_midi(60,bad)):
                with self.assertRaises(CoreError): fn()
    def test_exact_time_and_pitch_grid(self):
        for d in (1,2,3,4,5,7,8,11,13,480,960):
            for n in range(100):
                f=Fraction(n,d)
                self.assertEqual(MusicTime.of(n,d,EXTENDED_POLICY).fraction(),f)
        for n in range(128):
            for c in (-99,0,99):
                if n==0 and c<0:
                    with self.assertRaises(CoreError): SoundingPitch.from_midi(n,c)
                else:
                    self.assertEqual(SoundingPitch.from_midi(n,c).centicents,n*10000+c*100)
    def test_fast_path_bytes_and_ties(self):
        for i in range(100):
            ev=MusicEvent(T(i,4),NoteEvent(SoundingPitch.from_semitones(Fraction(541,9)),T(1,8),i%127+1),i)
            b=dumps(ev)
            with patch.object(serialize,"_fast_plain_note",return_value=False):
                self.assertEqual(dumps(ev),b)
            self.assertEqual(loads(b),serialize._loads_reference(b))
            self.assertEqual(digest(ev),hashlib.sha256(b).hexdigest())
    def test_early_typed_array_bound(self):
        # The third item is malformed; parser must reject the bound before reading it.
        reader=serialize._Reader("[0,1,malformed]")
        with self.assertRaises(CoreError) as cm:
            reader.value(array_limit=(2,"TEST_BUDGET"))
        self.assertEqual(cm.exception.code,"TEST_BUDGET")
        for (tag,idx),(bound,code) in serialize._ARRAY_LIMITS.items():
            self.assertGreater(bound,0)
        data=dumps(score())
        self.assertEqual(loads(data),serialize._loads_reference(data))
    def test_surrogate_rejected(self):
        for fn in (dumps,digest):
            with self.assertRaises(CoreError):fn(chr(0xd800))
    def test_malformed_stream(self):
        prefix=b'{"format":"vorneq-music-core","root":'
        tail=b',"version":2}'
        for root in (b'['*200+b']'*200,b'9'*10000,b'1.0',b'NaN',b'{"@":"Unknown","f":[]}',b'{"@":"MusicTime","@":"MusicTime","f":[1,1]}',b'"\\ud800"'):
            with self.assertRaises(CoreError):loads(prefix+root+tail)
