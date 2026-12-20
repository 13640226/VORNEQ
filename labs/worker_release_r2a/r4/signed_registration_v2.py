"""Synthetic offline verifier prototype; no database write or runtime grant."""
import json
import re
import uuid
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DOMAIN = "VORNEQ-R4-LAB-REGISTRATION-V2"
FIELDS = frozenset(("domain","auth_id","comment_id","operation_id","epoch",
                    "service","environment","candidate","evidence_digest",
                    "witness_digest","attempt_xid","database_identity",
                    "issued_at","expires_at","key_id","incarnation","checkpoint"))

def verify_registration(payload, signature, trusted_keys, expected, now):
    if type(payload) is not dict or set(payload) != FIELDS:
        raise ValueError("R4_FIELDS")
    if payload["domain"] != DOMAIN or payload["environment"] != "lab":
        raise ValueError("R4_DOMAIN")
    if payload["service"] != "image-worker":
        raise ValueError("R4_SERVICE")
    for field in FIELDS - {"comment_id","checkpoint"}:
        if type(payload[field]) is not str or not payload[field] or len(payload[field]) > 256:
            raise ValueError("R4_FIELD_TYPE")
    if type(payload["comment_id"]) is not int or not 0 < payload["comment_id"] < 2**63:
        raise ValueError("R4_COMMENT")
    if type(payload["checkpoint"]) is not int or not 0 < payload["checkpoint"] < 2**63:
        raise ValueError("R4_CHECKPOINT")
    for field in ("operation_id","epoch","incarnation"):
        if str(uuid.UUID(payload[field])) != payload[field]:
            raise ValueError("R4_UUID")
    for field, size in (("candidate",40),("evidence_digest",64),("witness_digest",64)):
        if not re.fullmatch("[0-9a-f]{%d}" % size,payload[field]):
            raise ValueError("R4_DIGEST")
    if not re.fullmatch("[1-9][0-9]{0,19}",payload["attempt_xid"]) or int(payload["attempt_xid"]) >= 2**64:
        raise ValueError("R4_XID")
    for field in ("incarnation","checkpoint","database_identity","epoch","candidate","operation_id","attempt_xid",
                  "auth_id","comment_id","evidence_digest","witness_digest","service","environment"):
        if field not in expected or payload[field] != expected[field]:
            raise ValueError("R4_CONTEXT")
    if now.tzinfo is None:
        raise ValueError("R4_CLOCK")
    issued = datetime.strptime(payload["issued_at"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    expires = datetime.strptime(payload["expires_at"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if not issued <= now < expires or (expires-issued).total_seconds() > 1800:
        raise ValueError("R4_FRESHNESS")
    key = trusted_keys.get(payload["key_id"])
    if not isinstance(key,Ed25519PublicKey) or type(signature) is not bytes or len(signature)!=64:
        raise ValueError("R4_TRUST")
    canonical = json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    key.verify(signature,canonical)
    return canonical

# Trust provisioning and authoritative context must be supplied by a separately
# qualified coordinator. This pure verifier neither consumes replay IDs nor
# authenticates a database connection. No SQL registration grant is enabled.
