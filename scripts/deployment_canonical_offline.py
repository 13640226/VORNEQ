"""Restricted canonical JSON profile for synthetic signed payloads (W-04).

This is a serialization profile, not a cryptographic primitive, and it is NOT a reviewed
RFC 8785 implementation. To avoid RFC 8785's number-serialization rules entirely, floats,
NaN/Infinity and integers outside the safe range are refused. Object keys are sorted by
UTF-16 code units, as RFC 8785 requires. Full R5.1 wire-contract compliance remains NOT_QUALIFIED.
"""
import json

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

def _enc(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if type(v) is int:
        return str(v)
    if type(v) is str:
        return json.dumps(v, ensure_ascii=False)
    if type(v) in (list, tuple):
        return "[" + ",".join(_enc(x) for x in v) + "]"
    items = sorted(v.items(), key=lambda kv: kv[0].encode("utf-16-be"))
    return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + _enc(x) for k, x in items) + "}"

def canonical_bytes(v):
    _check(v)
    return _enc(v).encode("utf-8")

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
