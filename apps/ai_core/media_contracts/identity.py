"""Canonical serialization, content fingerprint and idempotency key.

Two separate identities (MM-01-FIX):

* ``IdempotencyKey(actor_ref, request_uuid)`` - what the client sends to make
  a retry safe.
* ``content fingerprint`` - SHA-256 over the canonical request *content*. The
  request UUID is deliberately excluded, so a double submit with a fresh UUID
  is detectable as ``POSSIBLE_DUPLICATE``.

``classify`` is a pure function over records the caller passes in. It is NOT
durable replay protection: that needs persisted admission records and receipts.
"""
import hashlib
import json
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from uuid import UUID

from .errors import ContractViolation, IdempotencyConflict

REQUEST_DOMAIN = b"vorneq.mm.request.v2\n"
TARIFF_DOMAIN = b"vorneq.mm.tariff.v1\n"
_MAX_DEPTH = 16


def _canon(value, depth=0):
    if depth > _MAX_DEPTH:
        raise ContractViolation("canonical value too deep")
    if value is None or type(value) is bool:
        return value
    if type(value) is int:
        return value
    if isinstance(value, Enum):
        return _canon(value.value, depth + 1)
    if type(value) is str:
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ContractViolation("invalid unicode in canonical value") from None
        return unicodedata.normalize("NFC", value)
    if type(value) is UUID:
        return str(value)
    if type(value) is datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ContractViolation("naive datetime")
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if type(value) in (tuple, list):
        return [_canon(item, depth + 1) for item in value]
    if type(value) is frozenset:
        items = [_canon(item, depth + 1) for item in value]
        if not all(type(item) is str for item in items):
            raise ContractViolation("only string sets are canonical")
        return sorted(items)
    if type(value) is dict:
        out = {}
        for key, item in value.items():
            if type(key) is not str:
                raise ContractViolation("canonical keys must be str")
            out[unicodedata.normalize("NFC", key)] = _canon(item, depth + 1)
        if len(out) != len(value):
            raise ContractViolation("keys collide after normalization")
        return out
    # float, Decimal, bytes, arbitrary objects: never canonical.
    raise ContractViolation(f"type {type(value).__name__} is not canonical")


def canonical_bytes(value):
    return json.dumps(_canon(value), ensure_ascii=False, separators=(",", ":"),
                      sort_keys=True, allow_nan=False).encode("utf-8")


def digest(value, *, domain):
    if type(domain) is not bytes or not domain:
        raise ContractViolation("domain separation required")
    return hashlib.sha256(domain + canonical_bytes(value)).hexdigest()


def is_sha256_hex(value):
    return (type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


@dataclass(frozen=True)
class IdempotencyKey:
    actor_ref: int
    request_uuid: UUID

    def __post_init__(self):
        if type(self.actor_ref) is not int or self.actor_ref <= 0:
            raise ContractViolation("invalid actor reference")
        if type(self.request_uuid) is not UUID or self.request_uuid.int == 0:
            raise ContractViolation("invalid request uuid")


class Admission(str, Enum):
    NEW = "new"
    SAME_REQUEST = "same_request"            # reconcile; never re-dispatch blindly
    POSSIBLE_DUPLICATE = "possible_duplicate"  # same content, new key: flag, not reject


def classify(prior, key, fingerprint):
    """Compare against caller-supplied ``(IdempotencyKey, fingerprint)`` records."""
    if type(key) is not IdempotencyKey or not is_sha256_hex(fingerprint):
        raise ContractViolation("invalid identity")
    # Validate the entire supplied inventory before returning a result.
    # This is not a trusted/durable admission store.
    seen = {}
    duplicate = False
    same = False
    for record in prior:
        if type(record) not in (tuple, list) or len(record) != 2:
            raise ContractViolation("malformed prior record")
        old_key, old_fp = record
        if type(old_key) is not IdempotencyKey or not is_sha256_hex(old_fp):
            raise ContractViolation("invalid prior record")
        if old_key in seen and seen[old_key] != old_fp:
            raise IdempotencyConflict("contradictory prior request records")
        seen[old_key] = old_fp
        if old_key == key:
            if old_fp != fingerprint:
                raise IdempotencyConflict("same request uuid with different content")
            same = True
        elif old_fp == fingerprint and old_key.actor_ref == key.actor_ref:
            duplicate = True
    if same:
        return Admission.SAME_REQUEST
    return Admission.POSSIBLE_DUPLICATE if duplicate else Admission.NEW
