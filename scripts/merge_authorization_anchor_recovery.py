"""Bring a lagging anchor to the committed ledger tip. Offline candidate.

The ledger is never changed here: no event, no state, no intent, no journal
entry. The anchor may only follow events that are already committed, one at a
time, up to the exact tip that the owner named. An anchor that is ahead of the
ledger or that shows another history means rollback or fork: stop.

Recovery proves consistency again; it permits nothing. An authorization that
was ACTIVE becomes usable only through a new, complete evaluation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Callable, Protocol

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger
from scripts import merge_authorization_submission as submission

MAX_STEPS = 16  # a longer gap is not a lost answer; it needs its own analysis
START, STEP, DONE = "START", "STEP", "DONE"


@dataclass(frozen=True)
class RecoveryDecision:
    """One owner decision for one gap. Both ends are named exactly."""
    key: gate.StreamKey
    decision_id: str
    owner_id: int
    decision_digest: str
    anchored_checkpoint_id: str
    ledger_checkpoint_id: str

    def validate(self) -> None:
        if (type(self.key) is not gate.StreamKey or type(self.owner_id) is not int
                or self.owner_id != ledger.OWNER_USER_ID or not gate._match(gate._ID, self.decision_id)
                or not all(gate._match(gate._HEX64, v) for v in (
                    self.decision_digest, self.anchored_checkpoint_id, self.ledger_checkpoint_id))
                or self.anchored_checkpoint_id == self.ledger_checkpoint_id):
            raise gate.GateError("INVALID_RECOVERY_DECISION")
        self.key.validate()


@dataclass(frozen=True)
class RecoveryRecord:
    sequence: int  # within this decision, from 1
    kind: str
    checkpoint_id: str
    receipt: gate.SignedReceipt


class RecoveryLedger(submission.SubmissionLedger, Protocol):
    """append_recovery_locked binds a decision ID to one unchanging decision,
    keeps the raw signed receipts and refuses anything after DONE."""
    def recovery_records_locked(self, lease: consume.Lease,
                                decision: RecoveryDecision) -> tuple[RecoveryRecord, ...]: ...
    def append_recovery_locked(self, lease: consume.Lease, decision: RecoveryDecision,
                               expected: tuple[RecoveryRecord, ...], record: RecoveryRecord) -> bool: ...


def _prefix(snapshot: gate.Snapshot, length: int) -> dict:
    return gate.Snapshot(snapshot.key, snapshot.entries[:length], length).checkpoint()


def _position(snapshot: gate.Snapshot, transport: gate.AnchorTransport,
              budget: gate._Budget) -> tuple[int, dict, gate.SignedReceipt, int]:
    """Where the anchor really stands, proven against the ledger's own history."""
    nonce, started = budget.challenge()
    try:
        receipt = transport.latest(snapshot.key, nonce)
        if len(receipt.body) > gate._MAX_RECEIPT_BYTES:
            raise ValueError
        claimed = json.loads(receipt.body.decode("ascii"), object_pairs_hook=gate._unique_pairs)["checkpoint"]
        length = claimed["sequence"]
    except Exception as exc:
        raise gate.GateError("ANCHOR_READ_UNAVAILABLE") from exc
    if not gate._integer(length):
        raise gate.GateError("ANCHOR_READ_UNAVAILABLE")
    # The claim is untrusted until this signature and binding check passes.
    expiry = gate._verify(receipt, budget.policy.anchor, gate.ANCHOR_DOMAIN,
                          gate.anchor_fields(claimed, budget.policy.anchor.authority_id, nonce), started, budget)
    if length > len(snapshot.entries):
        raise gate.GateError("LEDGER_BEHIND_ANCHOR")
    own = _prefix(snapshot, length)
    if gate.canonical(own) != gate.canonical(claimed):
        raise gate.GateError("ANCHOR_FORK")
    return length, own, receipt, expiry


def recover_anchor(store: RecoveryLedger, transport: gate.AnchorTransport, decision: RecoveryDecision,
                   owner_verified: Callable[[RecoveryDecision], bool], policy: gate.Policy,
                   clock: gate.Clock, *, lease_ms: int) -> consume.Result:
    try:
        decision.validate()
        if owner_verified(decision) is not True:
            raise gate.GateError("RECOVERY_NOT_AUTHORIZED")
        operation = "anchor-" + consume.digest(b"VORNEQ-MAE-ANCHOR-RECOVERY\0V1\0", asdict(decision))
    except Exception:
        return consume.Result("ANCHOR_RECOVERY_DENIED")

    def work(lease, budget, stage):
        snapshot = consume._exact_snapshot(store, lease, decision.key)
        tip = snapshot.checkpoint()
        if tip["checkpoint_id"] != decision.ledger_checkpoint_id:
            raise gate.GateError("RECOVERY_TIP_CHANGED")
        if store.unresolved_consume_locked(lease) is not False:
            raise gate.GateError("UNRESOLVED_CONSUME_INTENT")
        records = store.recovery_records_locked(lease, decision)
        try:
            length, current, receipt, _ = _position(snapshot, transport, budget)
        except gate.GateError as exc:
            if str(exc) in ("LEDGER_BEHIND_ANCHOR", "ANCHOR_FORK"):
                return consume.Result("STOP_" + str(exc))
            raise
        if records and any(_prefix(snapshot, n)["checkpoint_id"] == records[-1].checkpoint_id
                           for n in range(length + 1, len(snapshot.entries) + 1)):
            # The anchor was provably further than this. A restored anchor is
            # an incident; moving it forward again would hide that.
            return consume.Result("STOP_ANCHOR_REGRESSED")
        if records and records[-1].kind == DONE:
            return consume.Result("ANCHOR_RECOVERY_ALREADY_DONE")
        if len(snapshot.entries) - length > MAX_STEPS:
            raise gate.GateError("RECOVERY_GAP_TOO_LONG")

        def append(kind, checkpoint, proof):
            nonlocal records
            record = RecoveryRecord(len(records) + 1, kind, checkpoint["checkpoint_id"], proof)
            answer = store.append_recovery_locked(lease, decision, records, record)
            records = (*records, record)
            if answer is not True or store.recovery_records_locked(lease, decision) != records:
                raise gate.GateError("RECOVERY_EVIDENCE_UNCONFIRMED")

        if not records:
            if current["checkpoint_id"] != decision.anchored_checkpoint_id:
                raise gate.GateError("RECOVERY_START_CHANGED")
            append(START, current, receipt)  # durable before the anchor moves
        for reached in range(length + 1, len(snapshot.entries) + 1):
            following = _prefix(snapshot, reached)
            if store.confirm_locked(lease, snapshot) is not True:
                raise gate.GateError("RECOVERY_TIP_CHANGED")
            nonce, started = budget.challenge()
            stage.append("PUBLISHING")
            receipt = transport.publish(current, following, nonce)
            gate._verify(receipt, policy.anchor, gate.ANCHOR_DOMAIN, gate.anchor_fields(
                following, policy.anchor.authority_id, nonce, "PUBLISH"), started, budget)
            append(STEP, following, receipt)
            current = following
        stage.append("PUBLISHING")
        length, _, receipt, expiry = _position(snapshot, transport, budget)
        if (length != len(snapshot.entries) or store.confirm_locked(lease, snapshot) is not True
                or budget.check() >= expiry):
            raise gate.GateError("RECOVERY_READBACK_UNCONFIRMED")
        append(DONE, tip, receipt)
        return consume.Result("ANCHOR_RECOVERED_NO_PERMISSION", sequence=len(snapshot.entries),
                              checkpoint_id=tip["checkpoint_id"])

    return submission._leased(store, decision.key, operation, policy, clock, lease_ms, work,
                              "ANCHOR_RECOVERY_INCOMPLETE_REPEAT_SAME_DECISION", "ANCHOR_RECOVERY_DENIED")
