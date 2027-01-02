import unittest
from scripts.deployment_canonical_offline import canonical_bytes, strict_loads, require_canonical, MAX_SAFE_INT

class CanonicalTests(unittest.TestCase):
    def test_key_order_independent_of_insertion(self):
        a = canonical_bytes({"b": 1, "a": 2})
        b = canonical_bytes({"a": 2, "b": 1})
        self.assertEqual(a, b)
        self.assertEqual(a, b'{"a":2,"b":1}')
    def test_utf16_key_ordering_not_codepoint(self):
        # U+1F600 (surrogate pair 0xD83D...) sorts before U+E000 in UTF-16 code units.
        out = canonical_bytes({"\ue000": 1, "\U0001F600": 2})
        self.assertLess(out.index("\U0001F600".encode("utf-8")), out.index("\ue000".encode("utf-8")))
    def test_control_characters_escaped_lowercase(self):
        self.assertEqual(canonical_bytes("\x01\n\t\"\\"), b'"\\u0001\\n\\t\\"\\\\"')
    def test_no_whitespace_and_null_bool(self):
        self.assertEqual(canonical_bytes([None, True, False, 0]), b"[null,true,false,0]")
    def test_floats_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"x": 1.5})
    def test_unsafe_integer_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes(MAX_SAFE_INT + 1)
    def test_bool_is_not_treated_as_integer_range(self):
        self.assertEqual(canonical_bytes(True), b"true")
    def test_unsupported_types_refused(self):
        for bad in (b"raw", {1, 2}, object()):
            with self.subTest(bad=type(bad).__name__):
                with self.assertRaises(ValueError):
                    canonical_bytes(bad)
    def test_non_string_key_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes({1: "x"})
    def test_lone_surrogate_refused(self):
        with self.assertRaises(ValueError):
            canonical_bytes("\ud800")
    def test_duplicate_keys_refused_on_parse(self):
        with self.assertRaises(ValueError):
            strict_loads(b'{"a":1,"a":2}')
    def test_floats_and_nonfinite_refused_on_parse(self):
        for raw in (b'{"x":1.0}', b'{"x":NaN}', b'{"x":Infinity}'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    strict_loads(raw)
    def test_non_canonical_bytes_refused(self):
        with self.assertRaises(ValueError):
            require_canonical(b'{"b":1, "a":2}')
        with self.assertRaises(ValueError):
            require_canonical(b'{"b":1,"a":2}')
    def test_canonical_bytes_accepted_and_roundtrip(self):
        obj = {"v": 1, "name": "Ä\u2028", "list": [1, None, True]}
        raw = canonical_bytes(obj)
        self.assertEqual(require_canonical(raw), obj)
    def test_bad_utf8_refused_on_parse(self):
        with self.assertRaises(UnicodeDecodeError):
            strict_loads(b'{"a":"\xff"}')
