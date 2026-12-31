"""Synthetic Witness enrollment (A01). The trust root is pinned by the journal, not by the caller.

A signed registry lists which Witness key may attest for which journal and policy epoch. The
journal pins the public key of the enrollment authority and resolves the Witness from the
registry; it never derives trust from the Witness object it is handed. Missing, malformed,
ambiguous, expired, rotated or revoked entries are refused.

This does not isolate processes or administrators. W-02 remains NOT_QUALIFIED.
"""
from dataclasses import asdict, dataclass
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from scripts.deployment_canonical_offline import MAX_SAFE_INT, canonical_bytes, require_canonical
from scripts.deployment_reconciliation_offline import Denied

REGISTRY_DOMAIN = b"VORNEQ-SYNTHETIC-WITNESS-REGISTRY-V1\x00"
STATUSES = ("ACTIVE", "ROTATED", "REVOKED")
_KEY_RE = re.compile(r"[0-9a-f]{64}")
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")

@dataclass(frozen=True)
class WitnessEnrollment:
    witness_id: str
    public_key: str      # raw Ed25519 public key, lowercase hex
    key_epoch: int
    policy_epoch: int
    journal_id: str
    not_before: int
    expires: int
    status: str

_FIELDS = frozenset(WitnessEnrollment.__dataclass_fields__)

def _payload(version, records):
    return REGISTRY_DOMAIN + canonical_bytes({"v": 1, "registry_version": version, "records": records})

def issue_registry(authority_key, version, enrollments):
    """Synthetic enrollment authority. Used by tests only."""
    records = [asdict(e) for e in enrollments]
    return canonical_bytes({"v": 1, "registry_version": version, "records": records,
                            "signature": authority_key.sign(_payload(version, records)).hex()})

class RegistryFile:
    """Read-only source. A missing or unreadable file means: no enrollment."""
    def __init__(self, path):
        self.path = path

    def read(self):
        try:
            with open(self.path, "rb") as f:
                return f.read()
        except OSError as e:
            raise Denied("enrollment registry unavailable") from e

def _record(r):
    if type(r) is not dict or set(r) != _FIELDS:
        raise Denied("enrollment record malformed")
    ints = ("key_epoch", "policy_epoch", "not_before", "expires")
    if (any(type(r[n]) is not int or not 0 <= r[n] <= MAX_SAFE_INT for n in ints)
        or type(r["public_key"]) is not str or not _KEY_RE.fullmatch(r["public_key"])
        or any(type(r[n]) is not str or not _ID_RE.fullmatch(r[n]) for n in ("witness_id", "journal_id"))
        or r["status"] not in STATUSES or r["key_epoch"] < 1 or r["not_before"] >= r["expires"]):
        raise Denied("enrollment record malformed")
    return WitnessEnrollment(**r)

def resolve(source, authority, *, journal_id, policy_epoch, now, minimum_version):
    """Return (enrollment, registry_version) for the single Witness enrolled for this journal."""
    if type(source) is not RegistryFile or not isinstance(authority, Ed25519PublicKey):
        raise Denied("enrollment registry unavailable")
    if type(now) is not int:
        raise Denied("enrollment time unavailable")
    try:
        doc = require_canonical(source.read())
        if type(doc) is not dict or set(doc) != {"v", "registry_version", "records", "signature"}:
            raise ValueError("fields")
        version, records = doc["registry_version"], doc["records"]
        if (type(doc["v"]) is not int or doc["v"] != 1 or type(version) is not int or version < 1
            or type(records) is not list or type(doc["signature"]) is not str):
            raise ValueError("types")
        authority.verify(bytes.fromhex(doc["signature"]), _payload(version, records))
    except (InvalidSignature, ValueError, TypeError, RecursionError) as e:
        raise Denied("enrollment registry invalid") from e
    if version < minimum_version:
        raise Denied("enrollment registry rollback")
    entries = [_record(r) for r in records]
    relevant = [e for e in entries if e.journal_id == journal_id]
    epochs = [e.key_epoch for e in relevant]
    if len(set(epochs)) != len(epochs):
        raise Denied("enrollment ambiguous")
    active = [e for e in relevant if e.status == "ACTIVE"]
    if len(active) != 1:
        raise Denied("no single active witness enrollment")
    e = active[0]
    if e.key_epoch != max(epochs):
        raise Denied("enrollment key epoch superseded")
    # A key that was rotated out or revoked anywhere in the registry never becomes trusted again.
    if any(o.public_key == e.public_key and o.status != "ACTIVE" for o in entries):
        raise Denied("witness key no longer trusted")
    if e.policy_epoch != policy_epoch:
        raise Denied("enrollment policy epoch")
    if not e.not_before <= now < e.expires:
        raise Denied("enrollment not valid now")
    return e, version
