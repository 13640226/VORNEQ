"""Strict input validation (fail closed). Error codes are stable and contain no input."""
import hashlib
import json
import re
import unicodedata

from . import flags, normalize

MAX_TAGS = 10
MAX_TAG_CHARS = 32
MAX_RETENTION_DAYS = 3650
_SOURCE_REF = re.compile(r"[A-Za-z0-9._:/-]{0,128}\Z")
_INVISIBLE = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}
BLOCKED_SCOPES = {"project", "organization"}


class MemoryServiceError(Exception):
    code = "memory_error"

    def __init__(self, code=None):
        super().__init__(code or self.code)
        if code:
            self.code = code


class InvalidInput(MemoryServiceError):
    code = "invalid_input"


class ScopeNotAvailable(MemoryServiceError):
    code = "scope_not_available"


def _control(ch):
    code = ord(ch)
    return (code < 0x20 and ch not in "\t\n\r") or 0x7F <= code <= 0x9F or ch in _INVISIBLE


def content(value):
    """Return (clean_content, utf8_bytes)."""
    if not isinstance(value, str):
        raise InvalidInput("invalid_content")
    if "\x00" in value:
        raise InvalidInput("invalid_content")
    clean = "".join(ch for ch in unicodedata.normalize("NFC", value) if not _control(ch)).strip()
    if not clean:
        raise InvalidInput("empty_content")
    size = len(clean.encode("utf-8"))
    if size > flags.limit("max_content_bytes"):
        raise InvalidInput("content_too_large")
    return clean, size


def content_hash(clean):
    return hashlib.sha256(" ".join(normalize.normalize(clean).split()).encode("utf-8")).hexdigest()


def tags(value):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_TAGS:
        raise InvalidInput("invalid_tags")
    out = []
    for tag in value:
        if not isinstance(tag, str):
            raise InvalidInput("invalid_tags")
        tag = unicodedata.normalize("NFC", tag).strip()
        if not tag or len(tag) > MAX_TAG_CHARS or any(_control(ch) for ch in tag):
            raise InvalidInput("invalid_tags")
        if tag not in out:
            out.append(tag)
    return out


def importance(value):
    if type(value) is not int or not 0 <= value <= 10:
        raise InvalidInput("invalid_importance")
    return value


def retention_days(value):
    if value is None:
        return None
    if type(value) is not int or not 1 <= value <= MAX_RETENTION_DAYS:
        raise InvalidInput("invalid_retention")
    return value


def source_ref(value):
    if value is None or value == "":
        return ""
    if not isinstance(value, str) or not _SOURCE_REF.match(value):
        raise InvalidInput("invalid_source_ref")
    return value


def scope(value):
    if value in BLOCKED_SCOPES:
        raise ScopeNotAvailable()
    if value not in ("user", "conversation"):
        raise InvalidInput("invalid_scope")
    return value


def stored_bytes(content_bytes, tag_list, ref):
    return content_bytes + len(json.dumps(tag_list, ensure_ascii=False).encode("utf-8")) + len(ref)
