"""Submission journal candidate: what a worker intended to submit. Offline.

The journal is evidence, never a permission. It contains no GitHub call, and
no result here allows one: submission_authorized stays false on every path.
One consumed authorization has at most one journal, and an intent can be
recorded once. Everything later is reconciliation, never a second attempt.

Journal states are separate from the authorization lifecycle. RECONCILED is
written only by the store, in the same transaction as MERGED or MERGE_FAILED.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Callable, Protocol

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger

SCHEMA_VERSION = 1
BINDING_DOMAIN = b"VORNEQ-MAE-SUBMISSION-BINDING\0V1\0"
RECORD_DOMAIN = b"VORNEQ-MAE-SUBMISSION-RECORD\0V1\0"
PREPARED, INTENT = "PREPARED", "SUBMISSION_INTENT_RECORDED"
UNCERTAIN, PENDING, RECONCILED = "SUBMISSION_UNCERTAIN", "OBSERVATION_PENDING", "RECONCILED"
# Once INTENT exists a request may have been sent. No path leads back.
TRANSITIONS = {None: (PREPARED,), PREPARED: (INTENT,), INTENT: (UNCERTAIN, PENDING, RECONCILED),
               UNCERTAIN: (PENDING, RECONCILED), PENDING: (RECONCILED,), RECONCILED: ()}
OPEN_STATES = (INTENT, UNCERTAIN, PENDING)
_STATUS = {PREPARED: "NOT_SUBMITTED", INTENT: "REQUIRED", UNCERTAIN: "REQUIRED", PENDING: "IN_PROGRESS"}


@dataclass(frozen=True)
class Binding:
    """Everything that identifies the one submission. Contains no time."""
    scope: ledger.Scope
    generation: int
    target_branch: str
    consume_event_id: str
    request_digest: str
    merge_method: str
    idempotency_key: str

    def validate(self) -> None:
        if (type(self.scope) is not ledger.Scope or not gate._integer(self.generation, 1)
                or self.target_branch != "main" or not gate._match(gate._ID, self.consume_event_id)
                or not gate._match(gate._HEX64, self.request_digest)
                or self.merge_method not in ("merge", "squash", "rebase")
                or not gate._match(gate._ID, self.idempotency_key)):
            raise gate.GateError("INVALID_SUBMISSION_BINDING")
        self.scope.validate()

    def digest(self) -> str:
        self.validate()
        return consume.digest(BINDING_DOMAIN, asdict(self))


@dataclass(frozen=True)
class Record:
    schema_version: int
    submission_id: str
    submission_digest: str
    binding: Binding
    sequence: int
    state: str
    lease_fence: int
    evidence_digest: str
    created_ms: int
    reconciliation_status: str
    previous_record_hash: str
    record_hash: str

    def content(self) -> dict:
        data = asdict(self)
        del data["record_hash"]
        return data


def next_record(records: tuple[Record, ...], binding: Binding, state: str, *, fence: int,
                evidence: str, created_ms: int, outcome: str | None = None) -> Record:
    previous = records[-1] if records else None
    digest = binding.digest()
    record = Record(SCHEMA_VERSION, "submission-" + digest, digest, binding, len(records) + 1, state, fence,
                    evidence, created_ms, outcome if state == RECONCILED else _STATUS.get(state),
                    previous.record_hash if previous else ledger.GENESIS, "")
    record = Record(**{**{f.name: getattr(record, f.name) for f in fields(Record)},
                       "record_hash": consume.digest(RECORD_DOMAIN, record.content())})
    verify((*records, record))
    return record


def verify(records: tuple[Record, ...]) -> None:
    """Recompute the full chain. Any gap, edit or illegal step raises."""
    previous = None
    for sequence, record in enumerate(records, 1):
        if type(record) is not Record or type(record.binding) is not Binding:
            raise gate.GateError("SUBMISSION_RECORD_INVALID")
        digest = record.binding.digest()
        state = previous.state if previous else None
        status_ok = (record.reconciliation_status in ledger.OUTCOME_REASONS if record.state == RECONCILED
                     else record.reconciliation_status == _STATUS.get(record.state))
        if (type(record.schema_version) is not int or record.schema_version != SCHEMA_VERSION
                or type(record.sequence) is not int or record.sequence != sequence
                or record.submission_digest != digest or record.submission_id != "submission-" + digest
                or (previous is not None and record.binding != previous.binding)
                or record.state not in TRANSITIONS[state] or not status_ok
                or not gate._integer(record.lease_fence, 1) or not gate._integer(record.created_ms, 1)
                or (previous is not None and (record.lease_fence < previous.lease_fence
                                              or record.created_ms < previous.created_ms))
                or not gate._match(gate._HEX64, record.evidence_digest)
                or record.previous_record_hash != (previous.record_hash if previous else ledger.GENESIS)
                or record.record_hash != consume.digest(RECORD_DOMAIN, record.content())):
            raise gate.GateError("SUBMISSION_RECORD_INVALID")
        previous = record


def record_text(record: Record) -> str:
    return gate.canonical(asdict(record)).decode("ascii")


def record_from(data: object) -> Record:
    """Closed decoder; unknown or missing fields are refused."""
    try:
        if type(data) is not dict or set(data) != {f.name for f in fields(Record)}:
            raise ValueError
        binding = data["binding"]
        if type(binding) is not dict or set(binding) != {f.name for f in fields(Binding)}:
            raise ValueError
        return Record(**dict(data, binding=Binding(**dict(binding, scope=ledger.Scope(**binding["scope"])))))
    except (TypeError, ValueError) as exc:
        raise gate.GateError("SUBMISSION_RECORD_INVALID") from exc


class SubmissionLedger(consume.LeasedLedger, Protocol):
    """Same gate, fence and witness as every other authorization write.

    append_submission_locked re-checks the exact consumed event, its recorded
    completion, the previous records and the lease in one transaction, and
    never accepts RECONCILED.
    """
    def submission_records(self, key: gate.StreamKey) -> tuple[Record, ...]: ...
    def submission_records_locked(self, lease: consume.Lease) -> tuple[Record, ...]: ...
    def append_submission_locked(self, lease: consume.Lease, expected: tuple[Record, ...],
                                 record: Record) -> bool: ...


def _leased(store, key, operation, policy, clock, lease_ms, work, uncertain: str, denied: str) -> consume.Result:
    """Run work under one bounded lease; an error after `attempted` is uncertain."""
    lease, stage = None, []
    try:
        policy.validate()
        if not gate._integer(lease_ms, 1) or lease_ms > policy.deadline_ms:
            return consume.Result("INVALID_LEASE_POLICY")
        budget = gate._Budget(clock, policy)
        lease = store.acquire(key, operation, lease_ms, isolation=consume.SERIALIZABLE)
        if type(lease) is not consume.Lease:
            raise gate.GateError("LEASE_MISSING")
        lease.validate(key, operation, clock)
        if lease.expires_mono_ms > budget.start_mono + lease_ms:
            raise gate.GateError("LEASE_DURATION_UNCONFIRMED")
        result = work(lease, budget, stage)
    except Exception:
        result = consume.Result(uncertain if stage else denied)
    if type(lease) is consume.Lease:
        try:
            store.release(lease)
        except Exception:
            result = consume.Result("LEASE_RELEASE_UNCONFIRMED_NO_REPLAY", result.consume_event_id)
    return result


def _append(store, lease, records, record, stage) -> tuple[Record, ...]:
    stage.append("ATTEMPTED")
    answer = store.append_submission_locked(lease, records, record)
    if answer is False:
        stage.clear()  # proven: nothing was written
        raise gate.GateError("SUBMISSION_APPEND_REFUSED")
    updated = (*records, record)
    if answer is not True or store.submission_records_locked(lease) != updated:
        raise gate.GateError("SUBMISSION_APPEND_UNCERTAIN")
    return updated


def record_intent(store: SubmissionLedger, anchor: gate.AnchorTransport, observer: consume.ConsumeObserver,
                  request: consume.Request, idempotency_key: str, sha_revocation_clear: Callable[[str], bool],
                  policy: gate.Policy, clock: gate.Clock, *, lease_ms: int) -> consume.Result:
    """Durably record one intent after a fresh final readback. Submits nothing."""
    denied, uncertain = "SUBMISSION_DENIED_NO_INTENT", "SUBMISSION_INTENT_UNCERTAIN_RECONCILE_ONLY"
    try:
        request.validate()
        if not gate._match(gate._ID, idempotency_key):
            raise gate.GateError("INVALID_IDEMPOTENCY_KEY")
        operation = "submit-" + consume.digest(b"VORNEQ-MAE-SUBMISSION-OPERATION\0V1\0",
                                               [request.request_digest(), idempotency_key])
    except Exception:
        return consume.Result(denied)
    key = request.attempt.key

    def work(lease, budget, stage):
        old = consume._exact_snapshot(store, lease, key)
        consumed = consume._consume(old)
        if consumed is None or consumed.request_digest != request.request_digest():
            raise gate.GateError("SUBMISSION_REQUIRES_EXACT_CONSUME")
        binding = Binding(key.scope, key.generation, "main", consumed.event_id, consumed.request_digest,
                          request.merge_method, idempotency_key)
        records = store.submission_records_locked(lease)
        verify(records)
        if records and records[0].binding != binding:
            return consume.Result("SUBMISSION_CONFLICT_NO_REPLAY", consumed.event_id)
        if records and records[-1].state != PREPARED:
            return consume.Result("SUBMISSION_ALREADY_RECORDED_RECONCILE_ONLY", consumed.event_id)
        if (consume._state(old) != "CONSUMED" or consume._pending_cancel(old)
                or store.unresolved_consume_locked(lease) is not False
                or budget.check() >= request.authorization_expires_ms):
            raise gate.GateError("SUBMISSION_NOT_ELIGIBLE")
        if not records:
            records = _append(store, lease, (), next_record(
                (), binding, PREPARED, fence=lease.fencing_token, evidence=consumed.payload_digest,
                created_ms=budget.check()), stage)
            stage.clear()  # PREPARED alone never means that anything was sent
        _, anchor_expiry = gate._latest_anchor(old, anchor, budget)
        nonce, started = budget.challenge()
        final = observer.observe(request, lease, "FINAL", nonce)
        expiry = gate._verify(final, policy.freshness, consume.OBSERVER_DOMAIN, consume.observer_fields(
            old.checkpoint(), request, lease, policy.freshness.authority_id, "FINAL", nonce), started, budget)
        if sha_revocation_clear(key.scope.head_sha) is not True:
            raise gate.GateError("SHA_REVOKED_OR_UNKNOWN")
        if store.record_incident_locked(lease, consumed, "SUBMISSION_FINAL_READBACK",
                                        (("FINAL_READBACK", final),)) is not True:
            raise gate.GateError("SUBMISSION_EVIDENCE_UNCONFIRMED")
        lease.validate(key, operation, clock)
        if (store.confirm_locked(lease, old) is not True
                or budget.check() >= min(anchor_expiry, expiry, request.authorization_expires_ms)):
            raise gate.GateError("SUBMISSION_PRECONDITION_CHANGED")
        _append(store, lease, records, next_record(
            records, binding, INTENT, fence=lease.fencing_token, evidence=consume.receipt_digest(final),
            created_ms=budget.check()), stage)
        return consume.Result("SUBMISSION_INTENT_RECORDED_NO_SUBMISSION", consumed.event_id)

    return _leased(store, key, operation, policy, clock, lease_ms, work, uncertain, denied)


def record_progress(store: SubmissionLedger, key: gate.StreamKey, submission_digest: str, state: str,
                    evidence_digest: str, policy: gate.Policy, clock: gate.Clock, *, lease_ms: int) -> consume.Result:
    """Note a lost answer or a running observation. Never a result, never a retry."""
    denied = "SUBMISSION_PROGRESS_DENIED"
    if (state not in (UNCERTAIN, PENDING) or type(key) is not gate.StreamKey
            or not all(gate._match(gate._HEX64, v) for v in (submission_digest, evidence_digest))):
        return consume.Result(denied)

    def work(lease, budget, stage):
        records = store.submission_records_locked(lease)
        if not records or records[0].submission_digest != submission_digest:
            raise gate.GateError("SUBMISSION_UNKNOWN")
        if records[-1].state == state and records[-1].evidence_digest == evidence_digest:
            return consume.Result("SUBMISSION_PROGRESS_ALREADY_RECORDED")
        _append(store, lease, records, next_record(
            records, records[0].binding, state, fence=lease.fencing_token, evidence=evidence_digest,
            created_ms=budget.check()), stage)
        return consume.Result("SUBMISSION_PROGRESS_RECORDED_NO_REPLAY")

    operation = "progress-" + consume.digest(b"VORNEQ-MAE-SUBMISSION-PROGRESS\0V1\0",
                                             [submission_digest, state, evidence_digest])
    return _leased(store, key, operation, policy, clock, lease_ms, work,
                   "SUBMISSION_PROGRESS_UNCERTAIN_RECONCILE_ONLY", denied)
