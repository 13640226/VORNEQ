"""Record MERGED or MERGE_FAILED for a consumed authorization. Offline candidate.

Contains no GitHub call and cannot submit, retry or authorize anything. The
outcome comes only from an independent signed observation, never from the
caller. Anything short of a settled, exactly bound result leaves the
authorization CONSUMED, which blocks every reuse.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Protocol

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger

OUTCOME_DOMAIN = b"VORNEQ-MAE-OUTCOME-OBSERVER\0V1\0"
_CLAIM = ("outcome", "reason_code", "attempt_settled", "merge_commit_sha", "observed_base_sha")


@dataclass(frozen=True)
class Query:
    """Names the attempt to resolve. It carries no result."""
    key: gate.StreamKey
    consume_event_id: str
    submission_digest: str

    def validate(self) -> None:
        if (type(self.key) is not gate.StreamKey or not gate._match(gate._ID, self.consume_event_id)
                or not gate._match(gate._HEX64, self.submission_digest)):
            raise gate.GateError("INVALID_OUTCOME_QUERY")
        self.key.validate()


class OutcomeObserver(Protocol):
    """Independent authority. Must resolve the submission record, repository,
    PR and head from its own sources, not by echoing the query.
    attempt_settled may be true only if no request can still take effect.
    """
    def observe_outcome(self, query: Query, lease: consume.Lease, nonce: str) -> gate.SignedReceipt: ...


def observation_fields(query: Query, checkpoint: dict, lease: consume.Lease, request_digest: str,
                       authority: str, nonce: str, claim: dict) -> dict:
    scope = query.key.scope
    return {"schema": "MAE-OUTCOME-V1", "authority_id": authority, "nonce": nonce,
            "checkpoint": checkpoint, "lease": lease.fields(), "consume_event_id": query.consume_event_id,
            "submission_digest": query.submission_digest, "request_digest": request_digest,
            "repository_id": scope.repository_id, "pr_number": scope.pr_number,
            "observed_head_sha": scope.head_sha, "target_branch": "main",
            **{name: claim.get(name) for name in _CLAIM}}


def _claim(receipt: object) -> dict:
    """Read only the claimed result. Untrusted until gate._verify accepts it."""
    if (type(receipt) is not gate.SignedReceipt or type(receipt.body) is not bytes
            or not 1 <= len(receipt.body) <= gate._MAX_RECEIPT_BYTES):
        raise gate.GateError("INVALID_RECEIPT_ENVELOPE")
    try:
        data = json.loads(receipt.body.decode("ascii"), object_pairs_hook=gate._unique_pairs)
        return {name: data[name] for name in _CLAIM}
    except (UnicodeError, ValueError, TypeError, KeyError, RecursionError) as exc:
        raise gate.GateError("RECEIPT_FORMAT_INVALID") from exc


def record_outcome(store: consume.LeasedLedger, anchor: gate.AnchorTransport, observer: OutcomeObserver,
                   query: Query, policy: gate.Policy, clock: gate.Clock, *, lease_ms: int) -> consume.Result:
    """CONSUMED -> MERGED | MERGE_FAILED once, or no state change at all."""
    lease, stage = None, []
    try:
        policy.validate()
        query.validate()
        if not gate._integer(lease_ms, 1) or lease_ms > policy.deadline_ms:
            return consume.Result("INVALID_LEASE_POLICY")
        budget = gate._Budget(clock, policy)
        operation = "outcome-" + consume.digest(b"VORNEQ-MAE-OUTCOME-OPERATION\0V1\0", asdict(query))
        lease = store.acquire(query.key, operation, lease_ms, isolation=consume.SERIALIZABLE)
        if type(lease) is not consume.Lease:
            raise gate.GateError("LEASE_MISSING")
        lease.validate(query.key, operation, clock)
        if lease.expires_mono_ms > budget.start_mono + lease_ms:
            raise gate.GateError("LEASE_DURATION_UNCONFIRMED")
        result = _record(store, anchor, observer, query, policy, clock, budget, lease, stage)
    except Exception:
        result = consume.Result({"ATTEMPTED": "OUTCOME_COMMIT_UNCERTAIN_RECONCILE",
                                 "COMMITTED": "OUTCOME_COMMITTED_ANCHOR_UNCONFIRMED",
                                 }.get(stage[-1] if stage else "", "OUTCOME_DENIED_NO_CHANGE"))
    if type(lease) is consume.Lease:
        try:
            store.release(lease)
        except Exception:
            # Never report a clean result over an unconfirmed release.
            result = consume.Result("LEASE_RELEASE_UNCONFIRMED_NO_REPLAY", result.consume_event_id)
    return result


def _record(store, anchor, observer, query, policy, clock, budget, lease, stage) -> consume.Result:
    if store.unresolved_consume_locked(lease) is not False:
        raise gate.GateError("UNRESOLVED_CONSUME_INTENT")
    old = consume._exact_snapshot(store, lease, query.key)
    state, consumed = consume._state(old), consume._consume(old)
    if consumed is None or consumed.event_id != query.consume_event_id:
        raise gate.GateError("OUTCOME_REQUIRES_EXACT_CONSUME")
    if state in ledger.OUTCOME_REASONS:
        # Reported, not re-evaluated: a final state is never rewritten.
        return consume.Result("OUTCOME_ALREADY_" + state, consumed.event_id)
    if state != "CONSUMED":
        raise gate.GateError("OUTCOME_REQUIRES_EXACT_CONSUME")
    _, anchor_expiry = gate._latest_anchor(old, anchor, budget)
    nonce, started = budget.challenge()
    receipt = observer.observe_outcome(query, lease, nonce)
    claim = _claim(receipt)
    expiry = gate._verify(receipt, policy.freshness, OUTCOME_DOMAIN, observation_fields(
        query, old.checkpoint(), lease, consumed.request_digest, policy.freshness.authority_id,
        nonce, claim), started, budget)
    if claim["outcome"] == "UNKNOWN" or claim["attempt_settled"] is not True:
        return consume.Result("OUTCOME_UNKNOWN_RECONCILE_NO_REPLAY", consumed.event_id)
    evidence = consume.receipt_digest(receipt)
    event = ledger.OutcomeEvent("outcome-" + evidence, claim["outcome"], old.key.scope, old.key.generation,
                                lease.fencing_token, consumed.event_id, query.submission_digest, evidence,
                                claim["reason_code"], claim["merge_commit_sha"], claim["observed_base_sha"])
    proposed = consume._plan(old, event)
    # The raw signed observation must be durable before the state changes.
    if store.record_incident_locked(lease, consumed, "OUTCOME_OBSERVATION", (("OUTCOME", receipt),)) is not True:
        raise gate.GateError("OUTCOME_EVIDENCE_UNCONFIRMED")
    lease.validate(query.key, lease.operation_id, clock)
    if store.confirm_locked(lease, old) is not True or budget.check() >= min(anchor_expiry, expiry):
        raise gate.GateError("OUTCOME_PRECONDITION_CHANGED")
    stage.append("ATTEMPTED")
    answer = store.compare_and_swap_locked(lease, old, proposed, isolation=consume.SERIALIZABLE)
    if answer is False:
        stage.append("REFUSED")
        raise gate.GateError("OUTCOME_CAS_REFUSED")
    if answer is not True or consume._exact_snapshot(store, lease, query.key) != proposed:
        raise gate.GateError("OUTCOME_COMMIT_UNCERTAIN")
    stage.append("COMMITTED")
    nonce, started = budget.challenge()
    published = anchor.publish(old.checkpoint(), proposed.checkpoint(), nonce)
    post = gate._verify(published, policy.anchor, gate.ANCHOR_DOMAIN, gate.anchor_fields(
        proposed.checkpoint(), policy.anchor.authority_id, nonce, "PUBLISH"), started, budget)
    _, final = gate._latest_anchor(proposed, anchor, budget)
    if store.confirm_locked(lease, proposed) is not True or budget.check() >= min(post, final):
        raise gate.GateError("OUTCOME_ANCHOR_UNCONFIRMED")
    drift = event.kind == "MERGED" and event.observed_base_sha != old.key.scope.base_sha
    return consume.Result("MERGED_BASE_DRIFT_OWNER_REVIEW" if drift else event.kind + "_RECORDED",
                          consumed.event_id, len(proposed.entries), proposed.checkpoint()["checkpoint_id"])
