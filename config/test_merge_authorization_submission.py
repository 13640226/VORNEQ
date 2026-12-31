"""Submission journal candidate: temporary files, synthetic keys, no network."""
from dataclasses import replace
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
from config import test_merge_authorization_durable_store as store_tests
from config.test_merge_authorization_anchor_gate import KEY, SCOPE, Clock, command
from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger
from scripts import merge_authorization_submission as sub

NAME, ZERO, E = "merge-key-001", "0" * 64, "7" * 64
DONE, KNOWN = "SUBMISSION_INTENT_RECORDED_NO_SUBMISSION", "SUBMISSION_ALREADY_RECORDED_RECONCILE_ONLY"
DENIED, UNSURE = "SUBMISSION_DENIED_NO_INTENT", "SUBMISSION_INTENT_UNCERTAIN_RECONCILE_ONLY"


class Fixture(store_tests.DurableFixture, base.Fixture):
    consumed_first = True

    def setUp(self):
        super().setUp()
        if self.consumed_first:
            self.assertEqual(self.run_consume().code, "REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION")
            self.consumed = consume._consume(self.store.value)

    def intent(self, request=None, name=NAME, store=None, **kw):
        result = sub.record_intent(store or self.store, self.anchor, self.observer, request or self.request, name,
                                   self.sha_clear, self.policy, self.clock, lease_ms=kw.get("lease_ms", 400))
        self.assertFalse(result.submission_authorized)
        return result.code

    def progress(self, state, evidence=E, digest=None):
        return sub.record_progress(self.store, KEY, digest or self.records()[0].submission_digest, state,
                                   evidence, self.policy, self.clock, lease_ms=400).code

    def records(self):
        return self.store.submission_records(KEY)

    def states(self):
        return [r.state for r in self.records()]

    def binding(self, **change):
        return replace(sub.Binding(SCOPE, 1, "main", self.consumed.event_id, self.consumed.request_digest,
                                   "squash", NAME), **change)

    def outcome(self, kind="MERGE_FAILED", digest=None):
        merged = kind == "MERGED"
        lease, old = self.lease(), self.store.value
        event = ledger.OutcomeEvent("outcome-1", kind, SCOPE, 1, lease.fencing_token, self.consumed.event_id,
                                    digest or self.records()[0].submission_digest, E,
                                    "CONFIRMED_BY_GITHUB" if merged else "REJECTED_BY_GITHUB",
                                    "e" * 40 if merged else None, SCOPE.base_sha if merged else None)
        try:
            return self.store.compare_and_swap_locked(lease, old, consume._plan(old, event),
                                                      isolation=consume.SERIALIZABLE)
        finally:
            self.store.release(lease)


class IntentTests(Fixture):
    def test_intent_is_durable_and_bound_to_the_consumed_authorization(self):
        before = self.store.value
        self.assertEqual(self.intent(), DONE)
        self.store = self.reopen()
        first, last = self.records()
        self.assertEqual((first.state, last.state), (sub.PREPARED, sub.INTENT))
        self.assertEqual(last.binding, self.binding())
        self.assertEqual(last.submission_digest, self.binding().digest())
        self.assertEqual((last.previous_record_hash, first.previous_record_hash), (first.record_hash, ZERO))
        self.assertEqual((first.reconciliation_status, last.reconciliation_status), ("NOT_SUBMITTED", "REQUIRED"))
        self.assertEqual(self.store.value, before)  # the journal changes no authorization state
        code, receipts = self.store.journal[self.request.client_request_id]["incidents"][-1]
        self.assertEqual((code, consume.receipt_digest(receipts[0][1])),
                         ("SUBMISSION_FINAL_READBACK", last.evidence_digest))

    def test_identical_retry_adds_nothing_even_later_or_after_restart(self):
        self.intent()
        self.store = self.reopen()
        self.clock.wall += 100
        records, calls = self.records(), len(self.observer.calls)
        self.assertEqual(self.intent(), KNOWN)
        self.assertEqual((self.records(), len(self.observer.calls)), (records, calls))

    def test_other_key_for_the_same_consume_is_a_conflict(self):
        self.intent()
        records = self.records()
        self.assertEqual(self.intent(name="merge-key-002"), "SUBMISSION_CONFLICT_NO_REPLAY")
        self.assertEqual(self.records(), records)

    def test_request_that_was_not_consumed_is_denied(self):
        attempt = self.request.attempt
        key = attempt.key
        scope = lambda **k: replace(self.request, attempt=replace(attempt, key=replace(key, scope=replace(SCOPE, **k))))
        for request in (replace(self.request, merge_method="merge"),
                        replace(self.request, client_request_id="request-002"),
                        replace(self.request, owner_authorization_digest="d" * 64),
                        scope(pr_number=1), scope(head_sha="d" * 40), scope(authorization_id="AUTH-OTHER"),
                        scope(repository_id=1), scope(base_sha="d" * 40),
                        replace(self.request, attempt=replace(attempt, key=replace(key, generation=2))), object()):
            self.assertEqual(sub.record_intent(self.store, self.anchor, self.observer, request, NAME, self.sha_clear,
                                               self.policy, self.clock, lease_ms=400).code, DENIED)
        for name in ("", "x", None, "a b"):
            self.assertEqual(self.intent(name=name), DENIED)
        self.assertEqual(self.records(), ())

    def test_final_readback_must_still_hold(self):
        for field, value in (("pr_state", "CLOSED"), ("draft", True), ("pending_cancellation", True),
                             ("operational_hold", "HOLD"), ("revocation_state", "REVOKED"),
                             ("required_checks_qualified", False), ("target_branch", "dev"), ("checkpoint", {})):
            self.observer.fault = lambda phase, data, k=field, v=value: dict(data, **{k: v})
            self.assertEqual(self.intent(), DENIED)
        self.observer.fault = None
        self.sha_clear.return_value = None
        self.assertEqual(self.intent(), DENIED)
        self.assertEqual(self.states(), [sub.PREPARED])  # nothing was ever submittable
        self.sha_clear.return_value = True
        self.assertEqual(self.intent(), DONE)  # PREPARED resumes with fresh evidence
        self.assertEqual(self.states(), [sub.PREPARED, sub.INTENT])

    def test_stale_anchor_expired_authorization_or_lease(self):
        good = self.anchor.value
        self.anchor.value = dict(good, sequence=1)
        self.assertEqual(self.intent(), DENIED)
        self.anchor.value = good
        self.assertEqual(self.intent(lease_ms=10**6), "INVALID_LEASE_POLICY")
        original = self.observer.observe

        def slow(*args):
            receipt = original(*args)
            self.clock.mono += 400
            return receipt
        with mock.patch.object(self.observer, "observe", side_effect=slow):
            self.intent()
        self.clock.mono += 400
        self.assertEqual(self.states(), [sub.PREPARED])
        self.clock.wall += 1000
        self.assertEqual(self.intent(), DENIED)

    def test_cancelled_or_quarantined_consume_is_denied(self):
        self.owner_append(command("REVOKE_REQUESTED_AFTER_CONSUME", "event-3"))
        calls = len(self.observer.calls)
        self.assertEqual(self.intent(), DENIED)
        self.assertEqual((self.records(), len(self.observer.calls)), ((), calls))

    def test_quarantine_and_expiry_stop_before_anything_is_written(self):
        with mock.patch.object(self.store, "append_submission_locked") as append:
            good, self.clock.wall = self.clock.wall, self.request.authorization_expires_ms
            self.assertEqual(self.intent(), DENIED)
            self.clock.wall = good
            lease, old = self.lease(), self.store.value
            q = ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, lease.fencing_token,
                                     self.consumed.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED")
            self.assertTrue(self.store.compare_and_swap_locked(lease, old, consume._plan(old, q),
                                                               isolation=consume.SERIALIZABLE))
            self.store.release(lease)
            self.assertEqual(self.intent(), DENIED)
        append.assert_not_called()


class NotConsumedTests(Fixture):
    consumed_first = False

    def test_active_or_revoked_authorization_has_no_journal(self):
        self.assertEqual(self.intent(), DENIED)
        self.owner_append(command("REVOKE", "event-2"))
        self.assertEqual(self.intent(), DENIED)
        self.assertEqual(self.records(), ())

    def test_consume_without_completed_evidence_is_refused_by_the_store(self):
        with mock.patch.object(self.store, "record_completion_locked", side_effect=OSError), \
                mock.patch.object(consume, "_quarantine", return_value=False):
            self.run_consume()
        self.assertEqual(self.state(), "CONSUMED")
        self.assertEqual(self.intent(), DENIED)
        self.assertEqual(self.records(), ())


class StoreTests(Fixture):
    """Direct calls: the store does not rely on the coordinator."""
    def append(self, lease, state, records=None, binding=None, **kw):
        records = self.records() if records is None else records
        item = sub.next_record(records, binding or self.binding(), state, fence=kw.get("fence", lease.fencing_token),
                               evidence=E, created_ms=kw.get("created_ms", self.clock.wall), outcome=kw.get("outcome"))
        return self.store.append_submission_locked(lease, kw.get("expected", records), item)

    def test_wrong_binding_fence_or_expected_records(self):
        lease = self.lease()
        for change in ({"scope": replace(SCOPE, head_sha="d" * 40)}, {"scope": replace(SCOPE, pr_number=1)},
                       {"generation": 2}, {"consume_event_id": "consume-x"}, {"request_digest": E}):
            self.assertFalse(self.append(lease, sub.PREPARED, binding=self.binding(**change)))
        self.assertFalse(self.append(lease, sub.PREPARED, fence=lease.fencing_token + 1))
        self.assertTrue(self.append(lease, sub.PREPARED))
        self.assertFalse(self.append(lease, sub.INTENT, expected=()))
        self.assertFalse(self.append(lease, sub.PREPARED, records=(), expected=()))

    def test_store_refuses_a_direct_reconciliation(self):
        lease = self.lease()
        self.append(lease, sub.PREPARED)
        self.append(lease, sub.INTENT)
        self.assertFalse(self.append(lease, sub.RECONCILED, outcome="MERGED"))

    def test_store_checks_state_itself(self):
        lease, old = self.lease(), self.store.value
        self.append(lease, sub.PREPARED)
        q = ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, lease.fencing_token,
                                 self.consumed.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED")
        self.assertTrue(self.store.compare_and_swap_locked(lease, old, consume._plan(old, q),
                                                           isolation=consume.SERIALIZABLE))
        self.assertFalse(self.append(lease, sub.INTENT))

    def test_store_checks_cancellation_itself(self):
        self.owner_append(command("REVOKE_REQUESTED_AFTER_CONSUME", "event-3"))
        self.assertFalse(self.append(self.lease(), sub.PREPARED))

    def test_key_is_unique_across_authorizations(self):
        self.intent()
        other = gate.StreamKey(replace(SCOPE, authorization_id="AUTH-TEST-2", head_sha="d" * 40), 1, 1, "V2.2")
        self.store.provision(other)
        rows = self.store._query("SELECT count(*) FROM submission_record WHERE idempotency_key=?", NAME)
        self.assertEqual(rows[0][0], 2)
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO submission_record VALUES ('AUTH-TEST-2',1,?,?,'x','PREPARED','x','x')",
                       (self.consumed.event_id + "x", NAME))

    def test_stale_lease_cannot_write(self):
        old = self.lease(ms=10)
        self.clock.mono += 10
        self.lease("operation-2")
        with self.assertRaises(gate.GateError):
            self.append(old, sub.PREPARED)


class ChainTests(Fixture):
    def chain(self):
        self.intent()
        self.progress(sub.UNCERTAIN)
        return self.records()

    def test_every_edit_gap_or_reorder_is_detected(self):
        chain = self.chain()
        sub.verify(chain)
        for bad in (chain[1:], chain[:1] + chain[2:], (chain[1], chain[0]), (*chain, chain[-1]), (None,)):
            with self.assertRaises(gate.GateError):
                sub.verify(bad)
        for change in ({"state": sub.PENDING}, {"evidence_digest": ZERO}, {"created_ms": 1}, {"lease_fence": 1},
                       {"reconciliation_status": "MERGED"}, {"schema_version": 2}, {"schema_version": True},
                       {"submission_id": "submission-x"}, {"record_hash": ZERO}, {"sequence": 4},
                       {"previous_record_hash": ZERO},
                       {"binding": self.binding(merge_method="merge")}):
            for rehash in (False, True):
                bad = replace(chain[2], **change)
                if rehash and "record_hash" not in change:
                    bad = replace(bad, record_hash=consume.digest(sub.RECORD_DOMAIN, bad.content()))
                    if change.keys() & {"evidence_digest"} or change == {"state": sub.PENDING}:
                        continue  # internally consistent: only the store commitment can tell
                with self.subTest(change=change, rehash=rehash), self.assertRaises(gate.GateError):
                    sub.verify((*chain[:2], bad))

    def test_consistent_record_of_another_submission_does_not_fit(self):
        chain = self.chain()
        other = self.binding(idempotency_key="merge-key-009")
        bad = replace(chain[2], binding=other, submission_digest=other.digest(),
                      submission_id="submission-" + other.digest())
        bad = replace(bad, record_hash=consume.digest(sub.RECORD_DOMAIN, bad.content()))
        with self.assertRaises(gate.GateError):
            sub.verify((*chain[:2], bad))

    def test_only_listed_transitions_exist(self):
        chain = self.chain()
        steps = {None: (), sub.PREPARED: chain[:1], sub.INTENT: chain[:2], sub.UNCERTAIN: chain}
        for state, records in steps.items():
            for target in sub._STATUS.keys() | {sub.RECONCILED, "ACTIVE"}:
                make = lambda: sub.next_record(records, self.binding(), target, fence=99, evidence=E,
                                               created_ms=self.clock.wall, outcome="MERGED")
                if target in sub.TRANSITIONS[state]:
                    make()
                else:
                    with self.subTest(state=state, target=target), self.assertRaises((gate.GateError, KeyError)):
                        make()
        self.assertFalse(any(sub.PREPARED in t or sub.INTENT in t
                             for s, t in sub.TRANSITIONS.items() if s in (*sub.OPEN_STATES, sub.RECONCILED)))

    def test_decoder_is_closed(self):
        data = sub.asdict(self.chain()[0])
        self.assertEqual(sub.record_from(data), self.records()[0])
        for bad in (None, {}, dict(data, extra=1), dict(data, binding={}), dict(data, binding=None)):
            with self.assertRaises(gate.GateError):
                sub.record_from(bad)

    def test_edited_row_is_refused_by_the_store(self):
        self.chain()
        db = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(db.close)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("DELETE FROM submission_record")
        db.execute("DROP TRIGGER submission_record_no_update")
        db.execute("UPDATE submission_record SET state='PREPARED' WHERE sequence=3")
        self.refused("STORE_STATE_MISMATCH", self.records)
        with mock.patch.object(self.store, "_synchronize"):
            self.refused("SUBMISSION_REGISTRY_MISMATCH", self.records)

    def test_restoring_the_store_before_the_intent_is_refused(self):
        old = self.folder / "old.db"
        shutil.copy(self.path, old)
        self.intent()
        shutil.copy(old, self.path)
        self.refused("STORE_ROLLBACK_DETECTED", self.records)
        self.assertEqual(self.intent(), DENIED)


class ReconciliationTests(Fixture):
    def test_lost_answer_is_noted_and_never_leads_to_a_second_intent(self):
        self.intent()
        self.assertEqual(self.progress(sub.UNCERTAIN), "SUBMISSION_PROGRESS_RECORDED_NO_REPLAY")
        self.assertEqual(self.progress(sub.UNCERTAIN), "SUBMISSION_PROGRESS_ALREADY_RECORDED")
        self.assertEqual(self.progress(sub.PENDING), "SUBMISSION_PROGRESS_RECORDED_NO_REPLAY")
        self.assertEqual(self.progress(sub.UNCERTAIN), "SUBMISSION_PROGRESS_DENIED")
        self.clock.mono += 10**9
        self.assertEqual(self.intent(), KNOWN)
        self.assertEqual(self.states(), [sub.PREPARED, sub.INTENT, sub.UNCERTAIN, sub.PENDING])

    def test_progress_needs_a_known_submission_and_state(self):
        for args in ((sub.UNCERTAIN, E, E), (sub.PENDING, "x", E)):
            self.assertEqual(self.progress(*args), "SUBMISSION_PROGRESS_DENIED")
        self.intent()
        self.assertEqual(self.progress(sub.UNCERTAIN, E, "6" * 64), "SUBMISSION_PROGRESS_DENIED")
        with mock.patch.object(self.store, "acquire") as acquire:
            for state in (sub.RECONCILED, sub.INTENT, sub.PREPARED, ["x"], None):
                self.assertEqual(self.progress(state), "SUBMISSION_PROGRESS_DENIED")
        acquire.assert_not_called()
        self.assertEqual(len(self.records()), 2)

    def test_outcome_and_reconciliation_are_one_transaction(self):
        self.intent()
        self.progress(sub.UNCERTAIN)
        self.assertTrue(self.outcome("MERGED"))
        last = self.records()[-1]
        self.assertEqual((self.state(), last.state, last.reconciliation_status), ("MERGED", sub.RECONCILED, "MERGED"))
        self.assertEqual(self.intent(), KNOWN)
        self.assertEqual(self.progress(sub.UNCERTAIN), "SUBMISSION_PROGRESS_DENIED")

    def test_no_outcome_without_an_open_matching_submission(self):
        self.assertFalse(self.outcome(digest=E))
        with mock.patch.object(self.observer, "observe", side_effect=OSError):
            self.intent()
        self.assertEqual(self.states(), [sub.PREPARED])
        self.assertFalse(self.outcome())
        self.intent()
        self.assertFalse(self.outcome(digest=E))
        self.assertEqual(self.state(), "CONSUMED")
        self.assertTrue(self.outcome())

    def test_unresolved_submission_blocks_a_successor_even_after_owner_closure(self):
        self.intent()
        lease = self.lease("quarantine")
        for event in (ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, lease.fencing_token,
                                           self.consumed.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED"),):
            old = self.store.value
            self.store.compare_and_swap_locked(lease, old, consume._plan(old, event), isolation=consume.SERIALIZABLE)
        self.store.release(lease)
        self.assertEqual(self.progress(sub.UNCERTAIN), "SUBMISSION_PROGRESS_RECORDED_NO_REPLAY")
        lease, old = self.lease("closure"), self.store.value
        closed = ledger.RecoveryEvent("closed-1", "RECOVERY_CLOSED", SCOPE, 1, lease.fencing_token, "quarantine-1",
                                      "e" * 64, "OWNER_ADMINISTRATIVE_CLOSURE", ledger.OWNER_USER_ID)
        self.store.compare_and_swap_locked(lease, old, consume._plan(old, closed), isolation=consume.SERIALIZABLE)
        self.store.release(lease)
        self.assertEqual(self.state(), "RECOVERY_CLOSED")
        second = gate.StreamKey(replace(SCOPE, authorization_id="AUTH-TEST-2"), 2, 50, "V2.2")
        self.store.provision(second)
        self.assertFalse(store_tests.GenerationTests.authorize(self, second, "event-201"))


class FailureTests(Fixture):
    def failing(self, state, effect, before=False):
        original = self.store.append_submission_locked

        def run(lease, expected, item):
            if item.state != state:
                return original(lease, expected, item)
            if not before:
                original(lease, expected, item)
            if isinstance(effect, Exception):
                raise effect
            return effect
        return mock.patch.object(self.store, "append_submission_locked", side_effect=run)

    def test_lost_answer_after_the_intent_commit_is_uncertain_then_known(self):
        for effect in (TimeoutError(), None, 1):
            with self.subTest(effect=effect):
                self.setUp()
                with self.failing(sub.INTENT, effect):
                    self.assertEqual(self.intent(), UNSURE)
                self.assertEqual(self.intent(), KNOWN)
                self.assertEqual(self.states(), [sub.PREPARED, sub.INTENT])

    def test_storage_failure_before_the_intent_commit(self):
        with self.failing(sub.INTENT, OSError("disk"), before=True):
            self.assertEqual(self.intent(), UNSURE)  # the caller cannot know
        self.assertEqual(self.states(), [sub.PREPARED])
        self.assertEqual(self.intent(), DONE)

    def test_readback_that_differs_is_uncertain(self):
        original = self.store.submission_records_locked
        with mock.patch.object(self.store, "submission_records_locked",
                               side_effect=lambda lease: original(lease)[:1]):
            self.assertEqual(self.intent(), UNSURE)
        self.assertEqual(self.intent(), KNOWN)

    def test_proven_refusal_is_not_reported_as_uncertain(self):
        with self.failing(sub.INTENT, False, before=True):
            self.assertEqual(self.intent(), DENIED)

    def test_lost_prepared_answer_is_harmless(self):
        with self.failing(sub.PREPARED, TimeoutError()):
            self.assertEqual(self.intent(), UNSURE)
        self.assertEqual(self.intent(), DONE)
        self.assertEqual(self.states(), [sub.PREPARED, sub.INTENT])

    def test_witness_loss_after_commit(self):
        original = self.store.append_submission_locked

        def lost(lease, expected, item):
            with mock.patch.object(self.witness, "confirm", return_value=False):
                return original(lease, expected, item)
        with mock.patch.object(self.store, "append_submission_locked", side_effect=lost):
            self.assertEqual(self.intent(), UNSURE)
        self.store.reconcile_witness()
        self.assertIn(self.intent(), (DONE, KNOWN))
        self.assertEqual(self.states().count(sub.INTENT), 1)

    def test_missing_evidence_or_release_is_never_clean(self):
        with mock.patch.object(self.store, "record_incident_locked", return_value=False):
            self.assertEqual(self.intent(), DENIED)
        with mock.patch.object(self.store, "release", side_effect=OSError):
            self.assertEqual(self.intent(), "LEASE_RELEASE_UNCONFIRMED_NO_REPLAY")

    def test_concurrent_duplicates_record_one_intent(self):
        barrier, results, lock = Barrier(6, timeout=10), [], Lock()

        def worker(number):
            store = store_tests.ObservableStore(self.path, self.clock, self.witness,
                                                clock_epoch=store_tests.EPOCH, busy_ms=20000)
            barrier.wait()
            code = self.intent(store=store, name=NAME if number % 2 else "merge-key-002")
            with lock:
                results.append(code)
        threads = [Thread(target=worker, args=(n,)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(len(results), 6)
        self.assertLessEqual(results.count(DONE), 1)
        self.assertLessEqual(self.states().count(sub.INTENT), 1)
        self.assertLessEqual(set(results), {DONE, KNOWN, DENIED, UNSURE, "SUBMISSION_CONFLICT_NO_REPLAY"})


CHILD = store_tests.CHILD.replace("case.run_consume()", """
case.run_consume()
from config import test_merge_authorization_submission as s
def at(kind, state):
    original, prepare, confirm = store.append_submission_locked, store.witness.prepare, store.witness.confirm
    def run(lease, expected, item):
        if item.state == state:
            if kind == "uncommitted": store.witness.prepare = die
            if kind == "unwitnessed": store._acknowledge = die
            original(lease, expected, item); die()
        return original(lease, expected, item)
    store.append_submission_locked = run
at(sys.argv[3], sys.argv[4])
s.sub.record_intent(store, case.anchor, case.observer, case.request, s.NAME, case.sha_clear, case.policy, case.clock, lease_ms=400)
""")


class ProcessDeathTests(unittest.TestCase):
    """Real process death at one exact boundary; not a power-loss test."""
    def crash(self, kind, state):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        done = subprocess.run([sys.executable, "-c", CHILD, "after:unused_name", folder.name, kind, state],
                              cwd=store_tests.ROOT, timeout=60, capture_output=True, text=True)
        self.assertEqual(done.returncode, 77, done.stderr)
        store = store_tests.ObservableStore(Path(folder.name) / "ledger.db", Clock(),
                                            store_tests.Witness(Path(folder.name) / "witness"), clock_epoch="boot-0002")
        store.reconcile_witness()
        return [r.state for r in store.submission_records(KEY)]

    def test_restart_finds_exactly_what_was_committed(self):
        P, I = sub.PREPARED, sub.INTENT
        for kind, state, expected in (("uncommitted", P, []), ("unwitnessed", P, [P]), ("after", P, [P]),
                                      ("uncommitted", I, [P]), ("unwitnessed", I, [P, I]), ("after", I, [P, I])):
            with self.subTest(kind=kind, state=state):
                self.assertEqual(self.crash(kind, state), expected)


if __name__ == "__main__":
    unittest.main()
