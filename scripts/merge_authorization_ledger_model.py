"""H-01/S-06 candidate lifecycle contract: pure, offline reference model.

NO storage adapter, credentials, event intake, workflow or operational gate.
The caller must authenticate commands and independently obtain the latest
trusted anchor. A digest chain alone cannot detect rollback of both the chain
and its anchor. plan_append is not a commit: a future adapter must implement
atomic compare-and-swap, durable anchor reconciliation and deny on uncertainty.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re

REPOSITORY_ID = 1353191076
OWNER_USER_ID = 199411505
_SHA = re.compile(r"[0-9a-f]{40}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,127}")
GENESIS = "0" * 64


class LedgerError(ValueError):
    """Missing, conflicting, stale, malformed or untrusted evidence."""


def _positive(value: object) -> bool:
    return type(value) is int and value > 0


def _matches(pattern: re.Pattern, value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


@dataclass(frozen=True)
class Scope:
    repository_id: int
    pr_number: int
    authorization_id: str
    head_sha: str
    base_sha: str

    def validate(self) -> None:
        if (type(self.repository_id) is not int or self.repository_id != REPOSITORY_ID
                or not _positive(self.pr_number) or not _matches(_ID, self.authorization_id)
                or not _matches(_SHA, self.head_sha) or not _matches(_SHA, self.base_sha)):
            raise LedgerError("invalid authorization scope")


@dataclass(frozen=True)
class Command:
    event_id: str
    kind: str
    scope: Scope
    actor_id: int
    source_digest: str

    def validate(self) -> None:
        if (not _matches(_ID, self.event_id) or not isinstance(self.kind, str)
                or self.kind not in ("AUTHORIZE", "REVOKE", "REVOKE_REQUESTED_AFTER_CONSUME")
                or type(self.actor_id) is not int or self.actor_id != OWNER_USER_ID
                or not _matches(_DIGEST, self.source_digest) or not isinstance(self.scope, Scope)):
            raise LedgerError("invalid command identity or source digest")
        self.scope.validate()


@dataclass(frozen=True)
class ConsumeEvent:
    """Distinct internal event, not an owner comment or owner command."""
    event_id: str
    scope: Scope
    generation: int
    lease_fence: int
    client_request_id: str
    request_digest: str
    payload_digest: str
    pre_checkpoint_id: str
    pre_receipt_digest: str
    owner_event_id: str
    evaluator_sha: str
    run_id: int
    run_attempt: int
    kind: str = "CONSUME"

    def validate(self) -> None:
        if (self.kind != "CONSUME" or type(self.scope) is not Scope
                or not all(_matches(_ID, v) for v in (self.event_id, self.client_request_id, self.owner_event_id))
                or not all(_matches(_DIGEST, v) for v in (self.request_digest, self.payload_digest,
                                                        self.pre_checkpoint_id, self.pre_receipt_digest))
                or not _matches(_SHA, self.evaluator_sha)
                or self.evaluator_sha != self.scope.base_sha
                or not all(_positive(v) and v <= (1 << 53) - 1
                           for v in (self.generation, self.lease_fence, self.run_id, self.run_attempt))):
            raise LedgerError("invalid consume event")
        self.scope.validate()


@dataclass(frozen=True)
class RecoveryEvent:
    """Quarantine or explicit owner administrative closure, never a grant."""
    event_id: str
    kind: str
    scope: Scope
    generation: int
    lease_fence: int
    related_event_id: str
    evidence_digest: str
    reason_code: str
    owner_id: int | None = None

    def validate(self) -> None:
        if (self.kind not in ("QUARANTINE", "RECOVERY_CLOSED")
                or type(self.scope) is not Scope
                or not all(_matches(_ID, v) for v in (self.event_id, self.related_event_id, self.reason_code))
                or not _matches(_DIGEST, self.evidence_digest)
                or not all(_positive(v) and v <= (1 << 53) - 1
                           for v in (self.generation, self.lease_fence))
                or (self.kind == "QUARANTINE" and self.owner_id is not None)
                or (self.kind == "RECOVERY_CLOSED" and
                    (type(self.owner_id) is not int or self.owner_id != OWNER_USER_ID))):
            raise LedgerError("invalid recovery event")
        self.scope.validate()


@dataclass(frozen=True)
class OutcomeEvent:
    """Terminal, independently observed result of one submitted attempt.

    submission_digest names the submission record. Without one there was no
    attempt to resolve: neither MERGED nor MERGE_FAILED may be recorded.
    observed_base_sha is recorded as seen, also when it differs from the
    authorized base (RR-14); it is evidence, not an approval of the drift.
    """
    event_id: str
    kind: str
    scope: Scope
    generation: int
    lease_fence: int
    related_event_id: str
    submission_digest: str
    observation_digest: str
    reason_code: str
    merge_commit_sha: str | None = None
    observed_base_sha: str | None = None

    def validate(self) -> None:
        merged = self.kind == "MERGED"
        shas = (self.merge_commit_sha, self.observed_base_sha)
        if (not isinstance(self.kind, str) or self.kind not in OUTCOME_REASONS
                or type(self.scope) is not Scope
                or not all(_matches(_ID, v) for v in (self.event_id, self.related_event_id))
                or not all(_matches(_DIGEST, v) for v in (self.submission_digest, self.observation_digest))
                or not all(_positive(v) and v <= (1 << 53) - 1
                           for v in (self.generation, self.lease_fence))
                or not isinstance(self.reason_code, str) or self.reason_code not in OUTCOME_REASONS[self.kind]
                or (merged and not all(_matches(_SHA, v) for v in shas))
                or (not merged and shas != (None, None))):
            raise LedgerError("invalid outcome event")
        self.scope.validate()
        if merged and self.merge_commit_sha in (self.scope.base_sha, self.observed_base_sha):
            raise LedgerError("merge commit cannot be the base")


# Closed list. Timeout, lost response or "still open" is never a failure.
OUTCOME_REASONS = {"MERGED": ("CONFIRMED_BY_GITHUB",),
                   "MERGE_FAILED": ("REJECTED_BY_GITHUB", "PR_CLOSED_UNMERGED")}
LifecycleEvent = Command | ConsumeEvent | RecoveryEvent | OutcomeEvent
PROTOCOL_EVENTS = (ConsumeEvent, RecoveryEvent, OutcomeEvent)
EVENT_TYPES = (Command, *PROTOCOL_EVENTS)


@dataclass(frozen=True)
class Entry:
    sequence: int
    previous_digest: str
    command: LifecycleEvent
    digest: str


@dataclass(frozen=True)
class Anchor:
    repository_id: int
    sequence: int
    digest: str


def _entry_digest(sequence: int, previous: str, command: LifecycleEvent) -> str:
    payload = {"version": 1, "sequence": sequence, "previous_digest": previous,
               "command": asdict(command)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def genesis() -> Anchor:
    return Anchor(REPOSITORY_ID, 0, GENESIS)


def inspect(entries: tuple[Entry, ...], trusted_anchor: Anchor) -> dict[str, tuple[Scope, str]]:
    """Validate a complete snapshot against a separately authenticated latest anchor.

    REVOKE is monotone, including a revoke received before an authorization.
    Authorization IDs are repository-global and cannot be reused across scope.
    No mutable source comment is consulted to derive authoritative state.
    """
    if (not isinstance(entries, tuple) or not isinstance(trusted_anchor, Anchor)
            or type(trusted_anchor.repository_id) is not int
            or trusted_anchor.repository_id != REPOSITORY_ID
            or type(trusted_anchor.sequence) is not int or trusted_anchor.sequence < 0
            or not _matches(_DIGEST, trusted_anchor.digest)
            or trusted_anchor.sequence != len(entries)):
        raise LedgerError("missing or non-current anchor/snapshot")
    previous = GENESIS
    seen: set[str] = set()
    states: dict[str, tuple[Scope, str]] = {}
    authorizers: dict[str, str] = {}
    consumers: dict[str, ConsumeEvent] = {}
    quarantines: dict[str, RecoveryEvent] = {}
    for sequence, entry in enumerate(entries, 1):
        if (not isinstance(entry, Entry) or type(entry.sequence) is not int
                or entry.sequence != sequence or entry.previous_digest != previous
                or type(entry.command) not in EVENT_TYPES):
            raise LedgerError("missing, reordered, or malformed ledger entry")
        cmd = entry.command
        cmd.validate()
        if cmd.event_id in seen:
            raise LedgerError("duplicate event in ledger")
        seen.add(cmd.event_id)
        if entry.digest != _entry_digest(sequence, previous, cmd):
            raise LedgerError("entry digest mismatch")
        previous = entry.digest
        key = cmd.scope.authorization_id
        existing = states.get(key)
        if existing and existing[0] != cmd.scope:
            raise LedgerError("authorization ID reused across scope")
        prior = existing[1] if existing else None
        if type(cmd) is ConsumeEvent:
            if prior != "ACTIVE" or authorizers.get(key) != cmd.owner_event_id or key in consumers:
                raise LedgerError("consume requires active authorization and unique owner event")
            consumers[key] = cmd
            states[key] = (cmd.scope, "CONSUMED")
        elif type(cmd) is RecoveryEvent:
            consumed = consumers.get(key)
            if cmd.kind == "QUARANTINE":
                if (prior != "CONSUMED" or consumed is None or cmd.related_event_id != consumed.event_id
                        or cmd.generation != consumed.generation or cmd.lease_fence < consumed.lease_fence):
                    raise LedgerError("quarantine requires consumed authorization")
                quarantines[key] = cmd
                states[key] = (cmd.scope, "QUARANTINED")
            else:
                q = quarantines.get(key)
                if (prior != "QUARANTINED" or q is None or cmd.related_event_id != q.event_id
                        or cmd.generation != q.generation or cmd.lease_fence <= q.lease_fence):
                    raise LedgerError("closure requires quarantined authorization and new lease")
                states[key] = (cmd.scope, "RECOVERY_CLOSED")
        elif type(cmd) is OutcomeEvent:
            consumed = consumers.get(key)
            if (prior != "CONSUMED" or consumed is None or cmd.related_event_id != consumed.event_id
                    or cmd.generation != consumed.generation or cmd.lease_fence < consumed.lease_fence):
                raise LedgerError("outcome requires consumed authorization")
            states[key] = (cmd.scope, cmd.kind)
        elif cmd.kind == "REVOKE_REQUESTED_AFTER_CONSUME":
            if prior not in ("CONSUMED", "QUARANTINED", "MERGED", "MERGE_FAILED"):
                raise LedgerError("cancellation requires consumed authorization")
            # Audit-only; never changes a consumed, quarantined or final state.
        elif cmd.kind == "REVOKE":
            if prior in ("CONSUMED", "QUARANTINED", "RECOVERY_CLOSED", "MERGED", "MERGE_FAILED"):
                raise LedgerError("use explicit post-consume cancellation")
            states[key] = (cmd.scope, "REVOKED")
        elif existing is not None:
            raise LedgerError("authorization ID already used")
        else:
            authorizers[key] = cmd.event_id
            states[key] = (cmd.scope, "ACTIVE")
    if previous != trusted_anchor.digest:
        raise LedgerError("trusted anchor tip does not match snapshot")
    return states


def plan_append(entries: tuple[Entry, ...], trusted_anchor: Anchor, command: Command,
                *, source_authenticated: bool) -> tuple[tuple[Entry, ...], Anchor]:
    """Plan a CAS append. This return is NOT a durable receipt.

    source_authenticated must come from a trusted intake boundary (not from
    user payload); this reference model cannot prove that boundary itself.
    Identical retries return an unchanged plan. Conflicting replay denies.
    """
    inspect(entries, trusted_anchor)
    if source_authenticated is not True or not isinstance(command, Command):
        raise LedgerError("unverified command source")
    return _plan_event(entries, trusted_anchor, command)


def plan_protocol_event(entries: tuple[Entry, ...], trusted_anchor: Anchor,
                        event: ConsumeEvent | RecoveryEvent | OutcomeEvent) -> tuple[tuple[Entry, ...], Anchor]:
    """Pure internal transition plan; does NOT acquire a lease or commit.

    Only the fenced coordinator may use this plan for a write. No caller
    assertion here authenticates a worker, owner closure or anchor evidence.
    """
    inspect(entries, trusted_anchor)
    if type(event) not in PROTOCOL_EVENTS:
        raise LedgerError("invalid internal protocol event")
    return _plan_event(entries, trusted_anchor, event)


def _plan_event(entries: tuple[Entry, ...], trusted_anchor: Anchor,
                command: LifecycleEvent) -> tuple[tuple[Entry, ...], Anchor]:
    command.validate()
    for entry in entries:
        if entry.command.event_id == command.event_id:
            if entry.command != command:
                raise LedgerError("conflicting event replay")
            return entries, trusted_anchor
    sequence = trusted_anchor.sequence + 1
    digest = _entry_digest(sequence, trusted_anchor.digest, command)
    updated = (*entries, Entry(sequence, trusted_anchor.digest, command, digest))
    proposed = Anchor(REPOSITORY_ID, sequence, digest)
    inspect(updated, proposed)
    return updated, proposed


def eligible_reference(entries: tuple[Entry, ...], trusted_anchor: Anchor,
                       scope: Scope, *, sha_revocation_clear: bool) -> bool:
    """Reference eligibility only, never an operational ALLOW or merge grant.

    A SHA-wide denial/unknown overrides even an ACTIVE scoped authorization.
    """
    if not isinstance(scope, Scope):
        raise LedgerError("invalid scope")
    scope.validate()
    states = inspect(entries, trusted_anchor)
    return sha_revocation_clear is True and states.get(scope.authorization_id) == (scope, "ACTIVE")
