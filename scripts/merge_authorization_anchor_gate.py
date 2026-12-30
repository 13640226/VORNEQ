"""V2.2-oriented candidate: per-authorization exact-tip anchor + freshness gate.

No live transport, DB, key enrollment, workflow, merge or status writer.
Interfaces must be implemented independently and approved before deployment.
The only positive result is REFERENCE_ELIGIBLE, not a GitHub authorization.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
import secrets
from typing import Callable, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scripts import merge_authorization_ledger_model as ledger

ANCHOR_DOMAIN = b"VORNEQ-MAE-ANCHOR-RECEIPT\0V1\0"
FRESHNESS_DOMAIN = b"VORNEQ-MAE-FRESHNESS-RECEIPT\0V1\0"
CHECKPOINT_DOMAIN = b"VORNEQ-MAE-AUTH-STREAM-CHECKPOINT\0V1\0"
_MAX_SAFE_INT = (1 << 53) - 1
_MAX_RECEIPT_BYTES = 16384
_MAX_REFERENCE_EVENTS = 10000  # full-chain prototype limit; no checkpoint skipping
_MAX_POLICY_MS = 86400000  # structural safety ceiling, NOT an approved TTL
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,127}")


class GateError(ValueError):
    """Stable failure reason; no untrusted provider text."""


def _integer(value: object, minimum: int = 0) -> bool:
    return type(value) is int and minimum <= value <= _MAX_SAFE_INT


def _match(pattern: re.Pattern, value: object) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def canonical(value: object) -> bytes:
    # Closed ASCII schema, integer-only safe range. This is a deliberately
    # restricted canonical profile, not a general RFC 8785 implementation.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise GateError("DUPLICATE_SIGNED_FIELD")
        result[key] = value
    return result


def _invalid_numeric(_value):
    raise GateError("NONINTEGER_SIGNED_NUMBER")


@dataclass(frozen=True)
class StreamKey:
    scope: ledger.Scope
    generation: int
    fencing_token: int
    policy_version: str

    def validate(self) -> None:
        if (type(self.scope) is not ledger.Scope
                or not _integer(self.scope.pr_number, 1)
                or not _integer(self.generation, 1)
                or not _integer(self.fencing_token, 1)
                or self.policy_version != "V2.2"):
            raise GateError("INVALID_STREAM_KEY")
        self.scope.validate()


@dataclass(frozen=True)
class Snapshot:
    key: StreamKey
    entries: tuple[ledger.Entry, ...]
    event_watermark: int

    def validate(self) -> dict:
        if type(self.key) is not StreamKey or type(self.entries) is not tuple:
            raise GateError("INVALID_STREAM_SNAPSHOT")
        self.key.validate()
        # This candidate accepts one ordered lifecycle event per watermark
        # increment. Broader repository/control events require separate streams.
        if (not _integer(self.event_watermark) or self.event_watermark != len(self.entries)
                or len(self.entries) > _MAX_REFERENCE_EVENTS):
            raise GateError("SOURCE_WATERMARK_GAP")
        if any(type(e) is not ledger.Entry or type(e.command) not in ledger.EVENT_TYPES
               or e.command.scope != self.key.scope for e in self.entries):
            raise GateError("CROSS_STREAM_ENTRY")
        for e in self.entries:
            if type(e.command) in (ledger.ConsumeEvent, ledger.RecoveryEvent):
                if (e.command.generation != self.key.generation
                        or e.command.lease_fence <= self.key.fencing_token):
                    raise GateError("PROTOCOL_EVENT_FENCE_OR_GENERATION_MISMATCH")
        return ledger.inspect(self.entries, self.anchor())

    def anchor(self) -> ledger.Anchor:
        return ledger.Anchor(ledger.REPOSITORY_ID, len(self.entries),
                             self.entries[-1].digest if self.entries else ledger.GENESIS)

    def checkpoint(self) -> dict:
        self.validate()
        # Exact-tip checkpoints for every append. Reconstruct ancestry from
        # genesis, not a caller-supplied predecessor checkpoint ID.
        predecessor = ledger.GENESIS
        for seq in range(len(self.entries) + 1):
            entry = self.entries[seq - 1] if seq else None
            if (entry is not None and type(entry.command) is ledger.ConsumeEvent
                    and entry.command.pre_checkpoint_id != predecessor):
                raise GateError("CONSUME_PREDECESSOR_CHECKPOINT_MISMATCH")
            body = {
                "stream_id": self.key.scope.authorization_id,
                "scope": asdict(self.key.scope),
                "generation": self.key.generation,
                "fencing_token": self.key.fencing_token,
                "policy_version": self.key.policy_version,
                "sequence": seq,
                "tip_digest": entry.digest if entry else ledger.GENESIS,
                "previous_tip_digest": entry.previous_digest if entry else ledger.GENESIS,
                "previous_checkpoint_id": predecessor,
                "event_watermark": seq,
            }
            body["checkpoint_id"] = hashlib.sha256(CHECKPOINT_DOMAIN + canonical(body)).hexdigest()
            predecessor = body["checkpoint_id"]
        return body


@dataclass(frozen=True)
class Attempt:
    key: StreamKey
    evaluator_sha: str
    run_id: int
    run_attempt: int

    def validate(self) -> None:
        if type(self.key) is not StreamKey:
            raise GateError("INVALID_ATTEMPT")
        self.key.validate()
        if (not _match(_HEX40, self.evaluator_sha)
                or self.evaluator_sha != self.key.scope.base_sha
                or not _integer(self.run_id, 1) or not _integer(self.run_attempt, 1)):
            raise GateError("INVALID_ATTEMPT")

    def fields(self) -> dict:
        self.validate()
        return {"evaluator_sha": self.evaluator_sha, "run_id": self.run_id,
                "run_attempt": self.run_attempt}


@dataclass(frozen=True)
class KeyPin:
    authority_id: str
    public_key: bytes
    fingerprint: str

    def validate(self) -> None:
        if (not _match(_ID, self.authority_id) or type(self.public_key) is not bytes
                or len(self.public_key) != 32 or not _match(_HEX64, self.fingerprint)
                or hashlib.sha256(self.public_key).hexdigest() != self.fingerprint):
            raise GateError("AUTHORITY_KEY_PIN_INVALID")


@dataclass(frozen=True)
class Policy:
    anchor: KeyPin
    freshness: KeyPin
    max_age_ms: int
    deadline_ms: int

    def validate(self) -> None:
        if type(self.anchor) is not KeyPin or type(self.freshness) is not KeyPin:
            raise GateError("MISSING_AUTHORITY_PIN")
        self.anchor.validate()
        self.freshness.validate()
        if (self.anchor.authority_id == self.freshness.authority_id
                or self.anchor.public_key == self.freshness.public_key
                or self.anchor.fingerprint == self.freshness.fingerprint):
            raise GateError("AUTHORITIES_NOT_DISTINCT")
        if (not _integer(self.max_age_ms, 1) or not _integer(self.deadline_ms, 1)
                or not self.deadline_ms <= self.max_age_ms <= _MAX_POLICY_MS):
            raise GateError("FRESHNESS_POLICY_INVALID")


@dataclass(frozen=True)
class SignedReceipt:
    body: bytes
    signature: bytes


class Clock(Protocol):
    def wall_ms(self) -> int: ...
    def monotonic_ms(self) -> int: ...


class LedgerStore(Protocol):
    def read(self, key: StreamKey) -> Snapshot: ...
    def unresolved_consume(self, key: StreamKey) -> bool: ...
    def compare_and_swap(self, expected: Snapshot, proposed: Snapshot) -> bool: ...


class AnchorTransport(Protocol):
    def latest(self, key: StreamKey, nonce: str) -> SignedReceipt: ...
    def publish(self, expected: dict, proposed: dict, nonce: str) -> SignedReceipt: ...


class FreshnessTransport(Protocol):
    def latest(self, attempt: Attempt, nonce: str) -> SignedReceipt: ...


class _Budget:
    def __init__(self, clock: Clock, policy: Policy):
        self.clock, self.policy = clock, policy
        self.wall, self.mono = clock.wall_ms(), clock.monotonic_ms()
        if not _integer(self.wall, 1) or not _integer(self.mono):
            raise GateError("TRUSTED_CLOCK_UNAVAILABLE")
        self.start_wall, self.start_mono = self.wall, self.mono

    def check(self) -> int:
        wall, mono = self.clock.wall_ms(), self.clock.monotonic_ms()
        if (not _integer(wall, 1) or not _integer(mono)
                or wall < self.wall or mono < self.mono):
            raise GateError("CLOCK_ROLLBACK_OR_INVALID")
        if mono - self.start_mono >= self.policy.deadline_ms or wall - self.start_wall >= self.policy.deadline_ms:
            raise GateError("EVIDENCE_DEADLINE_EXPIRED")
        self.wall, self.mono = wall, mono
        return wall

    def challenge(self) -> tuple[str, int]:
        return secrets.token_hex(32), self.check()


def _verify(receipt: SignedReceipt, pin: KeyPin, domain: bytes, expected: dict,
            issued_not_before: int, budget: _Budget) -> int:
    if (type(receipt) is not SignedReceipt or type(receipt.body) is not bytes
            or not 1 <= len(receipt.body) <= _MAX_RECEIPT_BYTES
            or type(receipt.signature) is not bytes or len(receipt.signature) != 64):
        raise GateError("INVALID_RECEIPT_ENVELOPE")
    pin.validate()
    try:
        # Verify exact received bytes before parsing, never re-sign/repair input.
        Ed25519PublicKey.from_public_bytes(pin.public_key).verify(receipt.signature, domain + receipt.body)
    except (InvalidSignature, ValueError) as exc:
        raise GateError("RECEIPT_SIGNATURE_INVALID") from exc
    try:
        data = json.loads(receipt.body.decode("ascii"), object_pairs_hook=_unique_pairs,
                          parse_float=_invalid_numeric, parse_constant=_invalid_numeric)
        if type(data) is not dict or canonical(data) != receipt.body:
            raise GateError("RECEIPT_NONCANONICAL")
    except (UnicodeError, ValueError, TypeError, RecursionError) as exc:
        raise GateError("RECEIPT_FORMAT_INVALID") from exc
    if set(data) != set(expected) | {"issued_ms", "expires_ms"}:
        raise GateError("RECEIPT_FIELDS_MISMATCH")
    if canonical({k: data[k] for k in expected}) != canonical(expected):
        raise GateError("RECEIPT_BINDING_MISMATCH")
    start, expiry = data["issued_ms"], data["expires_ms"]
    now = budget.check()
    if (not _integer(start, 1) or not _integer(expiry, 1)
            or not issued_not_before <= start <= now < expiry
            or expiry - start > budget.policy.max_age_ms
            or now - start > budget.policy.max_age_ms):
        raise GateError("RECEIPT_EXPIRED_OR_CLOCK_MISMATCH")
    return expiry


def anchor_fields(checkpoint: dict, authority: str, nonce: str, operation: str = "READ") -> dict:
    if operation not in ("READ", "PUBLISH"):
        raise GateError("ANCHOR_OPERATION_INVALID")
    return {"schema": "MAE-EXACT-TIP-ANCHOR-V1", "authority_id": authority,
            "operation": operation, "nonce": nonce, "checkpoint": checkpoint}


def freshness_fields(checkpoint: dict, attempt: Attempt, authority: str, nonce: str) -> dict:
    # The independent observer is responsible for current source/PR/attempt
    # evidence, not merely echoing these expected fields from the caller.
    return {"schema": "MAE-FRESHNESS-V1", "authority_id": authority,
            "nonce": nonce, "checkpoint": checkpoint, "attempt": attempt.fields(),
            "target_branch": "main", "pr_state": "OPEN", "draft": False,
            "pending_events": False, "revocation_state": "CLEAR",
            "operational_hold": "CLEAR"}


def _read(store: LedgerStore, key: StreamKey) -> Snapshot:
    try:
        snapshot = store.read(key)
    except Exception as exc:
        raise GateError("LEDGER_READ_UNAVAILABLE") from exc
    if type(snapshot) is not Snapshot or snapshot.key != key:
        raise GateError("LEDGER_SCOPE_OR_FENCE_MISMATCH")
    snapshot.validate()
    return snapshot


def _latest_anchor(snapshot: Snapshot, transport: AnchorTransport, budget: _Budget) -> tuple[SignedReceipt, int]:
    nonce, started = budget.challenge()
    try:
        received = transport.latest(snapshot.key, nonce)
    except Exception as exc:
        raise GateError("ANCHOR_READ_UNAVAILABLE") from exc
    expiry = _verify(received, budget.policy.anchor, ANCHOR_DOMAIN,
                     anchor_fields(snapshot.checkpoint(), budget.policy.anchor.authority_id, nonce),
                     started, budget)
    return received, expiry


@dataclass(frozen=True)
class AppendEvidence:
    checkpoint_id: str
    sequence: int
    receipt: SignedReceipt
    changed: bool


def append_anchored(store: LedgerStore, transport: AnchorTransport, key: StreamKey,
                    command: ledger.Command, intake_verified: Callable[[ledger.Command], bool],
                    policy: Policy, clock: Clock) -> AppendEvidence:
    """Connect committed ledger tip to independently signed CAS anchor.

    Store CAS must be atomic, fenced, durable and validated at its write
    boundary. Transport publish must implement its own atomic CAS of the
    exact predecessor, not sign a proposed tip blindly. Those deployed
    adapters are not included. Crash after store CAS causes discrepancy and
    requires quarantine, never automatic rollback or replay. No positive
    result is returned until exact post-CAS independent readback.
    """
    policy.validate()
    key.validate()
    budget = _Budget(clock, policy)
    if (type(command) is not ledger.Command or command.scope != key.scope
            or intake_verified(command) is not True):
        raise GateError("UNVERIFIED_OR_CROSS_STREAM_INTAKE")
    budget.check()
    old = _read(store, key)
    _, initial_expiry = _latest_anchor(old, transport, budget)
    updated, _ = ledger.plan_append(old.entries, old.anchor(), command, source_authenticated=True)
    if updated == old.entries:
        if _read(store, key) != old:
            raise GateError("LEDGER_CHANGED_DURING_REPLAY")
        receipt, expiry = _latest_anchor(old, transport, budget)
        if _read(store, key) != old or budget.check() >= min(initial_expiry, expiry):
            raise GateError("REPLAY_READBACK_UNCONFIRMED")
        return AppendEvidence(old.checkpoint()["checkpoint_id"], len(old.entries), receipt, False)
    proposed = Snapshot(key, updated, old.event_watermark + 1)
    proposed.validate()
    if budget.check() >= initial_expiry:
        raise GateError("PREAPPEND_ANCHOR_EXPIRED")
    if store.compare_and_swap(old, proposed) is not True:
        raise GateError("LEDGER_CAS_REFUSED")
    if _read(store, key) != proposed:
        raise GateError("LEDGER_COMMIT_READBACK_UNCONFIRMED")
    nonce, started = budget.challenge()
    published = transport.publish(old.checkpoint(), proposed.checkpoint(), nonce)
    expiry = _verify(published, policy.anchor, ANCHOR_DOMAIN,
                     anchor_fields(proposed.checkpoint(), policy.anchor.authority_id, nonce, "PUBLISH"), started, budget)
    if _read(store, key) != proposed:
        raise GateError("LEDGER_CHANGED_DURING_ANCHOR")
    receipt, final_expiry = _latest_anchor(proposed, transport, budget)
    if _read(store, key) != proposed or budget.check() >= min(expiry, final_expiry):
        raise GateError("POSTANCHOR_READBACK_UNCONFIRMED")
    return AppendEvidence(proposed.checkpoint()["checkpoint_id"], len(proposed.entries), receipt, True)


@dataclass(frozen=True)
class GateResult:
    eligible: bool
    code: str
    checkpoint_id: str | None = None


def evaluate_reference(store: LedgerStore, anchor: AnchorTransport,
                       freshness: FreshnessTransport, attempt: Attempt,
                       sha_revocation_clear: Callable[[str], bool],
                       policy: Policy, clock: Clock) -> GateResult:
    """Independent freshness check; never emits GitHub status or merge action.

    Two complete fresh reads; any change, missing evidence or clock failure
    denies. The observer must independently resolve latest intake, live PR,
    current generation/fence, hold, and evaluator attempt. A signed lie or
    simultaneous rollback of both authorities is an unresolved trust risk.
    """
    try:
        policy.validate()
        attempt.validate()
        budget = _Budget(clock, policy)
        first = None
        expiries = []
        for _ in range(2):
            snapshot = _read(store, attempt.key)
            if store.unresolved_consume(attempt.key) is not False:
                raise GateError("UNRESOLVED_CONSUME_INTENT")
            state = snapshot.validate().get(attempt.key.scope.authorization_id)
            if state != (attempt.key.scope, "ACTIVE"):
                raise GateError("AUTHORIZATION_NOT_ACTIVE")
            if first is None:
                first = snapshot
            elif snapshot != first:
                raise GateError("LEDGER_CHANGED_DURING_EVALUATION")
            _, expiry = _latest_anchor(snapshot, anchor, budget)
            expiries.append(expiry)
            nonce, started = budget.challenge()
            try:
                evidence = freshness.latest(attempt, nonce)
            except Exception as exc:
                raise GateError("FRESHNESS_OBSERVATION_UNAVAILABLE") from exc
            expiries.append(_verify(evidence, policy.freshness, FRESHNESS_DOMAIN,
                                    freshness_fields(snapshot.checkpoint(), attempt, policy.freshness.authority_id, nonce),
                                    started, budget))
            if sha_revocation_clear(attempt.key.scope.head_sha) is not True:
                raise GateError("SHA_REVOCATION_OR_UNKNOWN")
            if _read(store, attempt.key) != snapshot:
                raise GateError("LEDGER_CHANGED_DURING_EVALUATION")
            if store.unresolved_consume(attempt.key) is not False:
                raise GateError("UNRESOLVED_CONSUME_INTENT")
        if budget.check() >= min(expiries):
            raise GateError("EVIDENCE_EXPIRED_BEFORE_DECISION")
        return GateResult(True, "REFERENCE_ELIGIBLE_ONLY", first.checkpoint()["checkpoint_id"])
    except GateError as exc:
        return GateResult(False, str(exc))
    except Exception:
        return GateResult(False, "EVIDENCE_UNAVAILABLE_OR_INVALID")
