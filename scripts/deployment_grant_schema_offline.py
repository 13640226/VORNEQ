"""R5.1 grant wire contract validator (offline, synthetic). Workstream A3.

Implements the proposed grant contract of docs/governance/DEPLOYMENT_AUTHORITY_R5_SPEC_V1.md
section 5. It validates envelopes and payloads; it does NOT issue, activate or admit grants.
Engineering bounds below are the spec's proposed defaults, not approved operational policy.
Operational qualification remains NOT_QUALIFIED.
"""
import base64
import re
from datetime import datetime, timezone
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from scripts.deployment_canonical_offline import canonical_bytes, require_canonical

GRANT_DOMAIN = b"VORNEQ-DEPLOY-GRANT-V1\x00"
SCHEMA_VERSION = "1.1"
PROTOCOL_DOMAIN = "VORNEQ-DEPLOY-GRANT-V1"
SIGNATURE_PROFILE = "Ed25519/JCS-V1"
MAX_EPOCH = 2**53 - 1
MAX_GRANT_TTL_SECONDS = 30 * 60   # proposed default (spec section 5), not approved

FIELDS = frozenset({
    "schema_version", "protocol_domain", "signature_profile", "key_epoch", "policy_epoch",
    "authorization_id", "nonce", "owner_key_id", "owner_account_id",
    "repository_id", "repository_full_name", "environment", "provider",
    "workspace_id", "service_id", "commit_sha", "tree_sha", "artifact_digest",
    "config_manifest_digest", "evidence_manifest_digest", "evaluator_digest",
    "operation", "reason_code", "incident_ref", "grant_intent",
    "issued_at", "not_before", "expires_at",
})

UUID4_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
DECIMAL_RE = re.compile(r"^(0|[1-9][0-9]*)$")          # canonical unsigned decimal
OPAQUE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
REASON_CODE_RE = re.compile(r"^[A-Z0-9_]{1,64}$")
INCIDENT_RE = re.compile(r"^[A-Za-z0-9#._/-]{1,128}$")
# ASCII digits only: \d would also accept other Unicode digits, i.e. a second spelling of the same instant.
TIMESTAMP_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")

class GrantError(ValueError):
    pass

def _re(value, pattern, name):
    if type(value) is not str or not pattern.fullmatch(value):
        raise GrantError("malformed field: " + name)

def _int(value, name):
    if type(value) is not int or not (0 <= value <= MAX_EPOCH):
        raise GrantError("epoch out of range or not an integer: " + name)

def _timestamp(value, name):
    if type(value) is not str or not TIMESTAMP_RE.fullmatch(value):
        raise GrantError("timestamp format: " + name)
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as e:
        raise GrantError("timestamp invalid: " + name) from e
    return int(dt.timestamp())

def validate_payload(p, *, direct_active_authorized=False, adopted_exception_policy=False):
    """Validate the unsigned payload. Returns the grant_intent. Raises GrantError."""
    if type(p) is not dict:
        raise GrantError("payload is not an object")
    missing = FIELDS - set(p)
    unknown = set(p) - FIELDS
    if missing or unknown:
        raise GrantError("field set mismatch missing=%s unknown=%s" % (sorted(missing), sorted(unknown)))
    if p["schema_version"] != SCHEMA_VERSION:
        raise GrantError("schema_version")
    if p["protocol_domain"] != PROTOCOL_DOMAIN:
        raise GrantError("protocol_domain")
    if p["signature_profile"] != SIGNATURE_PROFILE:
        raise GrantError("signature_profile")
    _int(p["key_epoch"], "key_epoch")
    _int(p["policy_epoch"], "policy_epoch")
    _re(p["authorization_id"], UUID4_RE, "authorization_id")
    _re(p["nonce"], UUID4_RE, "nonce")
    _re(p["owner_key_id"], OPAQUE_ID_RE, "owner_key_id")
    _re(p["owner_account_id"], DECIMAL_RE, "owner_account_id")
    _re(p["repository_id"], DECIMAL_RE, "repository_id")
    _re(p["repository_full_name"], REPO_NAME_RE, "repository_full_name")
    if p["environment"] not in ("staging", "production"):
        raise GrantError("environment")
    for name in ("provider", "workspace_id", "service_id"):
        _re(p[name], OPAQUE_ID_RE, name)
    _re(p["commit_sha"], SHA40_RE, "commit_sha")
    _re(p["tree_sha"], SHA40_RE, "tree_sha")
    for name in ("artifact_digest", "config_manifest_digest", "evidence_manifest_digest", "evaluator_digest"):
        _re(p[name], SHA256_DIGEST_RE, name)
    op = p["operation"]
    if op not in ("DEPLOY", "REDEPLOY", "ROLLBACK"):
        raise GrantError("operation")
    rc, inc = p["reason_code"], p["incident_ref"]
    if op == "DEPLOY":
        if type(rc) is not str or not REASON_CODE_RE.fullmatch(rc):
            raise GrantError("reason_code required for DEPLOY")
        if inc is not None:
            raise GrantError("incident_ref must be null for DEPLOY")
    else:
        if not adopted_exception_policy:
            raise GrantError("REDEPLOY/ROLLBACK denied without adopted exception policy")
        if type(rc) is not str or not REASON_CODE_RE.fullmatch(rc):
            raise GrantError("reason_code required for " + op)
        if type(inc) is not str or not INCIDENT_RE.fullmatch(inc):
            raise GrantError("exact incident_ref required for " + op)
    intent = p["grant_intent"]
    if intent not in ("DIRECT_ACTIVE", "CONDITIONAL"):
        raise GrantError("grant_intent")
    if intent == "DIRECT_ACTIVE" and not direct_active_authorized:
        raise GrantError("DIRECT_ACTIVE requires adopted prospective authorization")
    issued = _timestamp(p["issued_at"], "issued_at")
    nbf = _timestamp(p["not_before"], "not_before")
    exp = _timestamp(p["expires_at"], "expires_at")
    if not (issued <= nbf < exp):
        raise GrantError("validity interval")
    if exp - issued > MAX_GRANT_TTL_SECONDS:
        raise GrantError("grant TTL exceeds proposed bound")
    return intent

def validate_envelope(envelope_bytes, registry, *, now, direct_active_authorized=False, adopted_exception_policy=False):
    """Validate a signed grant envelope against an enrolled key registry.

    registry maps owner_key_id -> (key_epoch, raw 32-byte Ed25519 public key).
    Returns {"payload": ..., "admissible": bool}. CONDITIONAL grants are never admissible.
    """
    env = require_canonical(envelope_bytes)           # duplicate keys, floats, non-canonical bytes
    if type(env) is not dict or set(env) != {"payload", "signature"}:
        raise GrantError("envelope must contain exactly payload and signature")
    sig_b64 = env["signature"]
    if type(sig_b64) is not str or not B64URL_RE.fullmatch(sig_b64) or "=" in sig_b64:
        raise GrantError("signature must be unpadded base64url")
    padded = sig_b64 + "=" * (-len(sig_b64) % 4)
    try:
        sig = base64.urlsafe_b64decode(padded)
    except ValueError as e:
        raise GrantError("signature base64 decode") from e
    if len(sig) != 64 or base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii") != sig_b64:
        raise GrantError("signature must be exactly 64 canonical bytes")
    payload = env["payload"]
    intent = validate_payload(payload, direct_active_authorized=direct_active_authorized,
                              adopted_exception_policy=adopted_exception_policy)
    key_id = payload["owner_key_id"]
    if key_id not in registry:
        raise GrantError("unenrolled owner_key_id")
    epoch, pub = registry[key_id]
    if epoch != payload["key_epoch"]:
        raise GrantError("key_epoch does not match enrolled epoch")
    if type(pub) is not bytes or len(pub) != 32:
        raise GrantError("enrolled public key must be 32 bytes")
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, GRANT_DOMAIN + canonical_bytes(payload))
    except InvalidSignature as e:
        raise GrantError("signature verification failed") from e
    nbf = _timestamp(payload["not_before"], "not_before")
    exp = _timestamp(payload["expires_at"], "expires_at")
    if not (nbf <= now < exp):
        raise GrantError("grant not valid at evaluation time")
    return {"payload": payload, "admissible": intent == "DIRECT_ACTIVE"}

def envelope_for(payload, private_key):
    """Build a signed envelope bytes object. Test and specification helper."""
    sig = private_key.sign(GRANT_DOMAIN + canonical_bytes(payload))
    return canonical_bytes({"payload": payload,
                            "signature": base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")})
