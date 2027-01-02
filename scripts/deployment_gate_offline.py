"""Synthetic signed gate snapshot (W-05). Issued by a separate gate-authority role.

Replaces caller-supplied boolean gates with a signed, scoped, time-bounded snapshot. The
journal re-verifies it against the current revocation count before reservation, before the
dispatch marker and immediately before egress. "clock" is a caller-supplied synthetic value:
it is NOT a trusted clock. Not operational HOLD evidence; NOT_QUALIFIED.
"""
from dataclasses import asdict, dataclass, replace
from cryptography.exceptions import InvalidSignature
from scripts.deployment_canonical_offline import MAX_SAFE_INT, canonical_bytes
from scripts.deployment_reconciliation_offline import Denied, Scope

MAX_TIME = 253402300799   # 9999-12-31T23:59:59Z
GATE_DOMAIN = b"VORNEQ-SYNTHETIC-GATE-V1\x00"

@dataclass(frozen=True)
class GateSnapshot:
    policy_epoch: int
    gate_version: int
    revocation_version: int
    clock: int
    generation: int
    scope: Scope
    grant_expires: int
    evidence_until: int
    signature: bytes = b""

def _payload(gs):
    d = asdict(gs)
    d.pop("signature")
    return GATE_DOMAIN + canonical_bytes({"v": 1, **d})

def issue_gate(gate_key, **fields):
    unsigned = GateSnapshot(signature=b"", **fields)
    return replace(unsigned, signature=gate_key.sign(_payload(unsigned)))

def _require_types(gate):
    # A05: exact runtime types. bool is a subclass of int and True == 1, so equality is not enough.
    bounds = {"policy_epoch": MAX_SAFE_INT, "gate_version": MAX_SAFE_INT, "revocation_version": MAX_SAFE_INT,
              "generation": MAX_SAFE_INT, "clock": MAX_TIME, "grant_expires": MAX_TIME, "evidence_until": MAX_TIME}
    for name, upper in bounds.items():
        value = getattr(gate, name)
        if type(value) is not int or not 0 <= value <= upper:
            raise Denied("gate field type or range: " + name)
    if type(gate.scope) is not Scope or any(type(v) is not str or not v for v in asdict(gate.scope).values()):
        raise Denied("gate field type or range: scope")
    if type(gate.signature) is not bytes:
        raise Denied("gate field type or range: signature")

def verify_gate(gate, gate_public_key, *, policy_epoch, generation, now, revocation_version, scope):
    if type(gate) is not GateSnapshot or gate_public_key is None:
        raise Denied("gate missing")
    _require_types(gate)
    if any(type(v) is not int for v in (policy_epoch, generation, now, revocation_version)):
        raise Denied("gate context type")
    try:
        gate_public_key.verify(gate.signature, _payload(gate))
    except (InvalidSignature, TypeError, ValueError) as e:
        raise Denied("gate signature") from e
    if (gate.policy_epoch != policy_epoch or gate.gate_version != 1 or gate.generation != generation
        or gate.clock != now or now >= gate.grant_expires or now > gate.evidence_until
        or gate.revocation_version != revocation_version or gate.scope != scope):
        raise Denied("gate does not authorize this scope now")
