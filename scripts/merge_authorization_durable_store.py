"""Durable LeasedLedger reference candidate: file-backed, offline, synthetic.

SQLite file only, chosen because it gives real transactions and real process
crash behaviour without a server. This is NOT the PostgreSQL adapter, NOT a
migration and NOT connected to any workflow, service or credential. It proves
the storage contract is implementable and testable; it qualifies nothing.

Every mutation runs in one BEGIN IMMEDIATE transaction (single writer, hence
serial). Each revision commits to the full content of every material table.
An external witness is told the next revision BEFORE the local commit and
confirms it AFTER, and nothing is acknowledged to the caller in between. So an
older, forked, edited or unannounced state is refused. Reads change neither
the ledger nor the witness; reconcile_witness() is the explicit exception.

Threat boundary: an actor who can write the file but not the witness is
detected. An actor holding both credentials, or this process, is not.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Protocol
import uuid

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_anchor_recovery as recovery
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger
from scripts import merge_authorization_submission as submission

APPLICATION_ID = 0x564D4145  # "VMAE"
SCHEMA_VERSION = 4
REVISION_DOMAIN = b"VORNEQ-MAE-STORE-REVISION\0V2\0"
STATE_DOMAIN = b"VORNEQ-MAE-STORE-STATE\0V2\0"
# Every table that can influence a decision, with a total order. An unlisted
# table is refused on every access, so none can be left out silently.
_MATERIAL = {"clock_epoch": "ordinal", "stream": "authorization_id", "event": "authorization_id, sequence",
             "intent": "event_id", "evidence": "id", "idempotency_conflict": "conflict_id",
             "submission_record": "authorization_id, sequence",
             "anchor_recovery": "decision_id, sequence"}
_TYPES = {t.__name__: t for t in ledger.EVENT_TYPES}
# A new generation may start only when no sibling can still consume or is
# awaiting an outcome. MERGED is absent on purpose: that target is finished.
# EXPIRED/SUPERSEDED are not modelled yet.
_CLOSED_FOR_REPLACEMENT = ("ABSENT", "REVOKED", "RECOVERY_CLOSED", "MERGE_FAILED")


def _append_only(table: str) -> str:
    return "".join(
        f"CREATE TRIGGER {table}_no_{verb.lower()} BEFORE {verb} ON {table} "
        f"BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY'); END;\n" for verb in ("UPDATE", "DELETE"))


_SCHEMA = """
CREATE TABLE revision_log (
  revision INTEGER PRIMARY KEY CHECK (revision > 0),
  digest TEXT NOT NULL UNIQUE,
  operation_digest TEXT NOT NULL,
  state_digest TEXT NOT NULL,
  operation TEXT NOT NULL);
CREATE TABLE clock_epoch (
  ordinal INTEGER PRIMARY KEY CHECK (ordinal > 0),
  epoch TEXT NOT NULL UNIQUE,
  high_mono INTEGER NOT NULL CHECK (high_mono >= 0));
CREATE TRIGGER clock_epoch_no_delete BEFORE DELETE ON clock_epoch
  BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY'); END;
CREATE TRIGGER clock_epoch_monotonic BEFORE UPDATE ON clock_epoch
  WHEN NEW.high_mono < OLD.high_mono OR NEW.epoch <> OLD.epoch OR NEW.ordinal <> OLD.ordinal
  BEGIN SELECT RAISE(ABORT, 'CLOCK_NOT_MONOTONIC'); END;
CREATE TABLE stream (
  authorization_id TEXT PRIMARY KEY,
  repository_id INTEGER NOT NULL, pr_number INTEGER NOT NULL, head_sha TEXT NOT NULL,
  generation INTEGER NOT NULL CHECK (generation > 0),
  key_json TEXT NOT NULL,
  tip_sequence INTEGER NOT NULL CHECK (tip_sequence >= 0), tip_digest TEXT NOT NULL,
  state TEXT NOT NULL,
  fence INTEGER NOT NULL CHECK (fence > 0),
  lease_id TEXT, lease_operation TEXT, lease_expires INTEGER, lease_acquired INTEGER, lease_epoch TEXT,
  UNIQUE (repository_id, pr_number, head_sha, generation));
CREATE UNIQUE INDEX one_active_per_target ON stream (repository_id, pr_number, head_sha)
  WHERE state = 'ACTIVE';
CREATE TRIGGER stream_no_delete BEFORE DELETE ON stream
  BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY'); END;
CREATE TRIGGER stream_monotonic BEFORE UPDATE ON stream
  WHEN NEW.fence < OLD.fence OR NEW.tip_sequence < OLD.tip_sequence
    OR NEW.authorization_id <> OLD.authorization_id OR NEW.key_json <> OLD.key_json
    OR NEW.repository_id <> OLD.repository_id OR NEW.pr_number <> OLD.pr_number
    OR NEW.head_sha <> OLD.head_sha OR NEW.generation <> OLD.generation
  BEGIN SELECT RAISE(ABORT, 'STREAM_NOT_MONOTONIC'); END;
CREATE TABLE event (
  authorization_id TEXT NOT NULL REFERENCES stream (authorization_id),
  sequence INTEGER NOT NULL CHECK (sequence > 0),
  event_id TEXT NOT NULL UNIQUE,
  previous_digest TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
  body TEXT NOT NULL,
  PRIMARY KEY (authorization_id, sequence));
CREATE TABLE intent (
  repository_id INTEGER NOT NULL, pr_number INTEGER NOT NULL,
  authorization_id TEXT NOT NULL REFERENCES stream (authorization_id),
  generation INTEGER NOT NULL,
  operation_type TEXT NOT NULL CHECK (operation_type = 'CONSUME'),
  client_request_id TEXT NOT NULL,
  request_digest TEXT NOT NULL, payload_digest TEXT NOT NULL,
  event_id TEXT NOT NULL UNIQUE, event_body TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('PENDING', 'COMMITTED', 'DEFINITIVELY_ABORTED')),
  PRIMARY KEY (repository_id, pr_number, authorization_id, generation, operation_type, client_request_id));
CREATE UNIQUE INDEX one_pending_per_stream ON intent (authorization_id) WHERE state = 'PENDING';
CREATE TRIGGER intent_no_delete BEFORE DELETE ON intent
  BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY'); END;
CREATE TRIGGER intent_resolve_once BEFORE UPDATE ON intent
  WHEN OLD.state <> 'PENDING' OR NEW.state = 'PENDING'
    OR NEW.repository_id <> OLD.repository_id OR NEW.pr_number <> OLD.pr_number
    OR NEW.authorization_id <> OLD.authorization_id OR NEW.generation <> OLD.generation
    OR NEW.client_request_id <> OLD.client_request_id
    OR NEW.request_digest <> OLD.request_digest OR NEW.payload_digest <> OLD.payload_digest
    OR NEW.event_id <> OLD.event_id OR NEW.event_body <> OLD.event_body
  BEGIN SELECT RAISE(ABORT, 'INTENT_RESOLUTION_IS_FINAL'); END;
CREATE TABLE evidence (
  id INTEGER PRIMARY KEY,
  event_id TEXT NOT NULL REFERENCES intent (event_id),
  record TEXT NOT NULL CHECK (record IN ('INTENT', 'COMPLETION', 'INCIDENT')),
  code TEXT NOT NULL, phase TEXT, body BLOB, signature BLOB);
CREATE UNIQUE INDEX one_completion_phase ON evidence (event_id, phase) WHERE record = 'COMPLETION';
CREATE TABLE idempotency_conflict (
  conflict_id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL REFERENCES intent (event_id),
  kind TEXT NOT NULL CHECK (kind IN ('REQUEST_MISMATCH', 'PAYLOAD_ONLY_MISMATCH')),
  attempted_request_digest TEXT NOT NULL, attempted_payload_digest TEXT NOT NULL);
CREATE TABLE submission_record (
  authorization_id TEXT NOT NULL REFERENCES stream (authorization_id),
  sequence INTEGER NOT NULL CHECK (sequence > 0),
  consume_event_id TEXT NOT NULL REFERENCES intent (event_id),
  idempotency_key TEXT NOT NULL, submission_digest TEXT NOT NULL, state TEXT NOT NULL,
  record_hash TEXT NOT NULL UNIQUE, body TEXT NOT NULL,
  PRIMARY KEY (authorization_id, sequence));
CREATE UNIQUE INDEX one_submission_per_consume ON submission_record (consume_event_id) WHERE sequence = 1;
CREATE UNIQUE INDEX one_submission_per_key ON submission_record (idempotency_key) WHERE sequence = 1;
CREATE TABLE anchor_recovery (
  decision_id TEXT NOT NULL,
  sequence INTEGER NOT NULL CHECK (sequence > 0),
  authorization_id TEXT NOT NULL REFERENCES stream (authorization_id),
  decision TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('START', 'STEP', 'DONE')),
  checkpoint_id TEXT NOT NULL, body BLOB NOT NULL, signature BLOB NOT NULL,
  PRIMARY KEY (decision_id, sequence));
""" + "".join(_append_only(t) for t in ("revision_log", "event", "evidence", "idempotency_conflict",
                                        "submission_record", "anchor_recovery"))


Revision = tuple[int, str]


@dataclass(frozen=True)
class WitnessState:
    confirmed: Revision
    prepared: Revision | None = None


class RevisionWitness(Protocol):
    """Monotonic record held OUTSIDE the store's backup and failure domain.

    prepare() is an atomic compare-and-swap on `confirmed`; it may replace an
    earlier prepared value, never a confirmed one. confirm() promotes exactly
    the prepared value. Neither may ever lower a revision. A witness restored
    together with the store detects nothing.
    """
    def head(self) -> WitnessState: ...
    def prepare(self, confirmed: Revision, new: Revision) -> bool: ...
    def confirm(self, new: Revision) -> bool: ...


def _revision(value: object) -> bool:
    return (type(value) is tuple and len(value) == 2 and gate._integer(value[0])
            and gate._match(gate._HEX64, value[1]) and (value[0] > 0 or value[1] == ledger.GENESIS))


def _witnessed(witness: RevisionWitness) -> WitnessState:
    """Transport errors and malformed answers are never an empty witness."""
    try:
        state = witness.head()
    except Exception as exc:
        raise gate.GateError("STORE_WITNESS_UNAVAILABLE") from exc
    if (type(state) is not WitnessState or not _revision(state.confirmed)
            or (state.prepared is not None and (not _revision(state.prepared)
                                                or state.prepared[0] != state.confirmed[0] + 1))):
        raise gate.GateError("STORE_WITNESS_MALFORMED")
    return state


def _told(call, *args) -> bool:
    try:
        return call(*args) is True
    except Exception:
        return False


def _dump(value: object) -> str:
    return gate.canonical(value).decode("ascii")


def _load(text: str) -> object:
    try:
        data = json.loads(text)
        if _dump(data) != text:
            raise ValueError
        return data
    except (ValueError, TypeError, RecursionError) as exc:
        raise gate.GateError("STORE_RECORD_NONCANONICAL") from exc


def _build(cls, data):
    if type(data) is not dict or set(data) != {f.name for f in fields(cls)}:
        raise gate.GateError("STORE_RECORD_FIELDS_MISMATCH")
    return cls(**dict(data, scope=ledger.Scope(**data["scope"]))) if "scope" in data else cls(**data)


def _event_text(event: ledger.LifecycleEvent) -> str:
    return _dump({"type": type(event).__name__, "event": asdict(event)})


def _event(text: str) -> ledger.LifecycleEvent:
    data = _load(text)
    if type(data) is not dict or set(data) != {"type", "event"} or data["type"] not in _TYPES:
        raise gate.GateError("STORE_EVENT_TYPE_UNKNOWN")
    event = _build(_TYPES[data["type"]], data["event"])
    event.validate()
    return event


class DurableStore:
    """LeasedLedger over one file. One connection per operation; no caching.

    clock_epoch names the monotonic clock's domain (for example a boot ID),
    not the process. Monotonic values from another epoch are meaningless, so a
    lease from another epoch is never honoured; its fence is still outranked.
    """

    def __init__(self, path: str | Path, clock: gate.Clock, witness: RevisionWitness,
                 *, clock_epoch: str, busy_ms: int = 1000):
        if not gate._match(gate._ID, clock_epoch) or not gate._integer(busy_ms, 1) or busy_ms > 60000:
            raise gate.GateError("STORE_CONFIGURATION_INVALID")
        self.path = Path(path).absolute()
        self.clock, self.witness, self.epoch, self.busy_ms = clock, witness, clock_epoch, busy_ms

    # -- transaction and rollback detection --------------------------------

    @classmethod
    def initialize(cls, path: str | Path, witness: RevisionWitness) -> None:
        """Create a new empty file. Refuses an existing file or a used witness."""
        if _witnessed(witness) != WitnessState((0, ledger.GENESIS)):
            raise gate.GateError("STORE_ROLLBACK_DETECTED")
        path = Path(path).absolute()
        try:
            path.touch(mode=0o600, exist_ok=False)
        except FileExistsError as exc:
            raise gate.GateError("STORE_ALREADY_EXISTS") from exc
        db = sqlite3.connect(path, isolation_level=None)
        try:
            db.execute("PRAGMA synchronous=EXTRA")
            db.executescript(f"BEGIN IMMEDIATE;{_SCHEMA}PRAGMA application_id={APPLICATION_ID};"
                             f"PRAGMA user_version={SCHEMA_VERSION};COMMIT;")
        finally:
            db.close()

    def _connect(self) -> sqlite3.Connection:
        # mode=rw: a missing file is an error, never a fresh empty ledger.
        db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, isolation_level=None,
                             timeout=self.busy_ms / 1000)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=EXTRA")
            if (db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
                    or db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION):
                raise gate.GateError("STORE_SCHEMA_UNKNOWN")
            return db
        except BaseException:
            db.close()
            raise

    @staticmethod
    def _state_digest(db) -> str:
        """Commit to the content of every material table, not to its triggers."""
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables != set(_MATERIAL) | {"revision_log"}:
            raise gate.GateError("STORE_SCHEMA_UNKNOWN")
        total = hashlib.sha256(STATE_DOMAIN)
        for table, order in _MATERIAL.items():
            total.update(gate.canonical(["table", table]))
            for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
                total.update(b"\n" + gate.canonical(
                    [["blob", v.hex()] if type(v) is bytes else v for v in row]))
        return total.hexdigest()

    @staticmethod
    def _revision_digest(revision: int, previous: str, operation: str,
                         operation_digest: str, state_digest: str) -> str:
        return hashlib.sha256(REVISION_DOMAIN + gate.canonical(
            {"revision": revision, "previous": previous, "operation": operation,
             "operation_digest": operation_digest, "state_digest": state_digest})).hexdigest()

    def _local(self, db) -> list[Revision]:
        """Recompute the whole chain and the current state commitment."""
        chain, state = [(0, ledger.GENESIS)], None
        for row in db.execute("SELECT * FROM revision_log ORDER BY revision"):
            revision, digest = row["revision"], row["digest"]
            state = row["state_digest"]
            if revision != chain[-1][0] + 1 or digest != self._revision_digest(
                    revision, chain[-1][1], row["operation"], row["operation_digest"], state):
                raise gate.GateError("STORE_REVISION_CHAIN_INVALID")
            chain.append((revision, digest))
        actual = self._state_digest(db)
        if state is None:
            if any(db.execute(f"SELECT 1 FROM {table}").fetchone() for table in _MATERIAL):
                raise gate.GateError("STORE_STATE_MISMATCH")
        elif actual != state:
            raise gate.GateError("STORE_STATE_MISMATCH")
        return chain

    def _synchronize(self, db, *, repair: bool) -> Revision:
        """Refuse rollback, fork or edit. Only repair=True may touch the witness.

        The store may lead by exactly one revision, and only by the one that
        was announced before its commit: then only the confirmation was lost.
        """
        chain, seen = self._local(db), _witnessed(self.witness)
        local, confirmed = chain[-1], seen.confirmed
        if confirmed[0] > local[0]:
            raise gate.GateError("STORE_ROLLBACK_DETECTED")
        if chain[confirmed[0]] != confirmed:
            raise gate.GateError("STORE_FORK_DETECTED")
        if local[0] - confirmed[0] > 1:
            raise gate.GateError("STORE_WITNESS_GAP")
        if local != confirmed:
            if seen.prepared != local:
                raise gate.GateError("STORE_UNANNOUNCED_COMMIT")
            if not repair:
                raise gate.GateError("STORE_RECONCILIATION_REQUIRED")
            if not _told(self.witness.confirm, local) and _witnessed(self.witness).confirmed != local:
                raise gate.GateError("STORE_WITNESS_UNCONFIRMED")
        return local

    def _acknowledge(self, after: Revision) -> None:
        if _told(self.witness.confirm, after):
            return
        # Another writer may already have confirmed this commit, and more.
        with self._reading() as db:
            chain, confirmed = self._local(db), _witnessed(self.witness).confirmed
            if (len(chain) > confirmed[0] >= after[0] and chain[confirmed[0]] == confirmed
                    and chain[after[0]] == after):
                return
        raise gate.GateError("STORE_WITNESS_UNCONFIRMED")

    @contextmanager
    def _reading(self):
        """One consistent snapshot; SQLite itself refuses any write to it.

        Opening may still let SQLite roll back a dead writer's journal. That
        restores the last commit and is not a logical change.
        """
        db = self._connect()
        try:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            yield db
        except sqlite3.OperationalError as exc:
            raise gate.GateError("STORE_READ_UNAVAILABLE") from exc
        finally:
            db.close()

    @contextmanager
    def _view(self):
        with self._reading() as db:
            self._synchronize(db, repair=False)
            yield db

    @contextmanager
    def _transaction(self):
        """Yield (db, record). record(op, detail) marks the operation mutating.

        An error before COMMIT is a proven rollback. An error from COMMIT or
        from the confirmation is uncertain; it is raised, never retried here.
        """
        db = self._connect()
        try:
            try:
                db.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                raise gate.GateError("STORE_BUSY_NO_COMMIT") from exc
            pending: list[tuple[str, object]] = []
            after = None
            try:
                before = self._synchronize(db, repair=True)
                yield db, lambda operation, detail: pending.append((operation, detail))
                if pending:
                    operation = ",".join(op for op, _ in pending)
                    detail = hashlib.sha256(gate.canonical(pending)).hexdigest()
                    state = self._state_digest(db)
                    after = (before[0] + 1, self._revision_digest(before[0] + 1, before[1], operation, detail, state))
                    db.execute("INSERT INTO revision_log VALUES (?,?,?,?,?)", (*after, detail, state, operation))
                    # Announced under the write lock, so no later writer can
                    # replace it before this transaction has ended.
                    if not _told(self.witness.prepare, before, after):
                        raise gate.GateError("STORE_WITNESS_REFUSED_NO_COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            try:
                db.execute("COMMIT")
            except sqlite3.Error as exc:
                raise gate.GateError("STORE_COMMIT_UNCERTAIN") from exc
        finally:
            db.close()
        if after is not None:
            self._acknowledge(after)

    def reconcile_witness(self) -> Revision:
        """Explicit repair of one lost confirmation. CHANGES THE WITNESS.

        Not covered by a read-only authorization. Never changes the ledger,
        never resolves an intent, never confirms an unannounced commit.
        """
        with self._transaction() as (db, _):
            return self._local(db)[-1]

    # -- records ------------------------------------------------------------

    @staticmethod
    def _load_stream(db, authorization_id: str) -> tuple[sqlite3.Row, gate.Snapshot]:
        row = db.execute("SELECT * FROM stream WHERE authorization_id=?", (authorization_id,)).fetchone()
        if row is None:
            raise gate.GateError("STREAM_NOT_PROVISIONED")
        key = _build(gate.StreamKey, _load(row["key_json"]))
        entries = tuple(ledger.Entry(e["sequence"], e["previous_digest"], _event(e["body"]), e["digest"])
                        for e in db.execute("SELECT * FROM event WHERE authorization_id=? ORDER BY sequence",
                                            (authorization_id,)))
        snapshot = gate.Snapshot(key, entries, len(entries))
        state = consume._state(snapshot)  # validates the full chain
        tip = snapshot.anchor()
        if ((row["tip_sequence"], row["tip_digest"], row["state"]) != (tip.sequence, tip.digest, state)
                or (row["repository_id"], row["pr_number"], row["head_sha"], row["generation"])
                != (key.scope.repository_id, key.scope.pr_number, key.scope.head_sha, key.generation)
                or key.scope.authorization_id != authorization_id):
            raise gate.GateError("STREAM_REGISTRY_MISMATCH")
        return row, snapshot

    def _open(self, db, key: gate.StreamKey) -> tuple[sqlite3.Row, gate.Snapshot]:
        if type(key) is not gate.StreamKey:
            raise gate.GateError("INVALID_STREAM_KEY")
        key.validate()
        row, snapshot = self._load_stream(db, key.scope.authorization_id)
        if snapshot.key != key:
            raise gate.GateError("STREAM_SCOPE_OR_GENERATION_MISMATCH")
        return row, snapshot

    def _guard(self, db, lease: consume.Lease) -> gate.Snapshot:
        """Lease and fence are checked against the row, in the same transaction."""
        if type(lease) is not consume.Lease:
            raise gate.GateError("LEASE_MISSING")
        row, snapshot = self._open(db, lease.key)
        if not self._holds(row, lease):
            raise gate.GateError("STALE_FENCE_OR_LEASE")
        lease.validate(snapshot.key, row["lease_operation"], self.clock)
        if self.clock.monotonic_ms() < row["lease_acquired"]:
            raise gate.GateError("CLOCK_ROLLBACK_OR_INVALID")
        return snapshot

    def _holds(self, row, lease: consume.Lease) -> bool:
        return ((row["lease_id"], row["lease_operation"], row["lease_expires"], row["fence"], row["lease_epoch"])
                == (lease.lease_id, lease.operation_id, lease.expires_mono_ms, lease.fencing_token, self.epoch))

    @staticmethod
    def _siblings(db, scope: ledger.Scope):
        return db.execute("SELECT authorization_id, generation, fence FROM stream WHERE repository_id=? "
                          "AND pr_number=? AND head_sha=? AND authorization_id<>?",
                          (scope.repository_id, scope.pr_number, scope.head_sha, scope.authorization_id)).fetchall()

    @staticmethod
    def _unresolved(db, authorization_id: str) -> bool:
        return db.execute("SELECT 1 FROM intent WHERE authorization_id=? AND state='PENDING'",
                          (authorization_id,)).fetchone() is not None

    @staticmethod
    def _intent(db, event: ledger.ConsumeEvent):
        return db.execute(
            "SELECT * FROM intent WHERE repository_id=? AND pr_number=? AND authorization_id=? AND generation=? "
            "AND operation_type='CONSUME' AND client_request_id=?",
            (event.scope.repository_id, event.scope.pr_number, event.scope.authorization_id,
             event.generation, event.client_request_id)).fetchone()

    @staticmethod
    def _resolve(db, event: ledger.ConsumeEvent, state: str) -> bool:
        return db.execute("UPDATE intent SET state=? WHERE event_id=? AND event_body=? AND state='PENDING'",
                          (state, event.event_id, _event_text(event))).rowcount == 1

    @staticmethod
    def _evidence(db, event_id: str, record: str, code: str, receipts) -> list:
        rows = [(phase, r.body, r.signature) for phase, r in receipts] or [(None, None, None)]
        db.executemany("INSERT INTO evidence (event_id, record, code, phase, body, signature) "
                       "VALUES (?,?,?,?,?,?)", [(event_id, record, code, *row) for row in rows])
        return [[phase, hashlib.sha256((body or b"") + (sig or b"")).hexdigest()] for phase, body, sig in rows]

    def _admit_epoch(self, db, now: int) -> None:
        """A replaced epoch never returns; a current one never runs backwards.

        This detects misuse of the label. It cannot prove where it came from.
        """
        rows = db.execute("SELECT * FROM clock_epoch ORDER BY ordinal").fetchall()
        if rows and rows[-1]["epoch"] == self.epoch:
            if now < rows[-1]["high_mono"]:
                raise gate.GateError("CLOCK_ROLLBACK_OR_INVALID")
            db.execute("UPDATE clock_epoch SET high_mono=? WHERE epoch=?", (now, self.epoch))
        elif any(row["epoch"] == self.epoch for row in rows):
            raise gate.GateError("CLOCK_EPOCH_RETIRED")
        else:
            db.execute("INSERT INTO clock_epoch VALUES (?,?,?)", (len(rows) + 1, self.epoch, now))

    @staticmethod
    def _owns(lease: consume.Lease, event: object) -> bool:
        """The event belongs to this exact lease: same fence and operation."""
        return (type(event) is ledger.ConsumeEvent and event.scope == lease.key.scope
                and event.generation == lease.key.generation
                and event.lease_fence == lease.fencing_token
                and lease.operation_id == "op-" + event.request_digest)

    @staticmethod
    def _submissions(db, authorization_id: str) -> tuple[submission.Record, ...]:
        rows = db.execute("SELECT * FROM submission_record WHERE authorization_id=? ORDER BY sequence",
                          (authorization_id,)).fetchall()
        records = tuple(submission.record_from(_load(row["body"])) for row in rows)
        submission.verify(records)
        for row, item in zip(rows, records):
            if ((row["sequence"], row["consume_event_id"], row["idempotency_key"], row["submission_digest"],
                 row["state"], row["record_hash"], row["authorization_id"])
                    != (item.sequence, item.binding.consume_event_id, item.binding.idempotency_key,
                        item.submission_digest, item.state, item.record_hash,
                        item.binding.scope.authorization_id)):
                raise gate.GateError("SUBMISSION_REGISTRY_MISMATCH")
        return records

    @staticmethod
    def _insert_submission(db, item: submission.Record) -> list:
        db.execute("INSERT INTO submission_record VALUES (?,?,?,?,?,?,?,?)",
                   (item.binding.scope.authorization_id, item.sequence, item.binding.consume_event_id,
                    item.binding.idempotency_key, item.submission_digest, item.state, item.record_hash,
                    submission.record_text(item)))
        return [item.submission_id, item.sequence, item.record_hash]

    # -- LeasedLedger -------------------------------------------------------

    def provision(self, key: gate.StreamKey) -> None:
        """Register an empty stream. Grants nothing; AUTHORIZE is separate.

        Authorization IDs are store-global. For one target (repository, PR,
        head) generation and fence must exceed every earlier registration.
        """
        if type(key) is not gate.StreamKey:
            raise gate.GateError("INVALID_STREAM_KEY")
        key.validate()
        scope = key.scope
        with self._transaction() as (db, record):
            if db.execute("SELECT 1 FROM stream WHERE authorization_id=?", (scope.authorization_id,)).fetchone():
                raise gate.GateError("AUTHORIZATION_ID_ALREADY_REGISTERED")
            if any(s["generation"] >= key.generation or s["fence"] >= key.fencing_token
                   for s in self._siblings(db, scope)):
                raise gate.GateError("GENERATION_OR_FENCE_NOT_INCREASING")
            text = _dump(asdict(key))
            db.execute("INSERT INTO stream (authorization_id, repository_id, pr_number, head_sha, generation, "
                       "key_json, tip_sequence, tip_digest, state, fence) VALUES (?,?,?,?,?,?,0,?,'ABSENT',?)",
                       (scope.authorization_id, scope.repository_id, scope.pr_number, scope.head_sha,
                        key.generation, text, ledger.GENESIS, key.fencing_token))
            record("PROVISION", text)

    def read(self, key: gate.StreamKey) -> gate.Snapshot:
        with self._view() as db:
            return self._open(db, key)[1]

    def acquire(self, key: gate.StreamKey, operation_id: str, lease_ms: int, *, isolation: str) -> consume.Lease:
        if isolation != consume.SERIALIZABLE:
            raise gate.GateError("ISOLATION_LEVEL_NOT_ALLOWED")
        if (not gate._match(gate._ID, operation_id) or not gate._integer(lease_ms, 1)
                or lease_ms > gate._MAX_POLICY_MS):
            raise gate.GateError("LEASE_REQUEST_INVALID")
        with self._transaction() as (db, record):
            row, _ = self._open(db, key)
            now = self.clock.monotonic_ms()
            if not gate._integer(now):
                raise gate.GateError("TRUSTED_CLOCK_UNAVAILABLE")
            self._admit_epoch(db, now)
            if row["lease_id"] is not None and row["lease_epoch"] == self.epoch:
                if now < row["lease_acquired"]:
                    raise gate.GateError("CLOCK_ROLLBACK_OR_INVALID")
                if now < row["lease_expires"]:
                    raise gate.GateError("STREAM_GATE_BUSY")
            fence = row["fence"] + 1
            lease = consume.Lease(key, "lease-" + uuid.uuid4().hex, operation_id, fence, now + lease_ms)
            lease.validate(key, operation_id, self.clock)
            db.execute("UPDATE stream SET fence=?, lease_id=?, lease_operation=?, lease_expires=?, "
                       "lease_acquired=?, lease_epoch=? WHERE authorization_id=?",
                       (fence, lease.lease_id, operation_id, lease.expires_mono_ms, now, self.epoch,
                        key.scope.authorization_id))
            record("ACQUIRE", [key.scope.authorization_id, lease.fields()])
        return lease

    def read_locked(self, lease: consume.Lease) -> gate.Snapshot:
        with self._view() as db:
            return self._guard(db, lease)

    def unresolved_consume(self, key: gate.StreamKey) -> bool:
        with self._view() as db:
            self._open(db, key)
            return self._unresolved(db, key.scope.authorization_id)

    def unresolved_consume_locked(self, lease: consume.Lease) -> bool:
        with self._view() as db:
            self._guard(db, lease)
            return self._unresolved(db, lease.key.scope.authorization_id)

    def confirm_locked(self, lease: consume.Lease, expected: gate.Snapshot) -> bool:
        with self._view() as db:
            return self._guard(db, lease) == expected

    def begin_consume_intent(self, lease, expected, event, pre_receipt, pre_observation) -> bool:
        with self._transaction() as (db, record):
            current = self._guard(db, lease)
            if (not self._owns(lease, event) or current != expected
                    or type(pre_receipt) is not gate.SignedReceipt
                    or type(pre_observation) is not gate.SignedReceipt
                    or consume.receipt_digest(pre_receipt) != event.pre_receipt_digest
                    or event.pre_checkpoint_id != current.checkpoint()["checkpoint_id"]):
                return False
            consume._plan(current, event)  # must be a legal N+1 append now
            prior = self._intent(db, event)
            if prior is not None:
                # Always refused. The payload binds lease and receipts, so a
                # re-sent request differs there by design; both cases are kept
                # apart and recorded, and neither changes authorization state.
                same = (prior["request_digest"] == event.request_digest,
                        prior["payload_digest"] == event.payload_digest)
                if same != (True, True):
                    kind = "PAYLOAD_ONLY_MISMATCH" if same[0] else "REQUEST_MISMATCH"
                    detail = [str(uuid.uuid4()), prior["event_id"], kind, event.request_digest, event.payload_digest]
                    db.execute("INSERT INTO idempotency_conflict VALUES (?,?,?,?,?)", detail)
                    record("IDEMPOTENCY_CONFLICT", detail)
                return False
            if self._unresolved(db, event.scope.authorization_id):
                return False
            text = _event_text(event)
            db.execute("INSERT INTO intent VALUES (?,?,?,?,'CONSUME',?,?,?,?,?,'PENDING')",
                       (event.scope.repository_id, event.scope.pr_number, event.scope.authorization_id,
                        event.generation, event.client_request_id, event.request_digest,
                        event.payload_digest, event.event_id, text))
            receipts = self._evidence(db, event.event_id, "INTENT", "PRE_EVIDENCE",
                                      (("PRE_PUBLISH", pre_receipt), ("PRE_OBSERVATION", pre_observation)))
            record("INTENT", [text, receipts])
            return True

    def prove_and_abort_uncommitted_intent(self, lease, expected, event) -> bool:
        """Definitive abort by the SAME live lease that wrote the intent.

        Not a recovery path: after lease loss or timeout the intent stays
        PENDING. Proof of no commit is the write lock, a witnessed store, the
        unchanged tip and the absent event, all in this one transaction.
        """
        with self._transaction() as (db, record):
            if (self._guard(db, lease) != expected or not self._owns(lease, event)
                    or db.execute("SELECT 1 FROM event WHERE event_id=?", (event.event_id,)).fetchone()):
                return False
            if not self._resolve(db, event, "DEFINITIVELY_ABORTED"):
                return False
            record("INTENT_ABORT", event.event_id)
            return True

    def compare_and_swap_locked(self, lease, expected, proposed, *, isolation: str) -> bool:
        """False only when this transaction proved that nothing was written."""
        if isolation != consume.SERIALIZABLE:
            return False
        with self._transaction() as (db, record):
            current = self._guard(db, lease)
            if (current != expected or type(proposed) is not gate.Snapshot or proposed.key != current.key
                    or proposed.entries[:-1] != current.entries
                    or len(proposed.entries) != len(current.entries) + 1
                    or proposed.event_watermark != current.event_watermark + 1):
                return False
            state = consume._state(proposed)
            entry = proposed.entries[-1]
            event, scope = entry.command, current.key.scope
            if (type(event) is ledger.ConsumeEvent and not self._owns(lease, event)
                    or type(event) in (ledger.RecoveryEvent, ledger.OutcomeEvent)
                    and event.lease_fence != lease.fencing_token):
                return False
            if type(event) is ledger.Command and event.kind == "AUTHORIZE":
                for sibling in self._siblings(db, scope):
                    _, other = self._load_stream(db, sibling["authorization_id"])
                    if (sibling["generation"] > current.key.generation
                            or consume._state(other) not in _CLOSED_FOR_REPLACEMENT):
                        return False
                    # A request may still be under way, whatever the owner closed.
                    sent = self._submissions(db, sibling["authorization_id"])
                    if sent and sent[-1].state in submission.OPEN_STATES:
                        return False
            if db.execute("SELECT 1 FROM event WHERE event_id=?", (event.event_id,)).fetchone():
                return False
            if type(event) is ledger.ConsumeEvent:
                if event.pre_checkpoint_id != current.checkpoint()["checkpoint_id"]:
                    return False
                if not self._resolve(db, event, "COMMITTED"):
                    return False
            if type(event) is ledger.OutcomeEvent:
                # No outcome without a recorded attempt; both change together.
                sent = self._submissions(db, scope.authorization_id)
                if (not sent or sent[-1].state not in submission.OPEN_STATES
                        or sent[-1].submission_digest != event.submission_digest):
                    return False
                record("SUBMISSION", self._insert_submission(db, submission.next_record(
                    sent, sent[0].binding, submission.RECONCILED, fence=lease.fencing_token,
                    evidence=event.observation_digest, outcome=event.kind,
                    created_ms=max(sent[-1].created_ms, self.clock.wall_ms()))))
            text = _event_text(event)
            db.execute("INSERT INTO event VALUES (?,?,?,?,?,?)",
                       (scope.authorization_id, entry.sequence, event.event_id,
                        entry.previous_digest, entry.digest, text))
            db.execute("UPDATE stream SET tip_sequence=?, tip_digest=?, state=? WHERE authorization_id=?",
                       (entry.sequence, entry.digest, state, scope.authorization_id))
            record("APPEND", [scope.authorization_id, entry.sequence, entry.digest])
            return True

    def record_completion_locked(self, lease, expected, event, post_receipt, post_readback,
                                 final_observation) -> bool:
        receipts = (("POST_PUBLISH", post_receipt), ("POST_READ", post_readback),
                    ("FINAL_OBSERVATION", final_observation))
        with self._transaction() as (db, record):
            current = self._guard(db, lease)
            row = self._intent(db, event) if type(event) is ledger.ConsumeEvent else None
            if (current != expected or row is None or row["state"] != "COMMITTED"
                    or row["event_body"] != _event_text(event)
                    or any(type(r) is not gate.SignedReceipt for _, r in receipts)
                    or db.execute("SELECT 1 FROM evidence WHERE event_id=? AND record='COMPLETION'",
                                  (event.event_id,)).fetchone()):
                return False
            record("COMPLETION", [event.event_id, self._evidence(
                db, event.event_id, "COMPLETION", "POST_EVIDENCE", receipts)])
            return True

    def record_incident_locked(self, lease, event, code: str, receipts) -> bool:
        with self._transaction() as (db, record):
            self._guard(db, lease)
            row = self._intent(db, event) if type(event) is ledger.ConsumeEvent else None
            if row is None or row["event_body"] != _event_text(event) or not gate._match(gate._ID, code):
                return False
            record("INCIDENT", [event.event_id, code,
                                self._evidence(db, event.event_id, "INCIDENT", code, receipts)])
            return True

    def submission_records(self, key: gate.StreamKey) -> tuple[submission.Record, ...]:
        with self._view() as db:
            self._open(db, key)
            return self._submissions(db, key.scope.authorization_id)

    def submission_records_locked(self, lease: consume.Lease) -> tuple[submission.Record, ...]:
        with self._view() as db:
            self._guard(db, lease)
            return self._submissions(db, lease.key.scope.authorization_id)

    def append_submission_locked(self, lease, expected, item) -> bool:
        """False only when this transaction proved that nothing was written."""
        with self._transaction() as (db, record):
            current = self._guard(db, lease)
            records = self._submissions(db, lease.key.scope.authorization_id)
            consumed, state = consume._consume(current), consume._state(current)
            if (type(item) is not submission.Record or records != expected or consumed is None
                    or item.state == submission.RECONCILED or item.lease_fence != lease.fencing_token):
                return False
            submission.verify((*records, item))
            b = item.binding
            if ((b.scope, b.generation, b.consume_event_id, b.request_digest)
                    != (current.key.scope, current.key.generation, consumed.event_id, consumed.request_digest)):
                return False
            if item.state in (submission.PREPARED, submission.INTENT):
                # Only a consume whose post-anchor evidence is complete counts.
                if (state != "CONSUMED" or consume._pending_cancel(current)
                        or db.execute("SELECT 1 FROM evidence WHERE event_id=? AND record='COMPLETION'",
                                      (consumed.event_id,)).fetchone() is None):
                    return False
            elif state not in ("CONSUMED", "QUARANTINED"):
                return False
            if not records and db.execute("SELECT 1 FROM submission_record WHERE idempotency_key=?",
                                          (b.idempotency_key,)).fetchone():
                return False
            record("SUBMISSION", self._insert_submission(db, item))
            return True

    @staticmethod
    def _recoveries(db, decision: recovery.RecoveryDecision) -> tuple[recovery.RecoveryRecord, ...]:
        decision.validate()
        text = _dump(asdict(decision))
        rows = db.execute("SELECT * FROM anchor_recovery WHERE decision_id=? ORDER BY sequence",
                          (decision.decision_id,)).fetchall()
        if any(row["decision"] != text or row["sequence"] != n for n, row in enumerate(rows, 1)):
            raise gate.GateError("RECOVERY_DECISION_ID_CONFLICT")
        return tuple(recovery.RecoveryRecord(row["sequence"], row["kind"], row["checkpoint_id"],
                                             gate.SignedReceipt(row["body"], row["signature"])) for row in rows)

    def recovery_records_locked(self, lease, decision) -> tuple[recovery.RecoveryRecord, ...]:
        with self._view() as db:
            self._guard(db, lease)
            return self._recoveries(db, decision)

    def append_recovery_locked(self, lease, decision, expected, item) -> bool:
        """False only when this transaction proved that nothing was written."""
        with self._transaction() as (db, record):
            current = self._guard(db, lease)
            records = self._recoveries(db, decision)
            if (type(item) is not recovery.RecoveryRecord or type(item.receipt) is not gate.SignedReceipt
                    or records != expected or decision.key != lease.key
                    or current.checkpoint()["checkpoint_id"] != decision.ledger_checkpoint_id
                    or item.sequence != len(records) + 1
                    or (item.kind == recovery.START) != (not records)
                    or records and records[-1].kind == recovery.DONE):
                return False
            db.execute("INSERT INTO anchor_recovery VALUES (?,?,?,?,?,?,?,?)",
                       (decision.decision_id, item.sequence, decision.key.scope.authorization_id,
                        _dump(asdict(decision)), item.kind, item.checkpoint_id,
                        item.receipt.body, item.receipt.signature))
            record("ANCHOR_RECOVERY", [decision.decision_id, item.sequence, item.kind, item.checkpoint_id])
            return True

    def release(self, lease: consume.Lease) -> None:
        """Drop the lease, keep the fence. Allowed after expiry if unreplaced."""
        if type(lease) is not consume.Lease:
            raise gate.GateError("LEASE_MISSING")
        with self._transaction() as (db, record):
            row, _ = self._open(db, lease.key)
            if not self._holds(row, lease):
                raise gate.GateError("STALE_FENCE_OR_LEASE")
            db.execute("UPDATE stream SET lease_id=NULL, lease_operation=NULL, lease_expires=NULL, "
                       "lease_acquired=NULL, lease_epoch=NULL WHERE authorization_id=?",
                       (lease.key.scope.authorization_id,))
            record("RELEASE", [lease.key.scope.authorization_id, lease.lease_id])
