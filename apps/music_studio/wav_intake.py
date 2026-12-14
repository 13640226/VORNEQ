"""MUSIC-PLAYBACK-03A: bounded, read-only canonical PCM WAV qualification.

No storage, decoding, playback, request handling, or ownership claim here.
Caller must provide a private immutable snapshot or a single-pass tee into
quarantine; never validate one stream and persist unrelated bytes.
"""
from dataclasses import dataclass
import hashlib
import struct
from typing import BinaryIO

MAX_SECONDS = 180
MAX_BYTES = 64 * 1024 * 1024
READ_BLOCK = 64 * 1024


class InvalidWav(ValueError):
    """The input is outside the deliberately narrow PCM import contract."""


@dataclass(frozen=True)
class WavMetadata:
    sample_rate: int
    channels: int
    bits_per_sample: int
    frames: int
    size: int
    sha256: str

    @property
    def duration_seconds(self):
        return self.frames / self.sample_rate


def _read_exact(stream, length):
    data = bytearray()
    while len(data) < length:
        part = stream.read(length - len(data))
        if not isinstance(part, bytes) or not part or len(part) > length - len(data):
            raise InvalidWav("truncated or invalid binary stream")
        data.extend(part)
    return bytes(data)


def inspect_wav(stream: BinaryIO) -> WavMetadata:
    """Consume one RIFF/WAVE PCM file, hashing exact bytes in bounded blocks.

    Phase 03A admits only fmt(16) followed by data, with optional mandatory
    zero alignment byte. Other valid WAV layouts/codecs are not supported yet.
    No allocation proportional to the declared payload length.
    """
    header = _read_exact(stream, 44)
    (riff, riff_size, wave, fmt, fmt_size, codec, channels, rate,
     byte_rate, align, bits, data_tag, data_size) = struct.unpack(
        "<4sI4s4sIHHIIHH4sI", header)
    if (riff, wave, fmt, fmt_size, data_tag) != (b"RIFF", b"WAVE", b"fmt ", 16, b"data"):
        raise InvalidWav("unsupported WAV chunk layout")
    if codec != 1 or channels not in (1, 2) or rate not in (44100, 48000) or bits not in (16, 24):
        raise InvalidWav("unsupported PCM format")
    frame_size = channels * (bits // 8)
    if align != frame_size or byte_rate != rate * frame_size:
        raise InvalidWav("inconsistent PCM header")
    if data_size == 0 or data_size % frame_size:
        raise InvalidWav("invalid PCM frame count")
    frames = data_size // frame_size
    padding = data_size & 1
    size = 44 + data_size + padding
    if riff_size != size - 8:
        raise InvalidWav("inconsistent RIFF size")
    if size > MAX_BYTES or frames > MAX_SECONDS * rate:
        raise InvalidWav("WAV resource limit exceeded")
    digest = hashlib.sha256(header)
    remaining = data_size
    while remaining:
        block = _read_exact(stream, min(READ_BLOCK, remaining))
        digest.update(block)
        remaining -= len(block)
    if padding:
        pad = _read_exact(stream, 1)
        if pad != b"\x00":
            raise InvalidWav("invalid PCM alignment")
        digest.update(pad)
    if stream.read(1) != b"":
        raise InvalidWav("trailing data")
    return WavMetadata(rate, channels, bits, frames, size, digest.hexdigest())
