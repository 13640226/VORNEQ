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
                or self.kind not in ("AUTHORIZE", "REVOKE")
                or type(self.actor_id) is not int or self.actor_id != OWNER_USER_ID
                or not _matches(_DIGEST, self.source_digest) or not isinstance(self.scope, Scope)):
            raise LedgerError("invalid command identity or source digest")
        self.scope.validate()


@dataclass(frozen=True)
class Entry:
    sequence: int
    previous_digest: str
    command: Command
    digest: str


@dataclass(frozen=True)
class Anchor:
    repository_id: int
    sequence: int
    digest: str


def _entry_digest(sequence: int, previous: str, command: Command) -> str:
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
    for sequence, entry in enumerate(entries, 1):
        if (not isinstance(entry, Entry) or type(entry.sequence) is not int
                or entry.sequence != sequence or entry.previous_digest != previous
                or not isinstance(entry.command, Command)):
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
        if cmd.kind == "REVOKE":
            states[key] = (cmd.scope, "REVOKED")
        elif existing is not None:
            # Even an otherwise valid second authorization cannot clear a
            # tombstone or renew the same ID. Exact event replay is handled
            # by plan_append before a new entry is created.
            raise LedgerError("authorization ID already used")
        else:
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
