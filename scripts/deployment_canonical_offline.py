"""Canonical JSON for synthetic signed payloads (W-04, Workstream A).

Serialization is delegated to the reviewed, pinned package rfc8785==0.1.4 (Trail of Bits,
Apache-2.0, no runtime dependencies), which implements RFC 8785 (JCS).

The checks in this module are an APPLICATION-LEVEL SCHEMA RESTRICTION, distinct from RFC 8785
compliance: floats, integers outside the safe range, non-string keys, unsupported types and
lone surrogates are refused before serialization. Full R5.1 wire-contract compliance remains
NOT_QUALIFIED.
"""
import json
import rfc8785

MAX_SAFE_INT = 2**53 - 1
MAX_DEPTH = 32

def _check(v, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("nesting too deep")
    if v is None or type(v) is bool:
        return
    if type(v) is int:
        if abs(v) > MAX_SAFE_INT:
            raise ValueError("integer outside safe range")
        return
    if type(v) is str:
        v.encode("utf-8")  # rejects lone surrogates
        return
    if type(v) in (list, tuple):
        for x in v:
            _check(x, depth + 1)
        return
    if type(v) is dict:
        for k, x in v.items():
            if type(k) is not str:
                raise ValueError("non-string key")
            k.encode("utf-8")
            _check(x, depth + 1)
        return
    raise ValueError("unsupported type: " + type(v).__name__)

def canonical_bytes(v):
    _check(v)
    return rfc8785.dumps(v)

def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate key")
        out[k] = v
    return out

def _refuse_float(_):
    raise ValueError("floats are refused")

def _refuse_constant(_):
    raise ValueError("non-finite numbers are refused")

def strict_loads(data):
    """Parse bytes, refusing duplicate keys, floats and non-finite constants."""
    obj = json.loads(data.decode("utf-8", errors="strict"),
                     object_pairs_hook=_pairs,
                     parse_float=_refuse_float,
                     parse_constant=_refuse_constant)
    _check(obj)
    return obj

def require_canonical(data):
    """Return the parsed value only if the bytes are exactly the canonical encoding."""
    obj = strict_loads(data)
    if canonical_bytes(obj) != data:
        raise ValueError("non-canonical encoding")
    return obj
