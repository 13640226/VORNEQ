import hashlib
import io
import struct
import unittest

from apps.music_studio.wav_intake import InvalidWav, READ_BLOCK, inspect_wav


def header(n, *, rate=44100, channels=2, bits=16, codec=1):
    align = channels * (bits // 8)
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36+n+(n&1),
                       b"WAVE", b"fmt ", 16, codec, channels, rate,
                       rate*align, align, bits, b"data", n)


class ZeroStream:
    """Synthetic large file; never allocate more than one requested block."""
    def __init__(self, h, size):
        self.h = io.BytesIO(h)
        self.left = size
        self.max_read = 0

    def read(self, n):
        assert 0 < n <= READ_BLOCK
        self.max_read = max(self.max_read, n)
        head = self.h.read(n)
        if head:
            return head
        count = min(n, self.left)
        self.left -= count
        return bytes(count)


class WavIntakeTests(unittest.TestCase):
    def test_exact_hash_and_metadata(self):
        data = header(8) + bytes(range(8))
        r = inspect_wav(io.BytesIO(data))
        self.assertEqual((r.channels, r.sample_rate, r.bits_per_sample, r.frames, r.size),
                         (2, 44100, 16, 2, len(data)))
        self.assertEqual(r.sha256, hashlib.sha256(data).hexdigest())

    def test_genos_three_minutes(self):
        n = 180 * 44100 * 4
        s = ZeroStream(header(n), n)
        r = inspect_wav(s)
        self.assertEqual(r.duration_seconds, 180)
        self.assertEqual(r.size, 31752044)
        self.assertLessEqual(s.max_read, READ_BLOCK)

    def test_24bit_three_minutes(self):
        n = 180 * 48000 * 6
        s = ZeroStream(header(n, rate=48000, bits=24), n)
        r = inspect_wav(s)
        self.assertEqual(r.frames, 8640000)
        self.assertEqual(r.size, 51840044)

    def test_mono24_alignment(self):
        raw = header(3, channels=1, bits=24) + b"abc\x00"
        self.assertEqual(inspect_wav(io.BytesIO(raw)).sha256, hashlib.sha256(raw).hexdigest())

    def test_nonzero_pad(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(3, channels=1, bits=24) + b"abcd"))

    def test_truncated(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(8) + b"abc"))

    def test_trailing(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(4) + b"abcd!"))

    def test_wrong_magic(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(b"CODE"+header(4)[4:]+b"abcd"))

    def test_compressed(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(4, codec=3)+b"abcd"))

    def test_bad_rate(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(4, rate=8000)+b"abcd"))

    def test_bad_frame(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(3)+b"abc\x00"))

    def test_empty(self):
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(header(0)))

    def test_oversize_before_payload(self):
        n = 181 * 44100 * 4
        with self.assertRaisesRegex(InvalidWav, "resource"):
            inspect_wav(io.BytesIO(header(n)))

    def test_inconsistent_riff(self):
        data = bytearray(header(4)+b"abcd")
        data[4:8] = struct.pack("<I", 1)
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(data))

    def test_inconsistent_byte_rate(self):
        data = bytearray(header(4)+b"abcd")
        data[28:32] = struct.pack("<I", 1)
        with self.assertRaises(InvalidWav):
            inspect_wav(io.BytesIO(data))

    def test_short_reads(self):
        class Short(io.BytesIO):
            def read(self, n):
                return super().read(min(n, 3))
        self.assertEqual(inspect_wav(Short(header(8)+bytes(8))).frames, 2)
