"""Synthetic signed gate snapshot (W-05). Issued by a separate gate-authority role.

Replaces caller-supplied boolean gates with a signed, scoped, time-bounded snapshot. The
journal re-verifies it against the current revocation count before reservation, before the
dispatch marker and immediately before egress. "clock" is a caller-supplied synthetic value:
it is NOT a trusted clock. Not operational HOLD evidence; NOT_QUALIFIED.
"""
from dataclasses import asdict, dataclass, replace
from cryptography.exceptions import InvalidSignature
from scripts.deployment_canonical_offline import canonical_bytes
from scripts.deployment_reconciliation_offline import Denied, Scope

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

def verify_gate(gate, gate_public_key, *, policy_epoch, generation, now, revocation_version, scope):
    if type(gate) is not GateSnapshot or gate_public_key is None:
        raise Denied("gate missing")
    try:
        gate_public_key.verify(gate.signature, _payload(gate))
    except (InvalidSignature, TypeError, ValueError) as e:
        raise Denied("gate signature") from e
    if (gate.policy_epoch != policy_epoch or gate.gate_version != 1 or gate.generation != generation
        or gate.clock != now or now >= gate.grant_expires or now > gate.evidence_until
        or gate.revocation_version != revocation_version or gate.scope != scope):
        raise Denied("gate does not authorize this scope now")
