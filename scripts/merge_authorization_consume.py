"""One-use CONSUME candidate. No GitHub status/merge or live storage calls.

The store and independent anchors/observer below are contracts; synthetic
adapters exercise them. Positive results are evidence ONLY, never a request
or a reusable submission permit. All deployed boundaries remain unqualified.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
from typing import Callable, Protocol

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_ledger_model as ledger

ANCHOR_DOMAIN = b"VORNEQ-MAE-CONSUME-ANCHOR\0V1\0"
OBSERVER_DOMAIN = b"VORNEQ-MAE-CONSUME-OBSERVER\0V1\0"
REQUEST_DOMAIN = b"VORNEQ-MAE-CONSUME-REQUEST\0V1\0"
PAYLOAD_DOMAIN = b"VORNEQ-MAE-CONSUME-PAYLOAD\0V1\0"
SERIALIZABLE = "SERIALIZABLE"


def digest(domain: bytes, value: object) -> str:
    return hashlib.sha256(domain + gate.canonical(value)).hexdigest()


def receipt_digest(receipt: gate.SignedReceipt) -> str:
    return hashlib.sha256(b"VORNEQ-MAE-RECEIPT\0V1\0" + receipt.body + receipt.signature).hexdigest()


@dataclass(frozen=True)
class Request:
    attempt: gate.Attempt
    client_request_id: str
    owner_authorization_digest: str
    authorization_expires_ms: int
    merge_method: str

    def validate(self) -> None:
        if type(self.attempt) is not gate.Attempt:
            raise gate.GateError("INVALID_CONSUME_REQUEST")
        self.attempt.validate()
        if (not gate._match(gate._ID, self.client_request_id)
                or not gate._match(gate._HEX64, self.owner_authorization_digest)
                or not gate._integer(self.authorization_expires_ms, 1)
                or self.merge_method not in ("merge", "squash", "rebase")):
            raise gate.GateError("INVALID_CONSUME_REQUEST")

    def idempotency(self) -> dict:
        key = self.attempt.key
        return {"repository_id": key.scope.repository_id, "pull_request_number": key.scope.pr_number,
                "authorization_id": key.scope.authorization_id, "generation": key.generation,
                "operation_type": "CONSUME", "client_request_id": self.client_request_id}

    def request_digest(self) -> str:
        self.validate()
        return digest(REQUEST_DOMAIN, {"idempotency": self.idempotency(), "request": asdict(self)})


@dataclass(frozen=True)
class Lease:
    key: gate.StreamKey
    lease_id: str
    operation_id: str
    fencing_token: int
    expires_mono_ms: int

    def validate(self, key: gate.StreamKey, operation_id: str, clock: gate.Clock) -> None:
        if (type(self.key) is not gate.StreamKey or self.key != key
                or self.operation_id != operation_id or not gate._match(gate._ID, self.lease_id)
                or not gate._integer(self.fencing_token, 1) or self.fencing_token <= key.fencing_token
                or not gate._integer(self.expires_mono_ms, 1)
                or not gate._integer(clock.monotonic_ms()) or clock.monotonic_ms() >= self.expires_mono_ms):
            raise gate.GateError("LEASE_INVALID_OR_EXPIRED")

    def fields(self) -> dict:
        return {"lease_id": self.lease_id, "operation_id": self.operation_id,
                "lease_fencing_token": self.fencing_token}


class LeasedLedger(Protocol):
    """Deployed adapter MUST implement these operations under one stream gate.

    acquire allocates strictly increasing fence, never resets on release.
    compare_and_swap_locked checks lease validity+fence, exact expected tip,
    transition and idempotency tuple atomically in SERIALIZABLE transaction.
    All writers (including owner revoke/cancellation) use this same gate.
    The operation journal is separate from authorization state: intent must
    be durable before CAS; a consume CAS atomically resolves it with the
    event/idempotency outcome, and uncertainty leaves a persistent blocker.
    An explicit proven no-commit may close the intent, but never silently
    retries the same operation. Retain raw signed evidence in the journal.
    confirm_locked atomically locks and rechecks lease and exact snapshot.
    """
    def read(self, key: gate.StreamKey) -> gate.Snapshot: ...
    def acquire(self, key: gate.StreamKey, operation_id: str, lease_ms: int,
                *, isolation: str) -> Lease: ...
    def read_locked(self, lease: Lease) -> gate.Snapshot: ...
    def unresolved_consume(self, key: gate.StreamKey) -> bool: ...
    def unresolved_consume_locked(self, lease: Lease) -> bool: ...
    def begin_consume_intent(self, lease: Lease, expected: gate.Snapshot, event: ledger.ConsumeEvent,
                             pre_receipt: gate.SignedReceipt, pre_observation: gate.SignedReceipt) -> bool: ...
    def prove_and_abort_uncommitted_intent(self, lease: Lease, expected: gate.Snapshot,
                                           event: ledger.ConsumeEvent) -> bool: ...
    def record_completion_locked(self, lease: Lease, expected: gate.Snapshot, event: ledger.ConsumeEvent,
                                 post_receipt: gate.SignedReceipt, post_readback: gate.SignedReceipt,
                                 final_observation: gate.SignedReceipt) -> bool: ...
    def record_incident_locked(self, lease: Lease, event: ledger.ConsumeEvent, code: str,
                               receipts: tuple[tuple[str, gate.SignedReceipt], ...]) -> bool: ...
    def compare_and_swap_locked(self, lease: Lease, expected: gate.Snapshot,
                                proposed: gate.Snapshot, *, isolation: str) -> bool: ...
    def confirm_locked(self, lease: Lease, expected: gate.Snapshot) -> bool: ...
    def release(self, lease: Lease) -> None: ...


class LockedStore:
    """Bind the existing append_anchored interface to an already-held lease."""
    def __init__(self, store: LeasedLedger, lease: Lease):
        self.store, self.lease = store, lease

    def read(self, key: gate.StreamKey) -> gate.Snapshot:
        if key != self.lease.key:
            raise gate.GateError("LEASE_SCOPE_MISMATCH")
        return self.store.read_locked(self.lease)

    def unresolved_consume(self, key: gate.StreamKey) -> bool:
        if key != self.lease.key:
            raise gate.GateError("LEASE_SCOPE_MISMATCH")
        return self.store.unresolved_consume_locked(self.lease)

    def compare_and_swap(self, expected: gate.Snapshot, proposed: gate.Snapshot) -> bool:
        return self.store.compare_and_swap_locked(self.lease, expected, proposed, isolation=SERIALIZABLE)


class ConsumeAnchor(Protocol):
    """Independent authority; PRE is a fresh exact-tip publication receipt.

    PRE must not simply echo checkpoint; verify/acknowledge its own current
    exact tip. POST atomically CASes that predecessor to the committed tip.
    READ independently confirms exact post tip. Each verifies lease fencing
    from trusted authority, not a user-provided field.
    """
    def pre(self, request: Request, lease: Lease, checkpoint: dict, nonce: str) -> gate.SignedReceipt: ...
    def post(self, request: Request, lease: Lease, expected: dict, proposed: dict, nonce: str) -> gate.SignedReceipt: ...
    def latest_post(self, request: Request, lease: Lease, nonce: str) -> gate.SignedReceipt: ...


class ConsumeObserver(Protocol):
    def observe(self, request: Request, lease: Lease, phase: str, nonce: str) -> gate.SignedReceipt: ...


def consume_anchor_fields(checkpoint: dict, request: Request, lease: Lease,
                          authority: str, phase: str, nonce: str) -> dict:
    if phase not in ("PRE_PUBLISH", "POST_PUBLISH", "POST_READ"):
        raise gate.GateError("INVALID_CONSUME_ANCHOR_PHASE")
    return {"schema": "MAE-CONSUME-ANCHOR-V1", "authority_id": authority, "phase": phase,
            "nonce": nonce, "checkpoint": checkpoint, "request_digest": request.request_digest(),
            "idempotency": request.idempotency(), "lease": lease.fields()}


def observer_fields(checkpoint: dict, request: Request, lease: Lease,
                    authority: str, phase: str, nonce: str) -> dict:
    if phase not in ("PRE", "FINAL"):
        raise gate.GateError("INVALID_CONSUME_OBSERVER_PHASE")
    # Observer independently resolves all these fields. They are expected
    # values, not an instruction to blindly sign the request.
    return {"schema": "MAE-CONSUME-OBSERVER-V1", "authority_id": authority, "phase": phase,
            "nonce": nonce, "checkpoint": checkpoint, "request_digest": request.request_digest(),
            "attempt": request.attempt.fields(), "lease": lease.fields(), "target_branch": "main",
            "pr_state": "OPEN", "draft": False, "queue_mode": "OFF",
            "state": "ACTIVE" if phase == "PRE" else "CONSUMED",
            "operational_hold": "CLEAR", "pending_cancellation": False, "pending_events": False,
            "revocation_state": "CLEAR", "ruleset_qualified": True, "required_checks_qualified": True,
            "owner_authorization_verified": True,
            "owner_authorization_digest": request.owner_authorization_digest,
            "authorization_expires_ms": request.authorization_expires_ms,
            "merge_method": request.merge_method}


def _state(snapshot: gate.Snapshot) -> str:
    state = snapshot.validate().get(snapshot.key.scope.authorization_id)
    return state[1] if state else "ABSENT"


def _consume(snapshot: gate.Snapshot) -> ledger.ConsumeEvent | None:
    return next((e.command for e in snapshot.entries if type(e.command) is ledger.ConsumeEvent), None)


def _exact_snapshot(store: LeasedLedger, lease: Lease, key: gate.StreamKey) -> gate.Snapshot:
    ss = store.read_locked(lease)
    if type(ss) is not gate.Snapshot or ss.key != key:
        raise gate.GateError("LEASED_SNAPSHOT_SCOPE_MISMATCH")
    ss.validate()
    return ss


def _pending_cancel(ss: gate.Snapshot) -> bool:
    return any(e.command.kind == "REVOKE_REQUESTED_AFTER_CONSUME" for e in ss.entries)


def _plan(ss: gate.Snapshot, event: ledger.ConsumeEvent | ledger.RecoveryEvent | ledger.OutcomeEvent) -> gate.Snapshot:
    entries, _ = ledger.plan_protocol_event(ss.entries, ss.anchor(), event)
    if len(entries) != len(ss.entries) + 1:
        raise gate.GateError("PROTOCOL_REPLAY_NOT_AN_APPEND")
    proposed = gate.Snapshot(ss.key, entries, ss.event_watermark + 1)
    proposed.validate()
    return proposed


@dataclass(frozen=True)
class Result:
    code: str
    consume_event_id: str | None = None
    sequence: int | None = None
    checkpoint_id: str | None = None
    # This field is hard-coded false by every path: no submission exists.
    submission_authorized: bool = field(default=False, init=False)


def _nonactive(ss: gate.Snapshot, request: Request) -> Result:
    event = _consume(ss)
    if event is None:
        return Result("NONACTIVE_NO_CONSUME")
    if event.client_request_id == request.client_request_id:
        code = ("IDEMPOTENT_RECONCILE_ONLY" if event.request_digest == request.request_digest()
                else "IDEMPOTENCY_CONFLICT")
    else:
        code = "ALREADY_CONSUMED_NO_REPLAY"
    return Result(code, event.event_id, next(e.sequence for e in ss.entries if e.command == event))


def _quarantine(store: LeasedLedger, lease: Lease, request: Request,
                event: ledger.ConsumeEvent, clock: gate.Clock) -> bool:
    """Best-effort append under SAME valid lease; no anchor repair or reopening.

    If lease/store unavailable, consumed remains burned and reconciliation is
    required. The caller must not report a quarantine commit without readback.
    """
    try:
        lease.validate(request.attempt.key, lease.operation_id, clock)
        current = _exact_snapshot(store, lease, request.attempt.key)
        if _consume(current) != event or _state(current) != "CONSUMED":
            return False
        # Stable evidence code; no remote exception text or secrets.
        evidence = digest(b"VORNEQ-MAE-CONSUME-QUARANTINE\0V1\0",
                          {"consume_event": event.event_id, "checkpoint": current.checkpoint(),
                           "reason": "EVIDENCE_UNCONFIRMED"})
        q = ledger.RecoveryEvent("quarantine-" + evidence, "QUARANTINE", current.key.scope,
                                 current.key.generation, lease.fencing_token, event.event_id,
                                 evidence, "EVIDENCE_UNCONFIRMED")
        proposed = _plan(current, q)
        return bool(store.compare_and_swap_locked(lease, current, proposed, isolation=SERIALIZABLE) is True
                    and store.confirm_locked(lease, proposed) is True
                    and _exact_snapshot(store, lease, current.key) == proposed)
    except Exception:
        return False


def _record_incident(store: LeasedLedger, lease: Lease, event: ledger.ConsumeEvent,
                     code: str, receipts: list[tuple[str, gate.SignedReceipt]]) -> None:
    # Preserve bounded raw envelopes as *untrusted* incident evidence even
    # when verification failed; never use incident capture as proof of validity.
    bounded = tuple((phase, r) for phase, r in receipts
                    if type(r) is gate.SignedReceipt and type(r.body) is bytes
                    and type(r.signature) is bytes and len(r.body) <= gate._MAX_RECEIPT_BYTES
                    and len(r.signature) <= 128)
    try:
        store.record_incident_locked(lease, event, code, bounded)
    except Exception:
        # Store/lease failure cannot be turned into acknowledgement or replay.
        pass


def consume_once(store: LeasedLedger, anchor: ConsumeAnchor, observer: ConsumeObserver,
                 request: Request, sha_revocation_clear: Callable[[str], bool],
                 policy: gate.Policy, clock: gate.Clock, *, lease_ms: int,
                 isolation: str = SERIALIZABLE) -> Result:
    """Atomic one-use append at N+1, exact pre/post receipts and final readback.

    No while/retry loop, no merge callback. Every ambiguous commit is
    reconciliation-only. All successful reference outcomes retain the
    consumed ledger event; release only drops the concurrency lease.
    """
    lease = None
    event = None
    received: list[tuple[str, gate.SignedReceipt]] = []
    attempted = confirmed = intent_uncertain = intent_started = False
    result = Result("NO_CONSUME")
    try:
        if isolation != SERIALIZABLE:
            return Result("ISOLATION_LEVEL_NOT_ALLOWED")
        policy.validate()
        request.validate()
        if not gate._integer(lease_ms, 1) or lease_ms > policy.deadline_ms:
            return Result("INVALID_LEASE_POLICY")
        key = request.attempt.key
        budget = gate._Budget(clock, policy)
        operation_id = "op-" + request.request_digest()
        lease = store.acquire(key, operation_id, lease_ms, isolation=SERIALIZABLE)
        if type(lease) is not Lease:
            raise gate.GateError("LEASE_MISSING")
        lease.validate(key, operation_id, clock)
        if lease.expires_mono_ms > budget.start_mono + lease_ms:
            raise gate.GateError("LEASE_DURATION_UNCONFIRMED")
        old = _exact_snapshot(store, lease, key)
        if store.unresolved_consume_locked(lease) is not False:
            result = Result("UNRESOLVED_CONSUME_INTENT_NO_REPLAY")
        elif _state(old) != "ACTIVE":
            result = _nonactive(old, request)
        else:
            owner = next((e.command for e in old.entries if type(e.command) is ledger.Command
                          and e.command.kind == "AUTHORIZE"), None)
            if owner is None or owner.source_digest != request.owner_authorization_digest:
                raise gate.GateError("OWNER_SOURCE_BINDING_MISMATCH")
            if budget.check() >= request.authorization_expires_ms:
                raise gate.GateError("AUTHORIZATION_EXPIRED")
            pre = old.checkpoint()
            nonce, started = budget.challenge()
            pre_receipt = anchor.pre(request, lease, pre, nonce)
            pre_expiry = gate._verify(pre_receipt, policy.anchor, ANCHOR_DOMAIN,
                                  consume_anchor_fields(pre, request, lease, policy.anchor.authority_id,
                                                        "PRE_PUBLISH", nonce), started, budget)
            nonce, started = budget.challenge()
            obs = observer.observe(request, lease, "PRE", nonce)
            obs_expiry = gate._verify(obs, policy.freshness, OBSERVER_DOMAIN,
                                    observer_fields(pre, request, lease, policy.freshness.authority_id,
                                                    "PRE", nonce), started, budget)
            if sha_revocation_clear(key.scope.head_sha) is not True:
                raise gate.GateError("SHA_REVOKED_OR_UNKNOWN")
            lease.validate(key, operation_id, clock)
            if store.confirm_locked(lease, old) is not True:
                raise gate.GateError("PRE_TIP_OR_LEASE_CHANGED")
            if budget.check() >= min(pre_expiry, obs_expiry, request.authorization_expires_ms):
                raise gate.GateError("PRE_EVIDENCE_EXPIRED")
            payload = digest(PAYLOAD_DOMAIN, {"idempotency": request.idempotency(),
                                               "request": asdict(request), "lease": lease.fields(),
                                               "pre_checkpoint_id": pre["checkpoint_id"],
                                               "pre_receipt_digest": receipt_digest(pre_receipt)})
            event = ledger.ConsumeEvent("consume-" + payload, key.scope, key.generation,
                                        lease.fencing_token, request.client_request_id,
                                        request.request_digest(), payload, pre["checkpoint_id"],
                                        receipt_digest(pre_receipt), owner.event_id,
                                        request.attempt.evaluator_sha, request.attempt.run_id,
                                        request.attempt.run_attempt)
            proposed = _plan(old, event)
            # Durable operation journal (NOT an authorization RESERVED state).
            # If intent response is unknown, never attempt the consume CAS.
            try:
                intent = store.begin_consume_intent(lease, old, event, pre_receipt, obs)
            except Exception:
                intent = None
            if intent is not True:
                # Definitive rejection or uncertain intent: do not CAS; journal
                # is independently checked on the next invocation.
                intent_uncertain = True
                raise gate.GateError("CONSUME_INTENT_UNCONFIRMED")
            # This intent is unresolved until the atomic event/idempotency
            # commit, or an authoritative no-commit resolution. Never clear
            # pending intent merely because an API request timed out.
            intent_started = True
            if (budget.check() >= min(pre_expiry, obs_expiry, request.authorization_expires_ms)
                    or store.confirm_locked(lease, old) is not True):
                raise gate.GateError("PRE_INTENT_EVIDENCE_CHANGED")
            lease.validate(key, operation_id, clock)
            attempted = True
            committed = store.compare_and_swap_locked(lease, old, proposed, isolation=SERIALIZABLE)
            if committed is False:
                if store.prove_and_abort_uncommitted_intent(lease, old, event) is True:
                    attempted = False
                    intent_started = False
                raise gate.GateError("CONSUME_CAS_REFUSED")
            if committed is not True:
                raise gate.GateError("CONSUME_COMMIT_RESPONSE_UNCERTAIN")
            confirmed = True
            if (_exact_snapshot(store, lease, key) != proposed
                    or store.unresolved_consume_locked(lease) is not False):
                raise gate.GateError("CONSUME_READBACK_UNCONFIRMED")
            post = proposed.checkpoint()
            nonce, started = budget.challenge()
            receipt = anchor.post(request, lease, pre, post, nonce)
            received.append(("POST_PUBLISH", receipt))
            post_expiry = gate._verify(receipt, policy.anchor, ANCHOR_DOMAIN,
                                        consume_anchor_fields(post, request, lease, policy.anchor.authority_id,
                                                              "POST_PUBLISH", nonce), started, budget)
            nonce, started = budget.challenge()
            latest = anchor.latest_post(request, lease, nonce)
            received.append(("POST_READ", latest))
            read_expiry = gate._verify(latest, policy.anchor, ANCHOR_DOMAIN,
                                      consume_anchor_fields(post, request, lease, policy.anchor.authority_id,
                                                            "POST_READ", nonce), started, budget)
            # Verify same exact consumed tip under authoritative gate BEFORE
            # final independent PR/cancellation readback. Later drift denies.
            lease.validate(key, operation_id, clock)
            if store.confirm_locked(lease, proposed) is not True:
                raise gate.GateError("POST_TIP_OR_LEASE_CHANGED")
            nonce, started = budget.challenge()
            final = observer.observe(request, lease, "FINAL", nonce)
            received.append(("FINAL_OBSERVATION", final))
            final_expiry = gate._verify(final, policy.freshness, OBSERVER_DOMAIN,
                                      observer_fields(post, request, lease, policy.freshness.authority_id,
                                                      "FINAL", nonce), started, budget)
            if sha_revocation_clear(key.scope.head_sha) is not True:
                raise gate.GateError("FINAL_SHA_REVOKED_OR_UNKNOWN")
            latest_snapshot = _exact_snapshot(store, lease, key)
            if latest_snapshot != proposed or _pending_cancel(latest_snapshot):
                raise gate.GateError("FINAL_TIP_OR_CANCELLATION_CHANGED")
            lease.validate(key, operation_id, clock)
            if store.confirm_locked(lease, proposed) is not True:
                raise gate.GateError("FINAL_TIP_OR_LEASE_CHANGED")
            if budget.check() >= min(post_expiry, read_expiry, final_expiry, request.authorization_expires_ms):
                raise gate.GateError("FINAL_EVIDENCE_EXPIRED")
            if store.record_completion_locked(lease, proposed, event, receipt, latest, final) is not True:
                raise gate.GateError("COMPLETION_EVIDENCE_UNCONFIRMED")
            if (store.confirm_locked(lease, proposed) is not True
                    or budget.check() >= min(post_expiry, read_expiry, final_expiry, request.authorization_expires_ms)):
                raise gate.GateError("COMPLETION_READBACK_UNCONFIRMED")
            result = Result("REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION", event.event_id,
                            len(proposed.entries), post["checkpoint_id"])
    except Exception:
        if (intent_uncertain or intent_started or attempted) and event is not None and type(lease) is Lease:
            _record_incident(store, lease, event, "CONSUME_EVIDENCE_UNCONFIRMED", received)
        if intent_uncertain:
            result = Result("CONSUME_INTENT_UNCONFIRMED_NO_REPLAY", event.event_id if event else None)
        elif attempted and event is not None and type(lease) is Lease:
            quarantined = _quarantine(store, lease, request, event, clock)
            code = ("QUARANTINED_LOCAL_NO_REPLAY" if quarantined else
                    "CONSUMED_RECONCILE_NO_REPLAY" if confirmed else "COMMIT_UNCERTAIN_RECONCILE_NO_REPLAY")
            result = Result(code, event.event_id)
        elif intent_started:
            result = Result("INTENT_PENDING_RECONCILE_NO_REPLAY", event.event_id if event else None)
        else:
            result = Result("PRECONSUME_DENIED_NO_COMMIT")
    finally:
        if type(lease) is Lease:
            try:
                store.release(lease)
            except Exception:
                # A lease release neither resets a consume nor authorizes reuse.
                result = Result("LEASE_RELEASE_UNCONFIRMED_NO_REPLAY", result.consume_event_id)
    return result


@dataclass(frozen=True)
class RecoveryAssessment:
    code: str
    state: str
    anchor_verified: bool
    checkpoint_id: str | None = None


def inspect_recovery(store: LeasedLedger, anchor: gate.AnchorTransport, key: gate.StreamKey,
                     policy: gate.Policy, clock: gate.Clock) -> RecoveryAssessment:
    """Read-only; never replays consumption, repairs history or reopens state."""
    state = "UNKNOWN"
    try:
        policy.validate()
        budget = gate._Budget(clock, policy)
        ss = gate._read(store, key)
        state = _state(ss)
        if store.unresolved_consume(key) is not False:
            return RecoveryAssessment("UNRESOLVED_CONSUME_INTENT_NO_REPLAY", state, False)
        _, expiry = gate._latest_anchor(ss, anchor, budget)
        if (gate._read(store, key) != ss or store.unresolved_consume(key) is not False
                or budget.check() >= expiry):
            raise gate.GateError("RECOVERY_READBACK_UNCONFIRMED")
        return RecoveryAssessment("RECONCILED_READ_ONLY_NO_REPLAY", state, True,
                                  ss.checkpoint()["checkpoint_id"])
    except Exception:
        return RecoveryAssessment("OWNER_RECONCILIATION_REQUIRED_NO_REPLAY", state, False)


@dataclass(frozen=True)
class ClosureDecision:
    key: gate.StreamKey
    decision_id: str
    owner_id: int
    decision_digest: str
    checkpoint_id: str


def close_quarantine(store: LeasedLedger, anchor: gate.AnchorTransport, decision: ClosureDecision,
                     owner_verified: Callable[[ClosureDecision], bool],
                     policy: gate.Policy, clock: gate.Clock, *, lease_ms: int) -> Result:
    """Candidate owner-only terminal administrative closure after reconciliation.

    No automatic repair. Must independently confirm exact quarantine anchor
    before appending RECOVERY_CLOSED, never transitions to ACTIVE. If the
    closure commits and anchoring fails, it remains terminal and unconfirmed.
    """
    lease = None
    attempted = False
    result = Result("CLOSURE_DENIED")
    try:
        policy.validate()
        if (type(decision) is not ClosureDecision or type(decision.owner_id) is not int
                or decision.owner_id != ledger.OWNER_USER_ID
                or not gate._match(gate._ID, decision.decision_id)
                or not gate._match(gate._HEX64, decision.decision_digest)
                or not gate._match(gate._HEX64, decision.checkpoint_id)
                or not gate._integer(lease_ms, 1) or lease_ms > policy.deadline_ms):
            return result
        decision.key.validate()
        budget = gate._Budget(clock, policy)
        if owner_verified(decision) is not True:
            return result
        operation_id = "close-" + digest(b"VORNEQ-MAE-CLOSURE\0V1\0", asdict(decision))
        lease = store.acquire(decision.key, operation_id, lease_ms, isolation=SERIALIZABLE)
        if type(lease) is not Lease:
            raise gate.GateError("LEASE_MISSING")
        lease.validate(decision.key, operation_id, clock)
        if (lease.expires_mono_ms > budget.start_mono + lease_ms
                or store.unresolved_consume_locked(lease) is not False):
            raise gate.GateError("CLOSURE_LEASE_OR_INTENT_UNCONFIRMED")
        ss = _exact_snapshot(store, lease, decision.key)
        if _state(ss) != "QUARANTINED" or ss.checkpoint()["checkpoint_id"] != decision.checkpoint_id:
            raise gate.GateError("CLOSURE_REQUIRES_EXACT_QUARANTINE")
        _, expiry = gate._latest_anchor(ss, anchor, budget)
        q = next(e.command for e in reversed(ss.entries) if type(e.command) is ledger.RecoveryEvent
                 and e.command.kind == "QUARANTINE")
        event = ledger.RecoveryEvent("closed-" + digest(b"VORNEQ-MAE-CLOSED\0V1\0", asdict(decision)),
                                     "RECOVERY_CLOSED", ss.key.scope, ss.key.generation,
                                     lease.fencing_token, q.event_id, decision.decision_digest,
                                     "OWNER_ADMINISTRATIVE_CLOSURE", decision.owner_id)
        proposed = _plan(ss, event)
        if budget.check() >= expiry or store.confirm_locked(lease, ss) is not True:
            raise gate.GateError("CLOSURE_PRECONDITION_CHANGED")
        attempted = True
        committed = store.compare_and_swap_locked(lease, ss, proposed, isolation=SERIALIZABLE)
        if committed is False:
            attempted = False
            raise gate.GateError("CLOSURE_CAS_REFUSED")
        if committed is not True:
            raise gate.GateError("CLOSURE_COMMIT_RESPONSE_UNCERTAIN")
        if _exact_snapshot(store, lease, ss.key) != proposed:
            raise gate.GateError("CLOSURE_READBACK_UNCONFIRMED")
        nonce, started = budget.challenge()
        receipt = anchor.publish(ss.checkpoint(), proposed.checkpoint(), nonce)
        post_expiry = gate._verify(receipt, policy.anchor, gate.ANCHOR_DOMAIN,
                                gate.anchor_fields(proposed.checkpoint(), policy.anchor.authority_id, nonce, "PUBLISH"),
                                started, budget)
        _, final_expiry = gate._latest_anchor(proposed, anchor, budget)
        if store.confirm_locked(lease, proposed) is not True or budget.check() >= min(post_expiry, final_expiry):
            raise gate.GateError("CLOSURE_ANCHOR_UNCONFIRMED")
        result = Result("RECOVERY_CLOSED_TERMINAL_NO_REPLAY", sequence=len(proposed.entries),
                        checkpoint_id=proposed.checkpoint()["checkpoint_id"])
    except Exception:
        result = Result("CLOSURE_UNCERTAIN_RECONCILE_NO_REPLAY" if attempted else "CLOSURE_DENIED")
    finally:
        if type(lease) is Lease:
            try:
                store.release(lease)
            except Exception:
                result = Result("LEASE_RELEASE_UNCONFIRMED_NO_REPLAY")
    return result
