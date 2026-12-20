"""Synthetic bridge preflight only. No registration or admission grants."""
from dataclasses import dataclass
from signed_registration import verify_registration

@dataclass(frozen=True)
class Identity:
    database_identity: str
    epoch: str
    incarnation: str
    checkpoint: int

def preflight(payload, signature, keys, expected, now, *, database, authority):
    # Both adapters are trusted dependencies, not caller-provided payload fields.
    observed = database.read_identity()
    anchored = authority.read_current_identity()
    if not isinstance(observed, Identity) or not isinstance(anchored, Identity):
        raise ValueError("R4_IDENTITY_TYPE")
    if observed != anchored or observed.checkpoint < 1:
        raise ValueError("R4_RESTORE_OR_IDENTITY_HOLD")
    if expected.get("database_identity") != observed.database_identity or expected.get("epoch") != observed.epoch:
        raise ValueError("R4_CONTEXT_HOLD")
    canonical = verify_registration(payload, signature, keys, expected, now)
    # This is deliberately not a registration capability: incarnation/checkpoint
    # are not yet signed in V1 and readback is not atomic with a DB transaction.
    return canonical

def register(*args, **kwargs):
    raise RuntimeError("R4_REGISTRATION_DISABLED_PENDING_V2_AND_NATIVE_QUALIFICATION")
