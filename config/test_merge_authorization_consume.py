"""Offline one-use consume tests with real Ed25519 synthetic receipts."""
from dataclasses import replace
from threading import RLock, Thread, Barrier, Lock
import unittest
from unittest import mock

from config.test_merge_authorization_anchor_gate import Clock, Anchor, Authority, KEY, SCOPE, ATTEMPT, command
from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_ledger_model as ledger
from scripts import merge_authorization_consume as consume


class LeasedMemory:
    """Synthetic atomic fenced store; no DB, no durable ACL claim."""
    def __init__(self, clock):
        self.clock = clock
        self.value = gate.Snapshot(KEY, (), 0)
        self.lock = RLock()
        self.active = None
        self.fence = KEY.fencing_token
        self.writes = 0
        self.journal = {}

    def read(self, key):
        with self.lock:
            if key != self.value.key:
                raise gate.GateError("FIXTURE_SCOPE")
            return self.value

    def acquire(self, key, operation_id, lease_ms, *, isolation):
        with self.lock:
            if isolation != consume.SERIALIZABLE or key != self.value.key:
                raise gate.GateError("FIXTURE_ISOLATION_OR_KEY")
            if self.active is not None and self.clock.mono < self.active.expires_mono_ms:
                raise gate.GateError("FIXTURE_GATE_BUSY")
            self.fence += 1
            self.active = consume.Lease(key, f"lease-{self.fence}", operation_id, self.fence,
                                        self.clock.mono + lease_ms)
            return self.active

    def _guard(self, lease):
        if self.active != lease or self.fence != lease.fencing_token:
            raise gate.GateError("FIXTURE_STALE_FENCE")
        lease.validate(self.value.key, lease.operation_id, self.clock)

    def read_locked(self, lease):
        with self.lock:
            self._guard(lease)
            return self.value

    def unresolved_consume(self, key):
        with self.lock:
            if key != self.value.key:
                raise gate.GateError("FIXTURE_SCOPE")
            return any(row["state"] == "PENDING" for row in self.journal.values())

    def unresolved_consume_locked(self, lease):
        with self.lock:
            self._guard(lease)
            return self.unresolved_consume(lease.key)

    def begin_consume_intent(self, lease, expected, event, pre_receipt, pre_observation):
        with self.lock:
            self._guard(lease)
            if (self.value != expected or self.unresolved_consume(lease.key)
                    or event.client_request_id in self.journal or event.lease_fence != lease.fencing_token):
                return False
            self.journal[event.client_request_id] = {"state": "PENDING", "event": event,
                "pre_receipt": pre_receipt, "pre_observation": pre_observation}
            return True

    def prove_and_abort_uncommitted_intent(self, lease, expected, event):
        with self.lock:
            self._guard(lease)
            row = self.journal.get(event.client_request_id)
            if (self.value != expected or not row or row["event"] != event or row["state"] != "PENDING"):
                return False
            row["state"] = "DEFINITIVELY_ABORTED"
            return True

    def record_completion_locked(self, lease, expected, event, post_receipt, post_readback, final_observation):
        with self.lock:
            self._guard(lease)
            row = self.journal.get(event.client_request_id)
            if self.value != expected or not row or row["state"] != "COMMITTED" or row["event"] != event:
                return False
            row["completion"] = (post_receipt, post_readback, final_observation)
            return True

    def record_incident_locked(self, lease, event, code, receipts):
        with self.lock:
            self._guard(lease)
            row = self.journal.get(event.client_request_id)
            if not row or row["event"] != event:
                return False
            row.setdefault("incidents", []).append((code, receipts))
            return True

    def compare_and_swap_locked(self, lease, expected, proposed, *, isolation):
        with self.lock:
            self._guard(lease)
            if isolation != consume.SERIALIZABLE or self.value != expected:
                return False
            if (proposed.key != expected.key or proposed.entries[:-1] != expected.entries
                    or proposed.event_watermark != expected.event_watermark + 1):
                return False
            event = proposed.entries[-1].command
            if type(event) in (ledger.ConsumeEvent, ledger.RecoveryEvent) and event.lease_fence != lease.fencing_token:
                return False
            proposed.validate()
            if type(event) is ledger.ConsumeEvent:
                if event.pre_checkpoint_id != expected.checkpoint()["checkpoint_id"]:
                    return False
                row = self.journal.get(event.client_request_id)
                if not row or row["event"] != event or row["state"] != "PENDING":
                    return False
                row["state"] = "COMMITTED"
            self.value = proposed
            self.writes += 1
            return True

    def confirm_locked(self, lease, expected):
        with self.lock:
            self._guard(lease)
            return self.value == expected

    def release(self, lease):
        with self.lock:
            if self.active != lease:
                raise gate.GateError("FIXTURE_STALE_RELEASE")
            self.active = None  # monotonic fence retained


class ConsumeAnchorFixture:
    """Independent synthetic service, signs own exact current state."""
    def __init__(self, anchor, clock, store):
        self.anchor, self.clock, self.store = anchor, clock, store
        self.calls = []
        self.fault = None
        self.observer = None

    def _sign(self, checkpoint, request, lease, phase, nonce):
        if self.store.active != lease:
            raise gate.GateError("FIXTURE_ANCHOR_WRONG_FENCE")
        self.calls.append(phase)
        body = consume.consume_anchor_fields(checkpoint, request, lease, self.anchor.pin.authority_id, phase, nonce)
        body.update(issued_ms=self.clock.wall, expires_ms=self.clock.wall + 400)
        if self.fault:
            body = self.fault(phase, body)
        raw = gate.canonical(body)
        return gate.SignedReceipt(raw, self.anchor.key.sign(consume.ANCHOR_DOMAIN + raw))

    def pre(self, request, lease, checkpoint, nonce):
        if checkpoint != self.anchor.value:
            raise gate.GateError("FIXTURE_PRE_TIP")
        return self._sign(self.anchor.value, request, lease, "PRE_PUBLISH", nonce)

    def post(self, request, lease, expected, proposed, nonce):
        if (self.anchor.value != expected or proposed["previous_checkpoint_id"] != expected["checkpoint_id"]
                or proposed["previous_tip_digest"] != expected["tip_digest"]
                or proposed["sequence"] != expected["sequence"] + 1):
            raise gate.GateError("FIXTURE_POST_CAS")
        self.anchor.value = proposed
        self.anchor.writes += 1
        # Simulated independent feed catching up. Production independence is
        # NOT proved by copying the checkpoint in a test.
        if self.observer:
            self.observer.value = proposed
        return self._sign(self.anchor.value, request, lease, "POST_PUBLISH", nonce)

    def latest_post(self, request, lease, nonce):
        return self._sign(self.anchor.value, request, lease, "POST_READ", nonce)


class ObserverFixture(Authority):
    def __init__(self, clock, store, request, checkpoint):
        super().__init__("consume-observer", clock, consume.OBSERVER_DOMAIN)
        self.store, self.request, self.value = store, request, checkpoint
        self.calls = []
        self.fault = None

    def observe(self, request, lease, phase, nonce):
        self.calls.append(phase)
        # Expected request and current lease from fixture state, not caller echo.
        body = consume.observer_fields(self.value, self.request, self.store.active,
                                       self.pin.authority_id, phase, nonce)
        if self.fault:
            body = self.fault(phase, body)
        return self.signed(body)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.store = LeasedMemory(self.clock)
        self.anchor = Anchor(self.clock, self.store.value)
        self.request = consume.Request(ATTEMPT, "request-001", command().source_digest,
                                       self.clock.wall + 1000, "squash")
        self.observer = ObserverFixture(self.clock, self.store, self.request, self.store.value.checkpoint())
        self.policy = gate.Policy(self.anchor.pin, self.observer.pin, 600, 500)
        self.adapter = ConsumeAnchorFixture(self.anchor, self.clock, self.store)
        self.adapter.observer = self.observer
        self.sha_clear = mock.Mock(return_value=True)
        self.owner_append(command())
        self.observer.value = self.store.value.checkpoint()
        self.base_writes = self.store.writes

    def owner_append(self, cmd):
        lease = self.store.acquire(KEY, "owner-append-" + cmd.event_id, 400, isolation=consume.SERIALIZABLE)
        try:
            return gate.append_anchored(consume.LockedStore(self.store, lease), self.anchor, KEY,
                                        cmd, lambda _: True, self.policy, self.clock)
        finally:
            self.store.release(lease)

    def run_consume(self, request=None, **kw):
        return consume.consume_once(self.store, self.adapter, self.observer,
                                    self.request if request is None else request,
                                    self.sha_clear, self.policy, self.clock,
                                    lease_ms=kw.get("lease_ms", 400),
                                    isolation=kw.get("isolation", consume.SERIALIZABLE))

    def check_no_submission(self, result):
        self.assertFalse(result.submission_authorized)

    def state(self):
        return self.store.value.validate()[SCOPE.authorization_id][1]


class ConsumeTests(Fixture):
    def test_exact_pre_and_post_new_N_plus_one_no_submission(self):
        before = self.store.value
        result = self.run_consume()
        self.check_no_submission(result)
        self.assertEqual(result.code, "REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION")
        self.assertEqual(result.sequence, len(before.entries)+1)
        self.assertEqual(self.state(), "CONSUMED")
        event = self.store.value.entries[-1]
        self.assertEqual(event.command.kind, "CONSUME")
        self.assertEqual(event.previous_digest, before.anchor().digest)
        self.assertEqual(event.command.pre_checkpoint_id, before.checkpoint()["checkpoint_id"])
        self.assertEqual(result.checkpoint_id, self.anchor.value["checkpoint_id"])
        self.assertEqual(self.adapter.calls, ["PRE_PUBLISH", "POST_PUBLISH", "POST_READ"])
        self.assertEqual(self.observer.calls, ["PRE", "FINAL"])
        self.assertIsNone(self.store.active)
        self.assertEqual(self.sha_clear.call_count, 2)
        row = self.store.journal[self.request.client_request_id]
        self.assertEqual(row["state"], "COMMITTED")
        self.assertEqual(consume.receipt_digest(row["pre_receipt"]), event.command.pre_receipt_digest)
        self.assertEqual(len(row["completion"]), 3)

    def test_previous_reference_gate_denies_consumed_state(self):
        self.run_consume()
        result = gate.evaluate_reference(self.store, self.anchor, self.observer,
                                         ATTEMPT, self.sha_clear, self.policy, self.clock)
        self.assertFalse(result.eligible)

    def test_identical_request_returns_reconciliation_only_no_second_append(self):
        self.run_consume()
        n = self.store.writes
        result = self.run_consume()
        self.check_no_submission(result)
        self.assertEqual(result.code, "IDEMPOTENT_RECONCILE_ONLY")
        self.assertEqual(self.store.writes, n)
        self.assertEqual(self.adapter.calls, ["PRE_PUBLISH", "POST_PUBLISH", "POST_READ"])

    def test_different_payload_same_id_conflicts_and_new_id_cannot_retry(self):
        self.run_consume()
        n = self.store.writes
        conflict = self.run_consume(replace(self.request, merge_method="merge"))
        other = self.run_consume(replace(self.request, client_request_id="request-002"))
        self.assertEqual(conflict.code, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(other.code, "ALREADY_CONSUMED_NO_REPLAY")
        self.assertEqual(self.store.writes, n)

    def test_isolation_read_committed_rejected_before_acquire(self):
        with mock.patch.object(self.store, "acquire") as acquire:
            self.assertEqual(self.run_consume(isolation="READ COMMITTED").code, "ISOLATION_LEVEL_NOT_ALLOWED")
        acquire.assert_not_called()
        self.assertEqual(self.store.writes, self.base_writes)

    def test_pre_revocation_wins(self):
        self.owner_append(command("REVOKE", "event-2"))
        self.assertEqual(self.run_consume().code, "NONACTIVE_NO_CONSUME")
        self.assertEqual(self.state(), "REVOKED")
        self.assertEqual(self.adapter.calls, [])

    def test_invalid_or_expired_owner_authorization_before_consume(self):
        for req in (replace(self.request, authorization_expires_ms=self.clock.wall),
                    replace(self.request, owner_authorization_digest="d" * 64)):
            self.assertEqual(self.run_consume(req).code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.state(), "ACTIVE")

    def test_pre_anchor_missing_wrong_tip_phase_fence_or_signature_denial(self):
        for field, value in (("phase", "POST_PUBLISH"), ("lease", {"lease_fencing_token": 1}),
                             ("checkpoint", {"sequence": 0})):
            self.adapter.fault = lambda phase, data, k=field, v=value: dict(data, **{k: v})
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.adapter.fault = None
        with mock.patch.object(self.adapter, "pre", side_effect=OSError):
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.store.writes, self.base_writes)

    def test_required_checks_hold_pending_queue_or_wrong_base_denies_pre(self):
        for field, value in (("required_checks_qualified", False), ("ruleset_qualified", False),
                             ("operational_hold", "HOLD"), ("pending_events", True),
                             ("queue_mode", "ON"), ("checkpoint", {"scope":{"base_sha":"d"*40}})):
            self.observer.fault = lambda phase, data, k=field, v=value: dict(data, **{k: v})
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.store.writes, self.base_writes)

    def test_pre_sha_revocation_or_unknown_blocks(self):
        for v in (False, None, 1):
            self.sha_clear.return_value = v
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.state(), "ACTIVE")

    def test_expired_lease_during_pre_publication_no_commit(self):
        original = self.adapter.pre
        def expire(*a):
            r = original(*a)
            self.clock.mono += 400
            return r
        with mock.patch.object(self.adapter, "pre", side_effect=expire):
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.state(), "ACTIVE")

    def test_stale_fence_after_lease_reacquisition_rejected_at_store(self):
        old = self.store.acquire(KEY, "old-operation", 10, isolation=consume.SERIALIZABLE)
        self.clock.mono += 10
        new = self.store.acquire(KEY, "new-operation", 100, isolation=consume.SERIALIZABLE)
        self.assertGreater(new.fencing_token, old.fencing_token)
        with self.assertRaises(gate.GateError):
            self.store.confirm_locked(old, self.store.value)
        self.store.release(new)

    def test_actual_CAS_refusal_no_post_no_consume(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=False):
            self.assertEqual(self.run_consume().code, "PRECONSUME_DENIED_NO_COMMIT")
        self.assertEqual(self.state(), "ACTIVE")
        self.assertEqual(self.adapter.calls, ["PRE_PUBLISH"])
        self.assertEqual(self.store.journal[self.request.client_request_id]["state"], "DEFINITIVELY_ABORTED")
        self.assertEqual(self.run_consume().code, "CONSUME_INTENT_UNCONFIRMED_NO_REPLAY")

    def test_ambiguous_malformed_CAS_response_never_retries(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            result = self.run_consume()
        self.assertEqual(result.code, "COMMIT_UNCERTAIN_RECONCILE_NO_REPLAY")
        self.check_no_submission(result)
        self.assertEqual(self.adapter.calls, ["PRE_PUBLISH"])
        self.assertEqual(self.state(), "ACTIVE")
        self.assertEqual(self.run_consume().code, "UNRESOLVED_CONSUME_INTENT_NO_REPLAY")
        self.assertEqual(self.run_consume(replace(self.request, client_request_id="new-request")).code,
                         "UNRESOLVED_CONSUME_INTENT_NO_REPLAY")
        self.assertEqual(consume.inspect_recovery(self.store, self.anchor, KEY, self.policy, self.clock).code,
                         "UNRESOLVED_CONSUME_INTENT_NO_REPLAY")

    def test_unresolved_intent_also_blocks_previous_freshness_gate(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            self.run_consume()
        result = gate.evaluate_reference(self.store, self.anchor, self.observer,
                                         ATTEMPT, self.sha_clear, self.policy, self.clock)
        self.assertFalse(result.eligible)
        self.assertEqual(result.code, "UNRESOLVED_CONSUME_INTENT")

    def test_intent_response_lost_never_reaches_consume_CAS(self):
        original = self.store.begin_consume_intent
        def lost(*a):
            original(*a)
            raise TimeoutError("intent response lost")
        with mock.patch.object(self.store, "begin_consume_intent", side_effect=lost), \
                mock.patch.object(self.store, "compare_and_swap_locked") as cas:
            result = self.run_consume()
        cas.assert_not_called()
        self.assertEqual(result.code, "CONSUME_INTENT_UNCONFIRMED_NO_REPLAY")
        self.assertEqual(self.run_consume().code, "UNRESOLVED_CONSUME_INTENT_NO_REPLAY")

    def test_intent_committed_but_pre_cas_deadline_expired_no_commit(self):
        original = self.store.begin_consume_intent
        def delayed(*a):
            r = original(*a)
            self.clock.mono += 500
            return r
        with mock.patch.object(self.store, "begin_consume_intent", side_effect=delayed), \
                mock.patch.object(self.store, "compare_and_swap_locked") as cas:
            result = self.run_consume()
        cas.assert_not_called()
        self.assertEqual(result.code, "INTENT_PENDING_RECONCILE_NO_REPLAY")
        self.assertEqual(self.state(), "ACTIVE")
        self.assertEqual(self.run_consume().code, "UNRESOLVED_CONSUME_INTENT_NO_REPLAY")

    def test_completion_evidence_failure_keeps_consume_and_quarantines(self):
        with mock.patch.object(self.store, "record_completion_locked", return_value=False):
            result = self.run_consume()
        self.assertEqual(result.code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")

    def test_timeout_after_commit_quarantines_locally_and_no_replay(self):
        original = self.store.compare_and_swap_locked
        def lost(lease, old, new, **kw):
            r = original(lease, old, new, **kw)
            if type(new.entries[-1].command) is ledger.ConsumeEvent:
                raise TimeoutError("commit response lost")
            return r
        with mock.patch.object(self.store, "compare_and_swap_locked", side_effect=lost):
            result = self.run_consume()
        self.assertEqual(result.code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")

    def test_post_anchor_failure_quarantines_local_and_ignores_old_success(self):
        with mock.patch.object(self.adapter, "post", side_effect=OSError("anchor unavailable")):
            result = self.run_consume()
        self.assertEqual(result.code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")
        self.assertEqual(self.anchor.value["sequence"], 1)
        self.assertEqual(self.store.value.checkpoint()["sequence"], 3)
        self.assertFalse(consume.inspect_recovery(self.store, self.anchor, KEY, self.policy, self.clock).anchor_verified)

    def test_post_lease_lost_consumed_stays_nonreplayable(self):
        original = self.adapter.post
        def lose(*a):
            self.clock.mono += 400
            return original(*a)
        with mock.patch.object(self.adapter, "post", side_effect=lose):
            result = self.run_consume()
        self.assertEqual(result.code, "CONSUMED_RECONCILE_NO_REPLAY")
        self.assertEqual(self.state(), "CONSUMED")
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")

    def test_post_receipt_wrong_phase_or_pre_tip_not_accepted(self):
        self.adapter.fault = lambda phase, data: dict(data, phase="PRE_PUBLISH") if phase == "POST_PUBLISH" else data
        self.assertEqual(self.run_consume().code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")
        incident = self.store.journal[self.request.client_request_id]["incidents"][-1]
        self.assertEqual(incident[0], "CONSUME_EVIDENCE_UNCONFIRMED")
        self.assertEqual(incident[1][0][0], "POST_PUBLISH")
        self.assertIsInstance(incident[1][0][1], gate.SignedReceipt)

    def test_final_base_change_or_hold_quarantines_after_post_anchor(self):
        self.observer.fault = lambda phase, data: dict(data, checkpoint={"scope": {"base_sha": "d"*40}}) if phase == "FINAL" else data
        self.assertEqual(self.run_consume().code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.anchor.value["sequence"], 2)
        self.assertEqual(self.state(), "QUARANTINED")

    def test_final_pending_cancellation_or_sha_marker_does_not_restore(self):
        self.observer.fault = lambda phase, data: dict(data, pending_cancellation=True) if phase == "FINAL" else data
        self.assertEqual(self.run_consume().code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual(self.state(), "QUARANTINED")

    def test_final_sha_marker_quarantines(self):
        self.sha_clear.side_effect = [True, False]
        self.assertEqual(self.run_consume().code, "QUARANTINED_LOCAL_NO_REPLAY")

    def test_forged_predecessor_checkpoint_rejected_even_with_recomputed_hash_chain(self):
        self.run_consume()
        snapshot = self.store.value
        prior = snapshot.entries[:-1]
        old_tip = ledger.Anchor(ledger.REPOSITORY_ID, len(prior), prior[-1].digest)
        forged = replace(snapshot.entries[-1].command, pre_checkpoint_id="f"*64)
        entries, _ = ledger.plan_protocol_event(prior, old_tip, forged)
        fake = gate.Snapshot(KEY, entries, len(entries))
        with self.assertRaises(gate.GateError):
            fake.checkpoint()

    def test_post_consume_revoke_is_audit_only(self):
        self.run_consume()
        with self.assertRaises(ledger.LedgerError):
            self.owner_append(command("REVOKE", "event-2"))
        self.owner_append(command("REVOKE_REQUESTED_AFTER_CONSUME", "event-2"))
        self.assertEqual(self.state(), "CONSUMED")
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")

    def test_two_simultaneous_consumers_at_most_one_new_consume_event(self):
        barrier = Barrier(2, timeout=3)
        outcomes, lock = [], Lock()
        def worker():
            barrier.wait()
            r = self.run_consume()
            with lock:
                outcomes.append(r)
        threads = [Thread(target=worker), Thread(target=worker)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(5)
        self.assertTrue(all(not t.is_alive() for t in threads))
        self.assertEqual(sum(r.code == "REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION" for r in outcomes), 1)
        self.assertEqual(sum(type(e.command) is ledger.ConsumeEvent for e in self.store.value.entries), 1)
        self.assertTrue(all(not r.submission_authorized for r in outcomes))


class RecoveryTests(Fixture):
    def test_consumed_anchor_readback_is_read_only_reconciliation(self):
        self.run_consume()
        n = self.store.writes
        r = consume.inspect_recovery(self.store, self.anchor, KEY, self.policy, self.clock)
        self.assertEqual((r.state, r.anchor_verified), ("CONSUMED", True))
        self.assertEqual(self.store.writes, n)

    def quarantine(self):
        self.observer.fault = lambda phase, data: dict(data, pending_cancellation=True) if phase == "FINAL" else data
        r = self.run_consume()
        self.assertEqual(r.code, "QUARANTINED_LOCAL_NO_REPLAY")
        return consume.ClosureDecision(KEY, "owner-decision-001", ledger.OWNER_USER_ID, "e"*64,
                                       self.store.value.checkpoint()["checkpoint_id"])

    def reconcile_fixture(self):
        # Explicit test-only simulation of separately approved reconciliation;
        # the coordinator itself has no repair or skip mechanism.
        current = self.store.value.checkpoint()
        self.anchor.publish(self.anchor.value, current, "f"*64)

    def test_owner_closure_requires_exact_reconciled_anchor_and_evidence(self):
        d = self.quarantine()
        result = consume.close_quarantine(self.store, self.anchor, d, lambda _: True,
                                          self.policy, self.clock, lease_ms=400)
        self.assertEqual(result.code, "CLOSURE_DENIED")
        self.assertEqual(self.state(), "QUARANTINED")
        self.reconcile_fixture()
        for bad, verifier in ((replace(d, owner_id=1), lambda _: True), (d, lambda _: False),
                              (replace(d, checkpoint_id="f"*64), lambda _: True)):
            self.assertEqual(consume.close_quarantine(self.store, self.anchor, bad, verifier,
                                                        self.policy, self.clock, lease_ms=400).code, "CLOSURE_DENIED")
        result = consume.close_quarantine(self.store, self.anchor, d, lambda _: True,
                                          self.policy, self.clock, lease_ms=400)
        self.assertEqual(result.code, "RECOVERY_CLOSED_TERMINAL_NO_REPLAY")
        self.assertEqual(self.state(), "RECOVERY_CLOSED")
        self.check_no_submission(result)
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")
        with self.assertRaises(ledger.LedgerError):
            self.owner_append(command(eid="new-auth-event"))

    def test_closure_post_anchor_failure_cannot_reopen(self):
        d = self.quarantine()
        self.reconcile_fixture()
        with mock.patch.object(self.anchor, "publish", side_effect=OSError("lost anchor")):
            r = consume.close_quarantine(self.store, self.anchor, d, lambda _: True,
                                          self.policy, self.clock, lease_ms=400)
        self.assertEqual(r.code, "CLOSURE_UNCERTAIN_RECONCILE_NO_REPLAY")
        self.assertEqual(self.state(), "RECOVERY_CLOSED")
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")


if __name__ == "__main__":
    unittest.main()
