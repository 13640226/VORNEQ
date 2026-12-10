"""Synthetic equivalence tests; no database, network or device I/O."""
import hashlib
import io
import unittest
from unittest.mock import patch
from apps.ai_core.music_core import serialize as s
from apps.ai_core.music_core.errors import CoreError
from apps.ai_core.tests.test_music_core_v2_fix07 import samples


class Sink:
    def __init__(self):
        self.hash=hashlib.sha256()
        self.n=0
        self.maximum=0

    def write(self, data):
        self.hash.update(data)
        self.n+=len(data)
        self.maximum=max(self.maximum,len(data))
        return len(data)


class StreamTests(unittest.TestCase):
    def assert_equivalent(self, obj):
        raw=s.dumps(obj)
        out=io.BytesIO()
        self.assertEqual(s.write_canonical(obj,out),len(raw))
        self.assertEqual(out.getvalue(),raw)
        self.assertEqual(s.digest(obj),hashlib.sha256(raw).hexdigest())
        self.assertEqual(s.loads(raw),obj)

    def test_all_serializable_contract_types(self):
        inventory=samples()
        self.assertEqual(set(s.TYPES.values())-set(inventory),set())
        for cls in s.TYPES.values():
            with self.subTest(cls=cls.__name__):
                self.assert_equivalent(inventory[cls])

    def test_multichunk_unicode_and_exact_hash(self):
        obj=("Mélodie", "音楽", "🎵", "x"*150000)
        raw=s.dumps(obj)
        out=Sink()
        self.assertEqual(s.write_canonical(obj,out),len(raw))
        self.assertEqual(out.hash.hexdigest(),hashlib.sha256(raw).hexdigest())
        self.assertLessEqual(out.maximum,65536)

    def test_size_cap_exact_boundary(self):
        obj=("abc",)
        n=len(s.dumps(obj))
        with patch.object(s,"MAX_SERIALIZED_BYTES",n):
            self.assert_equivalent(obj)
        with patch.object(s,"MAX_SERIALIZED_BYTES",n-1):
            with self.assertRaisesRegex(CoreError,"SERIAL_SIZE"):
                s.dumps(obj)
            with self.assertRaisesRegex(CoreError,"SERIAL_SIZE"):
                s.write_canonical(obj,Sink())

    def test_noncanonical_values_refused(self):
        for obj in (1.5, "e\u0301", "\ud800", object()):
            for fn in (s.dumps,lambda v:s.write_canonical(v,Sink())):
                with self.subTest(kind=type(obj).__name__):
                    with self.assertRaises(CoreError):
                        fn(obj)

    def test_short_write_and_sink_error(self):
        class Short:
            def write(self,data):
                return len(data)-1
        class Broken:
            def write(self,data):
                raise OSError("synthetic I/O failure")
        for sink in (Short(),Broken()):
            with self.assertRaises(OSError):
                s.write_canonical("abc",sink)

    def test_partial_stage_never_reports_success(self):
        out=Sink()
        with self.assertRaises(CoreError):
            s.write_canonical(("x"*150000,1.5),out)
        self.assertGreater(out.n,0)
        self.assertLessEqual(out.maximum,65536)
