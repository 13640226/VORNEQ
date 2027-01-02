"""RFC 8785 (JCS) reference vectors taken from the RFC text (rfc-editor, rfc8785.txt).

These check the pinned serializer (rfc8785==0.1.4) and this repository's wrapper against the
RFC's own examples, not against expectations recalled from memory. They do not by themselves
establish full R5.1 wire-contract compliance.
"""
import json
import struct
import unittest
import rfc8785
from scripts.deployment_canonical_offline import canonical_bytes, require_canonical

# RFC 8785 section 3.2.3 sorting test data. The emoji key is written as a single code point;
# "\ud83d\ude00" in Python source would be two lone surrogates, not the emoji.
SORT_INPUT = {
    "\u20ac": "Euro Sign",
    "\r": "Carriage Return",
    "\ufb33": "Hebrew Letter Dalet With Dagesh",
    "1": "One",
    "\U0001F600": "Emoji: Grinning Face",
    "\u0080": "Control",
    "\u00f6": "Latin Small Letter O With Diaeresis",
}
SORT_EXPECTED = ["\r", "1", "\u0080", "\u00f6", "\u20ac", "\U0001F600", "\ufb33"]

# RFC 8785 Appendix B: IEEE 754 double (hex) and expected JSON representation.
NUMBER_SAMPLES = [
    ("0000000000000000", "0"),
    ("8000000000000000", "0"),
    ("0000000000000001", "5e-324"),
    ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"),
    ("ffefffffffffffff", "-1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"),
    ("c340000000000000", "-9007199254740992"),
    ("44b52d02c7e14af6", "1e+23"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("41b3de4355555555", "333333333.3333333"),
    ("becbf647612f3696", "-0.0000033333333333333333"),
]

class RFC8785Vectors(unittest.TestCase):
    def test_utf16_sort_order_matches_rfc_3_2_3(self):
        out = rfc8785.dumps(SORT_INPUT)
        keys = list(json.loads(out.decode("utf-8"), object_pairs_hook=dict).keys())
        self.assertEqual(keys, SORT_EXPECTED)

    def test_wrapper_sort_order_matches_rfc_3_2_3(self):
        out = canonical_bytes(SORT_INPUT)
        keys = list(json.loads(out.decode("utf-8"), object_pairs_hook=dict).keys())
        self.assertEqual(keys, SORT_EXPECTED)

    def test_number_serialization_matches_appendix_b(self):
        for hx, expected in NUMBER_SAMPLES:
            value = struct.unpack(">d", bytes.fromhex(hx))[0]
            with self.subTest(hx=hx):
                self.assertEqual(rfc8785.dumps(value).decode("ascii"), expected)

    def test_control_character_escaping(self):
        obj = {"a": "\x00\x1f\"\\\n"}
        self.assertEqual(canonical_bytes(obj), b'{"a":"\\u0000\\u001f\\"\\\\\\n"}')

    def test_non_ascii_is_not_escaped(self):
        self.assertEqual(canonical_bytes({"k": "\u00f6"}), '{"k":"\u00f6"}'.encode("utf-8"))

    def test_canonical_bytes_round_trip_through_require_canonical(self):
        raw = canonical_bytes(SORT_INPUT)
        self.assertEqual(require_canonical(raw), SORT_INPUT)

    def test_non_canonical_order_rejected(self):
        with self.assertRaises(ValueError):
            require_canonical(b'{"b":1,"a":2}')
