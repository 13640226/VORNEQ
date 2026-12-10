"""Direct text decoding retains byte identity and all canonical checks."""
import hashlib
import unittest
from unittest.mock import patch
from apps.ai_core.music_core import serialize as s
from apps.ai_core.music_core.errors import CoreError
from apps.ai_core.tests.test_music_core_v2_fix07 import samples

class TextDecoderTests(unittest.TestCase):
    def test_inventory_and_digest(self):
        inv=samples()
        self.assertEqual(set(s.TYPES.values())-set(inv),set())
        for cls in s.TYPES.values():
            with self.subTest(cls=cls.__name__):
                obj=inv[cls]
                raw=s.dumps(obj)
                self.assertEqual(s.loads_text(raw.decode("utf-8"),expected_digest=hashlib.sha256(raw).hexdigest()),s.loads(raw))

    def test_multilingual_and_exact_bytes(self):
        for obj in (("Mélodie","فارسی","音楽","🎵"),("ASCII","\n","\"","\\")):
            raw=s.dumps(obj)
            self.assertEqual(s.dumps(s.loads_text(raw.decode())),raw)

    def test_wrong_digest_precedes_object_parsing(self):
        raw=s.dumps(("test",))
        with patch.object(s,"_load_canonical_text",side_effect=AssertionError("must not parse")):
            with self.assertRaisesRegex(CoreError,"SERIAL_DIGEST_MISMATCH"):
                s.loads_text(raw.decode(),expected_digest="0"*64)

    def test_canonical_rejection_matches_byte_decoder(self):
        raw=s.dumps(("test",))
        for text in (raw.decode().replace(":",": ",1),raw.decode()+" ",raw.decode().replace("test","e\u0301"),""):
            with self.subTest(text=text):
                with self.assertRaises(CoreError):s.loads(text.encode())
                with self.assertRaises(CoreError):s.loads_text(text)

    def test_strict_text_and_encoding(self):
        class Sub(str):pass
        for bad in (b"{}",Sub("{}"),"\ud800"):
            with self.assertRaises(CoreError):s.loads_text(bad)

    def test_size_and_charge_limits_unchanged(self):
        raw=s.dumps(("🎵",))
        for key,value in (("MAX_SERIALIZED_BYTES",len(raw)-1),("MAX_DECODE_CHARGE",100)):
            with patch.object(s,key,value):
                with self.assertRaises(CoreError):s.loads(raw)
                with self.assertRaises(CoreError):s.loads_text(raw.decode())
