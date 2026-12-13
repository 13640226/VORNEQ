"""Unicode policy for instructions and string parameters (MM-01-FIX F8).

Persian text needs ZWNJ (U+200C), ZWJ (U+200D) and the directional marks
LRM/RLM/ALM (U+200E, U+200F, U+061C) for mixed RTL/LTR text. Bidi embedding,
override and isolate controls (U+202A..U+202E, U+2066..U+2069) are rejected:
they can reorder what a reader sees without changing the stored bytes.

The result is NFC-normalized; fingerprints are computed over that form.
Unicode tables follow the running Python version, so a character assigned in a
newer Unicode release may be "unassigned" (rejected) on an older interpreter.
Code points are written numerically so this file contains no invisible text.
"""
import unicodedata

from .errors import TextRejected

ALLOWED_FORMAT = frozenset(chr(cp) for cp in (0x200C, 0x200D, 0x200E, 0x200F, 0x061C))
ALLOWED_CONTROL = frozenset({chr(0x0A), chr(0x09)})
REJECTED_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})


def _is_noncharacter(cp):
    return 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFE) == 0xFFFE


def normalize_text(value, *, max_bytes):
    """Return the NFC form of ``value`` or raise ``TextRejected``."""
    if type(value) is not str:
        raise TextRejected("text must be str")
    if type(max_bytes) is not int or max_bytes < 0:
        raise TextRejected("invalid byte limit")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise TextRejected("invalid unicode") from None
    for char in value:
        if char in ALLOWED_CONTROL or char in ALLOWED_FORMAT:
            continue
        if unicodedata.category(char) in REJECTED_CATEGORIES or _is_noncharacter(ord(char)):
            raise TextRejected("disallowed character")
    normalized = unicodedata.normalize("NFC", value)
    if len(normalized.encode("utf-8")) > max_bytes:
        raise TextRejected("text too long")
    return normalized
