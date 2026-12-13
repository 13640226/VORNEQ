"""Stable identifiers and display text.

Identifiers are ASCII-only URNs so they cannot carry homoglyphs or bidi
controls:  <namespace>:<kind>:<path>

  namespace  vorneq                         core records
             user.<owner>                   records created by one user
             device.<vendor>.<model>        mappings for one device model only
  kind       closed set below (what the record is)
  path       lowercase segments separated by "/"

Display names are separate, NFC-normalized, may use any script (Persian,
German, English, ...), and never participate in identity.
"""
import re
import unicodedata
from types import MappingProxyType

from .errors import CoreError, require
from .limits import MAX_ASCII_LABEL, MAX_ID_LENGTH, MAX_TEXT

KINDS = frozenset((
    "genre", "style", "groove", "section", "role", "voice", "family", "instrument",
    "articulation", "sound", "license", "policy", "device", "accidental", "tuning",
    "mode", "patch", "pattern", "param", "key",
))

_SEG = r"[a-z0-9](?:[a-z0-9_.+-]{0,62}[a-z0-9])?"
_NS = r"(?:vorneq|user\.[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?|device\.[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?\.[a-z0-9](?:[a-z0-9.-]{0,46}[a-z0-9])?)"
_ID = re.compile(r"\A(" + _NS + r"):([a-z]+):(" + _SEG + r"(?:/" + _SEG + r"){0,7})\Z")
_SLUG = re.compile(r"\A[a-z0-9](?:[a-z0-9_-]{0,38}[a-z0-9])?\Z")
_LANG = re.compile(r"\A[a-z]{2,3}(?:-[A-Z]{2})?\Z")

# Unicode categories never allowed in display text: controls, format chars
# (includes bidi overrides and zero-width joiners), surrogates, private use,
# unassigned. ZWNJ (U+200C) is allowed because Persian orthography needs it.
_BAD_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"))
_ALLOWED_FORMAT = frozenset(("‌",))


def record_id(value, kind=None, code="ID_INVALID"):
    """Validate a registry id; optionally require its kind."""
    if type(value) is not str or not 1 <= len(value) <= MAX_ID_LENGTH or not value.isascii():
        raise CoreError(code)
    m = _ID.match(value)
    if not m or m.group(2) not in KINDS:
        raise CoreError(code)
    if kind is not None and m.group(2) != kind:
        raise CoreError(code)
    return value


def id_parts(value):
    m = _ID.match(record_id(value))
    return m.group(1), m.group(2), m.group(3)


def optional_id(value, kind, code="ID_INVALID"):
    return None if value is None else record_id(value, kind, code)


def slug(value, code="SLUG_INVALID"):
    if type(value) is not str or not value.isascii() or not _SLUG.match(value):
        raise CoreError(code)
    return value


def ascii_label(value, code="LABEL_INVALID", max_len=MAX_ASCII_LABEL, allow_empty=False):
    """Printable ASCII label with no leading/trailing space (C01-compatible names)."""
    if type(value) is not str:
        raise CoreError(code)
    if not value:
        require(allow_empty, code)
        return value
    require(len(value) <= max_len and value.isascii() and value == value.strip(), code)
    require(all(32 <= ord(c) <= 126 for c in value), code)
    return value


def display_text(value, code="TEXT_INVALID", max_len=MAX_TEXT):
    """Any-script display text: NFC, bounded, no control or bidi-format characters."""
    if type(value) is not str or not 1 <= len(value) <= max_len:
        raise CoreError(code)
    require(unicodedata.is_normalized("NFC", value), code)
    require(value == value.strip(), code)
    for ch in value:
        if unicodedata.category(ch) in _BAD_CATEGORIES and ch not in _ALLOWED_FORMAT:
            raise CoreError(code)
    return value


def language_tag(value, code="LANG_INVALID"):
    if type(value) is not str or not _LANG.match(value):
        raise CoreError(code)
    return value


def display_names(value, code="NAMES_INVALID", max_items=16):
    """Tuple of (language, text) pairs, unique languages, sorted by language."""
    if type(value) is not tuple or not 1 <= len(value) <= max_items:
        raise CoreError(code)
    seen = []
    for pair in value:
        if type(pair) is not tuple or len(pair) != 2:
            raise CoreError(code)
        language_tag(pair[0], code)
        display_text(pair[1], code)
        seen.append(pair[0])
    require(seen == sorted(set(seen)), code)
    return value


NAMESPACE_CORE = "vorneq"
MAPPING_KINDS_IN_DEVICE_NAMESPACE = MappingProxyType({k: True for k in ("voice", "sound", "device", "style", "pattern", "patch")})
