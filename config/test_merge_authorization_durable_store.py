"""Durable store candidate: synthetic files in a temporary directory only.

The existing one-use CONSUME and recovery scenarios are re-run unchanged on
top of the file-backed store; the remaining tests cover what memory cannot:
process death, restore of an older copy, forks and lost acknowledgements.
"""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier, Lock, Thread
import unittest
from unittest import mock

from config import test_merge_authorization_consume as base
from config.test_merge_authorization_anchor_gate import KEY, SCOPE, Clock, command
from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_durable_store as durable
from scripts import merge_authorization_ledger_model as ledger

EPOCH = "boot-0001"
ROOT = Path(__file__).resolve().parents[1]


class Witness:
    """Synthetic two-phase double. No independence or authentication claim."""
    def __init__(self, path=None):
        self.path, self.lock = path, Lock()
        self.value = durable.WitnessState((0, ledger.GENESIS))
        if path and path.exists():
            self.value = durable.WitnessState(*(tuple(v) if v else None for v in json.loads(path.read_text())))

    def head(self):
        with self.lock:
            return self.value

    def _set(self, confirmed, prepared):
        if self.path:
            fresh = self.path.with_suffix(".new")
            fresh.write_text(json.dumps([confirmed, prepared]))
            os.replace(fresh, self.path)
        self.value = durable.WitnessState(confirmed, prepared)
        return True

    def prepare(self, confirmed, new):
        with self.lock:
            return (self.value.confirmed == confirmed and new[0] == confirmed[0] + 1
                    and self._set(confirmed, new))

    def confirm(self, new):
        with self.lock:
            return self.value.confirmed == new or (self.value.prepared == new and self._set(new, None))


class ObservableStore(durable.DurableStore):
    """Adds the read-only views that the shared fixture inspects."""
    def _query(self, sql, *args):
        db = self._connect()
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()

    @property
    def value(self):
        return self.read(KEY)

    @property
    def active(self):
        row = self._query("SELECT * FROM stream WHERE authorization_id=?", SCOPE.authorization_id)[0]
        return None if row["lease_id"] is None else consume.Lease(
            KEY, row["lease_id"], row["lease_operation"], row["fence"], row["lease_expires"])

    @property
    def writes(self):
        return self._query("SELECT count(*) FROM event")[0][0]

    @property
    def journal(self):
        result = {}
        for row in self._query("SELECT * FROM intent"):
            item = {"state": row["state"], "event": durable._event(row["event_body"])}
            groups = {}
            for e in self._query("SELECT * FROM evidence WHERE event_id=? ORDER BY id", row["event_id"]):
                if e["phase"]:
                    groups.setdefault((e["record"], e["code"]), []).append(
                        (e["phase"], gate.SignedReceipt(e["body"], e["signature"])))
            for (record, code), receipts in groups.items():
                if record == "INTENT":
                    item["pre_receipt"] = dict(receipts)["PRE_PUBLISH"]
                elif record == "COMPLETION":
                    item["completion"] = tuple(r for _, r in receipts)
                else:
                    item.setdefault("incidents", []).append((code, tuple(receipts)))
            result[row["client_request_id"]] = item
        return result


class DurableFixture:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "ledger.db"
        self.witness = Witness()

        def build(clock):
            durable.DurableStore.initialize(self.path, self.witness)
            store = ObservableStore(self.path, clock, self.witness, clock_epoch=EPOCH)
            store.provision(KEY)
            return store
        with mock.patch.object(base, "LeasedMemory", build):
            super().setUp()

    def reopen(self, *, witness=None, epoch=EPOCH, clock=None):
        return ObservableStore(self.path, clock or self.clock, witness or self.witness, clock_epoch=epoch)

    def lease(self, operation="operation-1", ms=400, store=None, key=KEY):
        return (store or self.store).acquire(key, operation, ms, isolation=consume.SERIALIZABLE)

    def refused(self, code, call, *args, **kw):
        with self.assertRaises(gate.GateError) as caught:
            call(*args, **kw)
        self.assertEqual(str(caught.exception), code)


class DurableConsumeConformanceTests(DurableFixture, base.ConsumeTests):
    """Every existing ConsumeTests case, unchanged, on the durable store."""


class DurableRecoveryConformanceTests(DurableFixture, base.RecoveryTests):
    """Every existing RecoveryTests case, unchanged, on the durable store."""


class PersistenceTests(DurableFixture, base.Fixture):
    def test_reopened_store_keeps_state_fence_and_evidence(self):
        self.run_consume()
        before, fence, journal = self.store.value, self.lease().fencing_token, self.store.journal
        self.store = self.reopen()
        self.assertEqual(self.store.value, before)
        self.assertEqual(self.store.journal, journal)
        self.clock.mono += 400
        self.assertGreater(self.lease().fencing_token, fence)
        self.store.release(self.store.active)
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")

    def test_missing_or_foreign_file_is_never_replaced_by_an_empty_ledger(self):
        self.refused("STORE_ALREADY_EXISTS", durable.DurableStore.initialize, self.path, Witness())
        self.path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            self.store.read(KEY)
        self.assertFalse(self.path.exists())
        self.refused("STORE_ROLLBACK_DETECTED", durable.DurableStore.initialize, self.path, self.witness)
        sqlite3.connect(self.path).close()
        self.refused("STORE_SCHEMA_UNKNOWN", self.store.read, KEY)

    def test_history_cannot_be_updated_or_deleted_and_fence_cannot_drop(self):
        self.run_consume()
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        for sql in ("UPDATE event SET body='x'", "DELETE FROM event", "DELETE FROM evidence",
                    "UPDATE evidence SET code='x'", "DELETE FROM revision_log", "DELETE FROM intent",
                    "UPDATE intent SET state='PENDING'", "UPDATE intent SET state='DEFINITIVELY_ABORTED'",
                    "UPDATE stream SET fence=1", "UPDATE stream SET tip_sequence=0",
                    "UPDATE stream SET generation=2", "DELETE FROM stream"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                db.execute(sql)

    def test_altered_event_or_registry_is_refused_on_read(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(db.close)
        db.execute("UPDATE stream SET state='REVOKED'")
        self.refused("STORE_STATE_MISMATCH", self.store.read, KEY)
        with mock.patch.object(self.store, "_synchronize"):  # second, independent layer
            self.refused("STREAM_REGISTRY_MISMATCH", self.store.read, KEY)
        db.execute("UPDATE stream SET state='ACTIVE'")
        self.store.read(KEY)
        db.execute("DROP TRIGGER event_no_update")  # a file owner can do this
        db.execute("UPDATE event SET body=replace(body, 'event-1', 'event-9')")
        self.refused("STORE_STATE_MISMATCH", self.store.read, KEY)
        with mock.patch.object(self.store, "_synchronize"), self.assertRaises(ledger.LedgerError):
            self.store.read(KEY)

    def test_same_request_id_with_other_payload_is_recorded_as_conflict(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=False):
            self.run_consume()
        before = self.store.value
        self.observer.request = changed = replace(self.request, merge_method="merge")
        result = self.run_consume(changed)
        self.assertEqual(result.code, "CONSUME_INTENT_UNCONFIRMED_NO_REPLAY")
        rows = self.store._query("SELECT * FROM idempotency_conflict")
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0]["conflict_id"], self.request.client_request_id)
        self.assertEqual(self.store.value, before)

    def test_non_serializable_request_leaves_no_trace(self):
        head = self.witness.head()
        self.refused("ISOLATION_LEVEL_NOT_ALLOWED", self.store.acquire, KEY, "operation-1", 100,
                     isolation="READ COMMITTED")
        self.assertEqual(self.witness.head(), head)

    def test_busy_file_is_a_proven_refusal(self):
        store = ObservableStore(self.path, self.clock, self.witness, clock_epoch=EPOCH, busy_ms=1)
        db = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(db.close)
        db.execute("BEGIN IMMEDIATE")
        self.refused("STORE_BUSY_NO_COMMIT", self.lease, store=store)
        db.execute("ROLLBACK")
        self.lease(store=store)


class StateCommitmentTests(DurableFixture, base.Fixture):
    """DS-01: an edit that leaves the ledger tip and the witness unchanged."""
    def setUp(self):
        super().setUp()
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            self.run_consume()  # ends with one PENDING intent
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(self.db.close)
        for (name,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
            self.db.execute(f"DROP TRIGGER {name}")  # assume the worst file owner

    def test_removing_the_blocking_intent_is_refused_and_nothing_is_consumed(self):
        self.db.execute("UPDATE intent SET state='DEFINITIVELY_ABORTED'")
        self.refused("STORE_STATE_MISMATCH", self.store.unresolved_consume, KEY)
        other = replace(self.request, client_request_id="request-002")
        self.observer.request = other
        self.assertEqual(self.run_consume(other).code, "PRECONSUME_DENIED_NO_COMMIT")

    def test_every_material_table_is_covered(self):
        for sql in ("UPDATE stream SET fence=fence+1", "UPDATE stream SET lease_id='lease-x'",
                    "DELETE FROM evidence", "UPDATE evidence SET signature=x'00'",
                    "UPDATE evidence SET body=CAST(body AS TEXT)",
                    "UPDATE intent SET request_digest='x'", "DELETE FROM event",
                    "UPDATE clock_epoch SET high_mono=0", "UPDATE clock_epoch SET epoch='boot-x'",
                    "INSERT INTO idempotency_conflict SELECT 'x', event_id, 'REQUEST_MISMATCH', 'a', 'b' FROM intent"):
            with self.subTest(sql):
                self.db.execute("BEGIN")
                self.db.execute(sql)
                with self.assertRaises(gate.GateError) as caught:
                    self.store._local(self.db_rows())
                self.assertEqual(str(caught.exception), "STORE_STATE_MISMATCH")
                self.db.execute("ROLLBACK")
        self.store.read(KEY)

    def db_rows(self):
        self.db.row_factory = sqlite3.Row
        return self.db

    def test_unlisted_table_is_refused(self):
        self.db.execute("CREATE TABLE extra (x)")
        self.refused("STORE_SCHEMA_UNKNOWN", self.store.read, KEY)

    def forge(self, append):
        """A file writer who also recomputes every hash, but has no witness."""
        db = self.db_rows()
        db.execute("UPDATE intent SET state='DEFINITIVELY_ABORTED'")
        last = db.execute("SELECT * FROM revision_log ORDER BY revision DESC LIMIT 2").fetchall()
        revision, previous = (last[0]["revision"] + 1, last[0]) if append else (last[0]["revision"], last[1])
        state = self.store._state_digest(db)
        digest = self.store._revision_digest(revision, previous["digest"], "FORGED", "0" * 64, state)
        db.execute("INSERT OR REPLACE INTO revision_log VALUES (?,?,?,?,?)",
                   (revision, digest, "0" * 64, state, "FORGED"))

    def test_consistent_rewrite_of_the_last_revision_is_a_fork(self):
        self.forge(append=False)
        self.refused("STORE_FORK_DETECTED", self.store.read, KEY)

    def test_forged_next_revision_is_never_laundered_into_the_witness(self):
        self.forge(append=True)
        before = self.witness.head()
        for call in (lambda: self.store.read(KEY), self.store.reconcile_witness, self.lease):
            self.refused("STORE_UNANNOUNCED_COMMIT", call)
        self.assertEqual(self.witness.head(), before)

    def test_edited_history_is_refused(self):
        self.db.execute("UPDATE revision_log SET operation='X' WHERE revision=1")
        self.refused("STORE_REVISION_CHAIN_INVALID", self.store.read, KEY)
        self.db.execute("DELETE FROM revision_log")
        self.refused("STORE_STATE_MISMATCH", self.store.read, KEY)


class AbortAuthorityTests(DurableFixture, base.Fixture):
    """DS-02: definitive abort is not a recovery path."""
    def pending(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            self.assertEqual(self.run_consume().code, "COMMIT_UNCERTAIN_RECONCILE_NO_REPLAY")
        return self.store.journal[self.request.client_request_id]["event"]

    def abort(self, lease, event):
        return self.store.prove_and_abort_uncommitted_intent(lease, self.store.value, event)

    def test_later_lease_cannot_abort_even_with_the_same_operation(self):
        event = self.pending()
        for operation in ("operation-other", "op-" + event.request_digest):
            lease = self.lease(operation)
            self.assertFalse(self.abort(lease, event))
            self.assertFalse(self.abort(lease, replace(event, lease_fence=lease.fencing_token)))
            self.store.release(lease)
        self.assertTrue(self.store.unresolved_consume(KEY))

    def test_later_lease_cannot_append_the_consume_of_an_earlier_one(self):
        event = self.pending()  # its own PENDING intent still matches exactly
        lease, old = self.lease("op-" + event.request_digest), self.store.value
        self.assertFalse(self.store.compare_and_swap_locked(
            lease, old, consume._plan(old, event), isolation=consume.SERIALIZABLE))
        self.assertEqual(self.state(), "ACTIVE")

    def test_time_alone_never_clears_the_blocker(self):
        event = self.pending()
        self.clock.mono += 10**9
        self.clock.wall += 10**9
        self.assertFalse(self.abort(self.lease(), event))
        self.assertTrue(self.store.unresolved_consume(KEY))

    def test_right_fence_with_another_operation_cannot_abort_or_consume(self):
        event = self.pending()
        lease = self.lease("operation-other")
        forged = replace(event, lease_fence=lease.fencing_token)
        self.assertFalse(self.store._owns(lease, forged))
        self.assertFalse(self.store.compare_and_swap_locked(
            lease, self.store.value, consume._plan(self.store.value, forged), isolation=consume.SERIALIZABLE))

    def test_committed_consume_cannot_be_aborted_after_a_lost_answer(self):
        original, results = self.store.compare_and_swap_locked, []

        def lost(lease, old, new, **kw):
            original(lease, old, new, **kw)
            event = new.entries[-1].command
            for tip in (old, new):
                results.append(self.store.prove_and_abort_uncommitted_intent(lease, tip, event))
            raise TimeoutError
        with mock.patch.object(self.store, "compare_and_swap_locked", side_effect=lost):
            self.run_consume()
        self.assertEqual(results[:2], [False, False])
        self.assertEqual(self.state(), "QUARANTINED")
        self.assertEqual(self.store.journal[self.request.client_request_id]["state"], "COMMITTED")


class ReadPurityTests(DurableFixture, base.Fixture):
    """DS-03: reading changes neither the file nor the witness."""
    def reads(self, lease):
        return (lambda: self.store.read(KEY), lambda: self.store.unresolved_consume(KEY),
                lambda: self.store.read_locked(lease), lambda: self.store.unresolved_consume_locked(lease),
                lambda: self.store.confirm_locked(lease, gate.Snapshot(KEY, (), 0)))

    def test_reads_and_inspection_change_nothing(self):
        lease = self.lease()
        content, witness = self.path.read_bytes(), self.witness.head()
        with mock.patch.object(self.witness, "prepare") as prepare, \
                mock.patch.object(self.witness, "confirm") as confirm:
            for call in self.reads(lease):
                call()
            consume.inspect_recovery(self.store, self.anchor, KEY, self.policy, self.clock)
        prepare.assert_not_called()
        confirm.assert_not_called()
        self.assertEqual((self.path.read_bytes(), self.witness.head()), (content, witness))

    def test_lagging_witness_is_reported_not_repaired_by_reads(self):
        lease = self.lease()
        with mock.patch.object(self.witness, "confirm", return_value=False):
            self.refused("STORE_WITNESS_UNCONFIRMED", self.store.release, lease)
        before = self.witness.head()
        for call in self.reads(lease):
            self.refused("STORE_RECONCILIATION_REQUIRED", call)
        report = consume.inspect_recovery(self.store, self.anchor, KEY, self.policy, self.clock)
        self.assertEqual(report.code, "OWNER_RECONCILIATION_REQUIRED_NO_REPLAY")
        self.assertEqual(self.witness.head(), before)
        self.store.reconcile_witness()
        self.store.read(KEY)

    def test_reconcile_keeps_a_pending_intent_pending(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            self.run_consume()
        self.store.reconcile_witness()
        self.assertTrue(self.store.unresolved_consume(KEY))

    def test_read_connection_cannot_write(self):
        with self.assertRaises(gate.GateError), self.store._reading() as db:
            db.execute("UPDATE stream SET fence=fence+1")


class WitnessAnswerTests(DurableFixture, base.Fixture):
    """DS-04: missing, malformed or refusing witnesses always deny."""
    def test_unreachable_or_malformed_witness_denies(self):
        good, w = self.witness.head(), durable.WitnessState
        bad = (None, (0, ledger.GENESIS), w(None), w((True, "a" * 64)), w((-1, "a" * 64)), w((1, "x")),
               w((0, "a" * 64)), w([*good.confirmed]), w(good.confirmed, (good.confirmed[0] + 2, "a" * 64)),
               w(good.confirmed, good.confirmed))
        for value in bad:
            with self.subTest(value), mock.patch.object(self.witness, "head", return_value=value):
                self.refused("STORE_WITNESS_MALFORMED", self.store.read, KEY)
                self.refused("STORE_WITNESS_MALFORMED", self.lease)
        with mock.patch.object(self.witness, "head", side_effect=OSError):
            self.refused("STORE_WITNESS_UNAVAILABLE", self.store.read, KEY)
            self.refused("STORE_WITNESS_UNAVAILABLE", durable.DurableStore.initialize,
                         self.folder / "new.db", self.witness)

    def test_refused_announcement_commits_nothing(self):
        content = self.path.read_bytes()
        for answer in ({"return_value": False}, {"return_value": 1}, {"side_effect": OSError}):
            with mock.patch.object(self.witness, "prepare", **answer):
                self.refused("STORE_WITNESS_REFUSED_NO_COMMIT", self.lease)
        self.assertEqual(self.path.read_bytes(), content)
        self.lease()

    def test_two_stores_cannot_share_one_witness(self):
        copy = self.folder / "copy.db"
        shutil.copy(self.path, copy)
        other = ObservableStore(copy, self.clock, self.witness, clock_epoch=EPOCH)
        self.lease()
        self.refused("STORE_ROLLBACK_DETECTED", self.lease, store=other)

    def test_abandoned_announcement_is_replaced(self):
        head = self.witness.head().confirmed
        self.assertTrue(self.witness.prepare(head, (head[0] + 1, "e" * 64)))
        self.store.read(KEY)
        self.lease()
        self.assertEqual(self.witness.head().confirmed[0], head[0] + 1)


class ConflictMatrixTests(DurableFixture, base.Fixture):
    """DS-05: request, payload, scope and generation, matching or not."""
    def test_matrix(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=False):
            self.run_consume()  # one resolved intent for request-001
        first = self.store.journal[self.request.client_request_id]
        old, other = first["event"], "9" * 64
        cases = ((old.request_digest, old.payload_digest, None),
                 (old.request_digest, other, "PAYLOAD_ONLY_MISMATCH"),
                 (other, old.payload_digest, "REQUEST_MISMATCH"), (other, other, "REQUEST_MISMATCH"))
        for number, (request, payload, kind) in enumerate(cases):
            with self.subTest(kind=kind, number=number):
                before = self.store._query("SELECT kind FROM idempotency_conflict")
                lease = self.lease("op-" + request)
                event = replace(old, event_id=f"consume-again-{number}", request_digest=request,
                                payload_digest=payload, lease_fence=lease.fencing_token)
                self.assertFalse(self.store.begin_consume_intent(
                    lease, self.store.value, event, first["pre_receipt"], first["pre_receipt"]))
                self.store.release(lease)
                after = self.store._query("SELECT kind FROM idempotency_conflict")
                self.assertEqual(len(after) - len(before), 0 if kind is None else 1)
                if kind:
                    self.assertEqual(sum(r["kind"] == kind for r in after),
                                     sum(r["kind"] == kind for r in before) + 1)
        for change in ({"generation": 2}, {"scope": replace(SCOPE, base_sha="d" * 40), "evaluator_sha": "d" * 40}):
            lease = self.lease("op-" + old.request_digest)
            event = replace(old, event_id="consume-scope", lease_fence=lease.fencing_token, **change)
            self.assertFalse(self.store.begin_consume_intent(
                lease, self.store.value, event, first["pre_receipt"], first["pre_receipt"]))
            self.store.release(lease)
        self.assertEqual(self.state(), "ACTIVE")
        self.assertEqual(len(self.store.journal), 1)


class ClockEpochTests(DurableFixture, base.Fixture):
    """DS-06: detects a misused label; proves nothing about its origin."""
    def test_replaced_epoch_never_returns(self):
        rebooted = self.reopen(epoch="boot-0002")
        rebooted.release(self.lease(store=rebooted))
        self.refused("CLOCK_EPOCH_RETIRED", self.lease)

    def test_reused_epoch_with_a_smaller_clock_is_refused_without_any_lease(self):
        self.clock.mono = 5000
        self.store.release(self.lease())
        self.clock.mono = 4999
        self.refused("CLOCK_ROLLBACK_OR_INVALID", self.lease)


class StoreContractTests(DurableFixture, base.Fixture):
    """Call the store directly: it must not rely on a well-behaved caller."""
    def setUp(self):
        super().setUp()
        self.calls = {}
        for name in ("begin_consume_intent", "compare_and_swap_locked", "record_completion_locked"):
            self.capture(name)
        # Learn one valid call sequence on a copy, then replay it by hand.
        copy, seen = self.folder / "rehearsal.db", self.witness.value
        shutil.copy(self.path, copy)
        self.store.path, real = copy, self.store.path
        checkpoint, writes = self.anchor.value, self.anchor.writes
        self.assertEqual(self.run_consume().code, "REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION")
        self.store.path, self.witness.value = real, seen
        self.anchor.value, self.anchor.writes = checkpoint, writes
        for name in self.calls:
            delattr(self.store, name)
        _, self.old, event, self.receipt, self.observation = self.calls["begin_consume_intent"]
        self.held = self.lease("op-" + event.request_digest)
        self.event = replace(event, lease_fence=self.held.fencing_token)
        self.new = consume._plan(self.old, self.event)

    def capture(self, name):
        original = getattr(self.store, name)

        def run(*args, **kw):
            self.calls[name] = args
            return original(*args, **kw)
        setattr(self.store, name, run)

    def begin(self, event=None, expected=None, receipt=None):
        return self.store.begin_consume_intent(self.held, expected or self.old, event or self.event,
                                               receipt or self.receipt, self.observation)

    def swap(self, old=None, new=None):
        return self.store.compare_and_swap_locked(self.held, old or self.old, new or self.new,
                                                  isolation=consume.SERIALIZABLE)

    def complete(self, expected=None):
        return self.store.record_completion_locked(self.held, expected or self.new, self.event,
                                                   *self.calls["record_completion_locked"][3:])

    def test_consume_without_its_own_pending_intent_is_refused(self):
        self.assertFalse(self.swap())
        other = replace(self.event, event_id="consume-other", client_request_id="request-other")
        self.assertTrue(self.begin(other))
        self.assertFalse(self.swap())
        self.assertEqual(self.state(), "ACTIVE")

    def test_second_pending_intent_is_refused_even_with_a_new_request_id(self):
        self.assertTrue(self.begin())
        self.assertFalse(self.begin(replace(self.event, event_id="consume-2", client_request_id="request-2")))
        self.assertEqual(len(self.store.journal), 1)

    def test_intent_binds_receipt_fence_and_exact_tip(self):
        empty = gate.Snapshot(KEY, (), 0)
        self.assertFalse(self.begin(receipt=self.observation))
        self.assertFalse(self.begin(replace(self.event, lease_fence=self.held.fencing_token + 1)))
        self.assertFalse(self.begin(expected=empty))
        self.assertEqual(self.store.journal, {})

    def test_append_binds_fence_and_exact_tip(self):
        wrong = replace(self.event, lease_fence=self.held.fencing_token + 1)
        self.assertTrue(self.begin())
        self.assertFalse(self.swap(new=consume._plan(self.old, wrong)))
        self.assertFalse(self.swap(old=gate.Snapshot(KEY, (), 0)))
        self.assertTrue(self.swap())
        q = ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, self.held.fencing_token + 1,
                                 self.event.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED")
        self.assertFalse(self.swap(self.new, consume._plan(self.new, q)))
        self.assertEqual(self.state(), "CONSUMED")

    def test_abort_needs_exact_tip_and_is_final(self):
        self.assertTrue(self.begin())
        abort = self.store.prove_and_abort_uncommitted_intent
        self.assertFalse(abort(self.held, self.new, self.event))
        self.assertTrue(abort(self.held, self.old, self.event))
        self.assertFalse(abort(self.held, self.old, self.event))
        self.assertFalse(self.swap())

    def test_completion_needs_the_committed_consume_and_is_recorded_once(self):
        self.assertTrue(self.begin())
        self.assertFalse(self.complete(self.old))
        self.assertTrue(self.swap())
        self.assertFalse(self.complete(self.old))
        self.assertTrue(self.complete())
        self.assertFalse(self.complete())


class LeaseTests(DurableFixture, base.Fixture):
    def test_live_lease_excludes_others_and_expiry_raises_fence(self):
        old = self.lease(ms=10)
        self.refused("STREAM_GATE_BUSY", self.lease, "operation-2")
        self.clock.mono += 10
        new = self.lease("operation-2")
        self.assertEqual(new.fencing_token, old.fencing_token + 1)
        for call in (self.store.read_locked, self.store.unresolved_consume_locked, self.store.release):
            self.refused("STALE_FENCE_OR_LEASE", call, old)

    def test_forged_lease_fields_are_refused(self):
        lease = self.lease()
        for change in ({"expires_mono_ms": lease.expires_mono_ms + 1}, {"operation_id": "operation-2"},
                       {"fencing_token": lease.fencing_token + 1}, {"lease_id": "lease-other"}):
            self.refused("STALE_FENCE_OR_LEASE", self.store.read_locked, replace(lease, **change))

    def test_clock_going_backwards_is_refused(self):
        lease = self.lease()
        self.clock.mono -= 1
        self.refused("CLOCK_ROLLBACK_OR_INVALID", self.store.read_locked, lease)
        self.refused("CLOCK_ROLLBACK_OR_INVALID", self.lease, "operation-2")

    def test_lease_from_before_a_reboot_is_outranked_not_trusted(self):
        self.clock.mono = 10**9
        old = self.lease()
        rebooted = Clock()  # small monotonic values again
        store = self.reopen(epoch="boot-0002", clock=rebooted)
        self.refused("STALE_FENCE_OR_LEASE", store.read_locked, old)
        new = self.lease("operation-2", store=store)
        self.assertGreater(new.fencing_token, old.fencing_token)
        self.refused("STALE_FENCE_OR_LEASE", self.store.read_locked, old)


class RollbackTests(DurableFixture, base.Fixture):
    def copy(self, name="old.db"):
        shutil.copy(self.path, self.folder / name)
        return self.folder / name

    def test_restoring_the_store_before_a_consume_is_refused(self):
        old = self.copy()
        self.run_consume()
        shutil.copy(old, self.path)
        self.refused("STORE_ROLLBACK_DETECTED", self.store.read, KEY)
        self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")

    def test_losing_only_a_pending_intent_is_refused(self):
        # The ledger tip is identical in both copies, so an exact-tip anchor
        # alone cannot notice that the blocking intent disappeared.
        original, copies = self.store.begin_consume_intent, []

        def snapshot_first(*args):
            copies.append((self.copy(), self.store.value))
            return original(*args)
        with mock.patch.object(self.store, "begin_consume_intent", side_effect=snapshot_first), \
                mock.patch.object(self.store, "compare_and_swap_locked", return_value=None), \
                mock.patch.object(self.store, "release"):
            self.run_consume()
        self.assertEqual(self.store.value, copies[0][1])
        self.assertTrue(self.store.unresolved_consume(KEY))
        shutil.copy(copies[0][0], self.path)
        self.refused("STORE_ROLLBACK_DETECTED", self.store.unresolved_consume, KEY)

    def test_fence_is_not_reissued_after_restore(self):
        old = self.copy()
        self.store.release(self.lease())
        shutil.copy(old, self.path)
        self.refused("STORE_ROLLBACK_DETECTED", self.lease)

    def test_two_copies_that_diverge_are_a_fork(self):
        fork = self.copy("fork.db")
        self.lease("operation-1")
        other = ObservableStore(fork, self.clock, Witness(), clock_epoch=EPOCH)
        other.witness.value = durable.WitnessState(tuple(other._query(
            "SELECT revision, digest FROM revision_log ORDER BY revision DESC")[0]))
        self.lease("operation-2", store=other)
        shutil.copy(fork, self.path)
        self.refused("STORE_FORK_DETECTED", self.store.read, KEY)

    def test_lost_witness_acknowledgement_is_not_success_and_is_completed_later(self):
        with mock.patch.object(self.witness, "confirm", return_value=False):
            self.refused("STORE_WITNESS_UNCONFIRMED", self.lease)
            self.refused("STORE_RECONCILIATION_REQUIRED", self.store.read, KEY)
            self.refused("STORE_WITNESS_UNCONFIRMED", self.store.reconcile_witness)
        behind = self.witness.head().confirmed[0]
        self.assertEqual(self.store.reconcile_witness()[0], behind + 1)
        self.assertEqual(self.witness.head().confirmed[0], behind + 1)
        self.store.read(KEY)

    def test_unwitnessed_history_longer_than_one_commit_is_refused(self):
        self.witness.value = durable.WitnessState((0, ledger.GENESIS))
        self.refused("STORE_WITNESS_GAP", self.store.read, KEY)

    def test_consume_with_lost_witness_never_reports_success(self):
        original = self.store.compare_and_swap_locked

        def lost(lease, old, new, **kw):
            if type(new.entries[-1].command) is not ledger.ConsumeEvent:
                return original(lease, old, new, **kw)
            with mock.patch.object(self.witness, "confirm", return_value=False):
                return original(lease, old, new, **kw)
        with mock.patch.object(self.store, "compare_and_swap_locked", side_effect=lost):
            result = self.run_consume()
        # The incident write reconciles first, so quarantine is still possible.
        self.assertEqual(result.code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")


class GenerationTests(DurableFixture, base.Fixture):
    def key(self, authorization, generation, fence, **scope):
        return gate.StreamKey(replace(SCOPE, authorization_id=authorization, **scope), generation, fence, "V2.2")

    def authorize(self, key, event):
        lease = self.lease("authorize-" + event, key=key)
        try:
            old = self.store.read_locked(lease)
            entries, _ = ledger.plan_append(old.entries, old.anchor(), command(eid=event, scope=key.scope),
                                            source_authenticated=True)
            return self.store.compare_and_swap_locked(
                lease, old, gate.Snapshot(key, entries, len(entries)), isolation=consume.SERIALIZABLE)
        finally:
            self.store.release(lease)

    def test_authorization_id_is_never_reused(self):
        for key in (KEY, self.key(SCOPE.authorization_id, 2, 99), self.key(SCOPE.authorization_id, 1, 1, pr_number=1)):
            self.refused("AUTHORIZATION_ID_ALREADY_REGISTERED", self.store.provision, key)
        self.refused("STREAM_SCOPE_OR_GENERATION_MISMATCH", self.store.read, replace(KEY, generation=2))

    def test_generation_and_fence_must_increase_for_the_same_target(self):
        fence = self.store._query("SELECT fence FROM stream")[0][0]
        for key in (self.key("AUTH-TEST-2", 1, fence + 1), self.key("AUTH-TEST-2", 2, fence),
                    self.key("AUTH-TEST-2", 1, fence + 1, base_sha="d" * 40)):
            self.refused("GENERATION_OR_FENCE_NOT_INCREASING", self.store.provision, key)
        self.store.provision(self.key("AUTH-TEST-2", 2, fence + 1))
        self.store.provision(self.key("AUTH-TEST-3", 1, 1, head_sha="d" * 40))  # another target

    def test_new_generation_waits_until_the_old_one_is_closed(self):
        second = self.key("AUTH-TEST-2", 2, 50)
        self.store.provision(second)
        self.assertFalse(self.authorize(second, "event-201"))  # first is ACTIVE
        self.owner_append(command("REVOKE", "event-2"))
        self.assertTrue(self.authorize(second, "event-201"))

    def test_consumed_generation_blocks_replacement(self):
        self.run_consume()
        second = self.key("AUTH-TEST-2", 2, 50)
        self.store.provision(second)
        self.assertFalse(self.authorize(second, "event-201"))

    def test_older_generation_cannot_activate_after_a_newer_one_exists(self):
        self.store.provision(self.key("AUTH-TEST-3", 1, 1, head_sha="d" * 40))
        self.store.provision(self.key("AUTH-TEST-4", 2, 2, head_sha="d" * 40))
        self.assertFalse(self.authorize(self.key("AUTH-TEST-3", 1, 1, head_sha="d" * 40), "event-301"))
        self.assertTrue(self.authorize(self.key("AUTH-TEST-4", 2, 2, head_sha="d" * 40), "event-401"))

    def test_event_id_is_unique_across_streams(self):
        other = self.key("AUTH-TEST-3", 1, 1, head_sha="d" * 40)
        self.store.provision(other)
        self.assertFalse(self.authorize(other, "event-1"))


class ConcurrencyTests(DurableFixture, base.Fixture):
    def test_many_writers_never_share_a_fence_and_witness_ends_at_the_tip(self):
        barrier, fences, errors, lock = Barrier(8, timeout=10), [], [], Lock()

        def worker(number):
            store = ObservableStore(self.path, self.clock, self.witness, clock_epoch=EPOCH, busy_ms=20000)
            barrier.wait()
            for turn in range(5):
                try:
                    lease = self.lease(f"operation-{number}-{turn}", store=store)
                    with lock:
                        fences.append(lease.fencing_token)
                    store.release(lease)
                except gate.GateError as exc:
                    with lock:
                        errors.append(str(exc))
        threads = [Thread(target=worker, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertTrue(fences)
        self.assertEqual(len(fences), len(set(fences)))
        self.assertLessEqual(set(errors), {"STREAM_GATE_BUSY"})
        head = self.store._query("SELECT revision, digest FROM revision_log ORDER BY revision DESC")[0]
        self.assertEqual(durable.WitnessState(tuple(head)), self.witness.head())


# Runs in a child process that is killed with os._exit at one exact boundary.
CHILD = """
import os, sys
from pathlib import Path
from unittest import mock
from config import test_merge_authorization_durable_store as t
boundary, folder = sys.argv[1], Path(sys.argv[2])
die = lambda *a, **k: os._exit(77)
class Case(t.DurableFixture, t.base.Fixture):
    def runTest(self): pass
class Folder:
    name = str(folder)
    def cleanup(self): pass
real_witness = t.Witness
with mock.patch.object(t.tempfile, "TemporaryDirectory", Folder), \\
        mock.patch.object(t, "Witness", lambda: real_witness(folder / "witness")):
    case = Case(); case.setUp()
store = case.store
def after(name):
    original = getattr(store, name)
    def run(*a, **k):
        original(*a, **k); die()
    setattr(store, name, run)
def before_commit(name):
    original = getattr(store, name)
    def run(*a, **k):
        store.witness.prepare = die
        return original(*a, **k)
    setattr(store, name, run)
def before_witness(name):
    original = getattr(store, name)
    def run(*a, **k):
        store._acknowledge = die
        return original(*a, **k)
    setattr(store, name, run)
def announced(name):
    original, prepare = getattr(store, name), store.witness.prepare
    def run(*a, **k):
        def then_die(*b):
            prepare(*b); die()
        store.witness.prepare = then_die
        return original(*a, **k)
    setattr(store, name, run)
kind, name = boundary.split(":")
if kind == "anchor":
    setattr(case.adapter, name, die)
else:
    {"after": after, "uncommitted": before_commit, "unwitnessed": before_witness, "announced": announced}[kind](name)
case.run_consume()
os._exit(3)
"""


class ProcessDeathTests(unittest.TestCase):
    """Real process death. Not a power-loss or storage-hardware test."""

    def crash(self, boundary):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        done = subprocess.run([sys.executable, "-c", CHILD, boundary, folder.name], cwd=ROOT, timeout=60,
                              env=dict(os.environ, PYTHONPATH=os.pathsep.join(
                                  p for p in (str(ROOT), os.environ.get("PYTHONPATH")) if p)),
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 77, done.stderr)
        self.path, clock = Path(folder.name) / "ledger.db", Clock()
        self.store = ObservableStore(self.path, clock, Witness(Path(folder.name) / "witness"),
                                     clock_epoch="boot-0002")
        self.lagging = False
        try:
            self.store.read(KEY)
        except gate.GateError as exc:
            self.assertEqual(str(exc), "STORE_RECONCILIATION_REQUIRED")
            self.lagging = True
            self.store.reconcile_witness()
        self.assertEqual(self.lagging, boundary.startswith("unwitnessed"))
        state = self.store.value.validate()[SCOPE.authorization_id][1]
        intents = [row["state"] for row in self.store.journal.values()]
        # Whatever happened, a restarted worker must not consume again.
        fixture = base.Fixture()
        with mock.patch.object(base, "LeasedMemory", return_value=mock.MagicMock(
                wraps=self.store, value=self.store.value, writes=0)), \
                mock.patch.object(base.Fixture, "owner_append"):
            fixture.setUp()
        result = consume.consume_once(self.store, fixture.adapter, fixture.observer, fixture.request,
                                      fixture.sha_clear, fixture.policy, clock, lease_ms=400)
        self.assertEqual(fixture.adapter.calls, [] if intents else fixture.adapter.calls)
        return state, intents, result.code

    def test_death_before_intent_commit_leaves_nothing(self):
        for boundary in ("uncommitted:begin_consume_intent", "announced:begin_consume_intent"):
            with self.subTest(boundary):
                state, intents, _ = self.crash(boundary)
                self.assertEqual((state, intents), ("ACTIVE", []))

    def test_death_around_intent_blocks_the_stream(self):
        for boundary in ("unwitnessed:begin_consume_intent", "after:begin_consume_intent",
                         "uncommitted:compare_and_swap_locked", "announced:compare_and_swap_locked"):
            with self.subTest(boundary):
                self.assertEqual(self.crash(boundary),
                                 ("ACTIVE", ["PENDING"], "UNRESOLVED_CONSUME_INTENT_NO_REPLAY"))

    def test_death_after_consume_commit_stays_consumed(self):
        for boundary in ("unwitnessed:compare_and_swap_locked", "after:compare_and_swap_locked",
                         "anchor:post", "anchor:latest_post", "after:record_completion_locked"):
            with self.subTest(boundary):
                self.assertEqual(self.crash(boundary),
                                 ("CONSUMED", ["COMMITTED"], "IDEMPOTENT_RECONCILE_ONLY"))


if __name__ == "__main__":
    unittest.main()
