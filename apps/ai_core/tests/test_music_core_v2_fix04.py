"""FIX-04: cold-path optimization must preserve all canonical controls."""
import hashlib
import unittest
from unittest.mock import patch
from fractions import Fraction
from dataclasses import replace
from apps.ai_core.music_core import *
from apps.ai_core.music_core import serialize, limits
from apps.ai_core.tests.test_music_core_v2 import score, track, note, T

class Fix04Tests(unittest.TestCase):
    def test_mixed_tuple_fast_and_reference_bytes(self):
        items=(note(T(0),60),None,MusicEvent(T(1),ControlEvent(7,100),1),
               MusicEvent(T(2),NoteEvent(SoundingPitch(5410000,9),T(1,8),90),2),
               (note(T(3),62),note(T(4),64)), "music")
        raw=dumps(items)
        with patch.object(serialize,"_fast_plain_note",return_value=False):
            self.assertEqual(dumps(items),raw)
        self.assertEqual(loads(raw),serialize._loads_reference(raw))
        self.assertEqual(digest(items),hashlib.sha256(raw).hexdigest())
    def test_forged_numeric_fields_rejected(self):
        # Even if an in-process caller bypasses frozen dataclass protection,
        # optimized serializer must retain the former strict scalar checks.
        fields=(("at","num"),("at","den"),("pitch","numerator"),("pitch","denominator"),
                ("duration","num"),("duration","den"),("payload","velocity"),
                ("payload","voice_index"),("payload","release_velocity"))
        for owner,field in fields:
            for bad in (True,1.0,2**63,-2**63):
                ev=note(T(0),60)
                obj={"at":ev.at,"pitch":ev.payload.sounding,"duration":ev.payload.duration,"payload":ev.payload}[owner]
                # Clone time values rather than corrupting shared ZERO.
                if owner=="at":
                    obj=MusicTime(0,1);ev=replace(ev,at=obj)
                if owner=="duration":
                    obj=MusicTime(1,1);ev=replace(ev,payload=replace(ev.payload,duration=obj))
                object.__setattr__(obj,field,bad)
                for fn in (dumps,digest):
                    with self.assertRaises(CoreError):fn((ev,))
    def test_exact_time_boundary_and_noncanonical(self):
        for d in (1,2,3,7,11,13,480,960):
            for n in (0,1,2,65536,65536*d):
                self.assertEqual(MusicTime.of(n,d,EXTENDED_POLICY).fraction(),Fraction(n,d))
        for args in ((65537,1),(0,2),(2,2),(1,17),(True,1),(1,True)):
            with self.assertRaises(CoreError):MusicTime(*args)
    def test_depth_and_byte_budget_preserved(self):
        ev=note(T(0),60)
        obj=ev
        for _ in range(limits.MAX_JSON_DEPTH):
            obj=(obj,)
        for fn in (dumps,digest):
            with self.assertRaises(CoreError):fn(obj)
        data=dumps((ev,ev))
        with patch.object(serialize,"MAX_SERIALIZED_BYTES",len(data)-1):
            for fn in (dumps,digest):
                with self.assertRaises(CoreError):fn((ev,ev))
        self.assertEqual(loads(data),(ev,ev))
