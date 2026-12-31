"""Anchor recovery candidate: synthetic signatures and temporary files only."""
from dataclasses import replace
import unittest
from unittest import mock

from config import test_merge_authorization_consume as base
from config import test_merge_authorization_durable_store as store_tests
from config.test_merge_authorization_anchor_gate import ATTEMPT, KEY, SCOPE, Anchor, command
from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_anchor_recovery as rec
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger

DONE, DENIED = "ANCHOR_RECOVERED_NO_PERMISSION", "ANCHOR_RECOVERY_DENIED"
PARTIAL = "ANCHOR_RECOVERY_INCOMPLETE_REPEAT_SAME_DECISION"


class Fixture(store_tests.DurableFixture, base.Fixture):
    def setUp(self):
        super().setUp()
        self.behind = self.anchor.value  # AUTHORIZE is anchored

    def lose_anchor(self):
        """CONSUME and QUARANTINE are committed; the anchor saw neither."""
        with mock.patch.object(self.adapter, "post", side_effect=OSError):
            self.assertEqual(self.run_consume().code, "QUARANTINED_LOCAL_NO_REPLAY")
        self.assertEqual((self.anchor.value["sequence"], len(self.store.value.entries)), (1, 3))
        return self.decision()

    def decision(self, **change):
        return replace(rec.RecoveryDecision(KEY, "recovery-001", ledger.OWNER_USER_ID, "e" * 64,
                                            self.anchor.value["checkpoint_id"],
                                            self.store.value.checkpoint()["checkpoint_id"]), **change)

    def recover(self, decision, verified=lambda _: True, transport=None):
        before = self.store.value
        result = rec.recover_anchor(self.store, transport or self.anchor, decision, verified, self.policy,
                                    self.clock, lease_ms=400)
        self.assertFalse(result.submission_authorized)
        self.assertEqual(self.store.value, before)  # the ledger never changes
        return result.code

    def kinds(self):
        return [r["kind"] for r in self.store._query("SELECT kind FROM anchor_recovery ORDER BY sequence")]


class RecoveryTests(Fixture):
    def test_anchor_follows_every_committed_event_to_the_named_tip(self):
        decision = self.lose_anchor()
        self.assertEqual(self.recover(decision), DONE)
        self.assertEqual(self.anchor.value, self.store.value.checkpoint())
        self.assertEqual(self.kinds(), ["START", "STEP", "STEP", "DONE"])
        for row in self.store._query("SELECT * FROM anchor_recovery"):  # raw signed evidence is kept
            self.anchor.key.public_key().verify(row["signature"], gate.ANCHOR_DOMAIN + row["body"])
        self.assertTrue(consume.inspect_recovery(
            self.store, self.anchor, KEY, self.policy, self.clock).anchor_verified)

    def test_recovery_enables_closure_but_no_replay(self):
        self.recover(self.lose_anchor())
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")
        closure = consume.ClosureDecision(KEY, "closure-001", ledger.OWNER_USER_ID, "e" * 64,
                                          self.store.value.checkpoint()["checkpoint_id"])
        self.assertEqual(consume.close_quarantine(self.store, self.anchor, closure, lambda _: True, self.policy,
                                                  self.clock, lease_ms=400).code, "RECOVERY_CLOSED_TERMINAL_NO_REPLAY")

    def test_same_decision_is_used_once(self):
        decision = self.lose_anchor()
        self.recover(decision)
        writes = self.anchor.writes
        self.assertEqual(self.recover(decision), "ANCHOR_RECOVERY_ALREADY_DONE")
        self.assertEqual(self.anchor.writes, writes)

    def test_unanchored_authorization_is_not_usable_through_recovery_alone(self):
        self.owner_append(command("REVOKE", "event-2"))
        second = gate.StreamKey(replace(SCOPE, authorization_id="AUTH-TEST-2"), 2, 50, "V2.2")
        self.store.provision(second)
        self.assertTrue(store_tests.GenerationTests.authorize(self, second, "event-201"))
        anchor = Anchor(self.clock, gate.Snapshot(second, (), 0))
        anchor.key, anchor.pin = self.anchor.key, self.anchor.pin
        decision = self.decision(key=second, anchored_checkpoint_id=anchor.value["checkpoint_id"],
                                 ledger_checkpoint_id=self.store.read(second).checkpoint()["checkpoint_id"])
        self.assertEqual(self.recover(decision, transport=anchor), DONE)
        attempt = replace(ATTEMPT, key=second)
        self.assertFalse(gate.evaluate_reference(self.store, anchor, self.observer, attempt, self.sha_clear,
                                                 self.policy, self.clock).eligible)  # freshness still missing


class AuthorizationTests(Fixture):
    def test_only_the_exact_verified_owner_decision_counts(self):
        good, writes = self.lose_anchor(), self.anchor.writes
        for verified in (lambda _: False, lambda _: None, lambda _: 1, mock.Mock(side_effect=OSError)):
            self.assertEqual(self.recover(good, verified), DENIED)
        for change in ({"owner_id": 1}, {"owner_id": True}, {"decision_id": ""}, {"decision_digest": "x"},
                       {"anchored_checkpoint_id": "f" * 64}, {"ledger_checkpoint_id": "f" * 64},
                       {"anchored_checkpoint_id": good.ledger_checkpoint_id}, {"key": replace(KEY, generation=2)},
                       {"key": None}):
            with self.subTest(change):
                self.assertEqual(self.recover(replace(good, **change)), DENIED)
        self.assertEqual((self.anchor.writes, self.kinds()), (writes, []))

    def test_decision_for_an_older_tip_is_refused(self):
        old = self.lose_anchor()
        self.owner_append_unanchored(command("REVOKE_REQUESTED_AFTER_CONSUME", "event-9"))
        with mock.patch.object(self.anchor, "latest") as latest:
            self.assertEqual(self.recover(old), DENIED)
        latest.assert_not_called()
        self.assertEqual(self.recover(self.decision(decision_id="recovery-002")), DONE)

    def owner_append_unanchored(self, cmd):
        lease, old = self.lease("append-" + cmd.event_id), self.store.value
        entries, _ = ledger.plan_append(old.entries, old.anchor(), cmd, source_authenticated=True)
        self.assertTrue(self.store.compare_and_swap_locked(
            lease, old, gate.Snapshot(KEY, entries, len(entries)), isolation=consume.SERIALIZABLE))
        self.store.release(lease)

    def test_reused_decision_id_with_other_content_is_refused(self):
        good = self.lose_anchor()
        with mock.patch.object(self.anchor, "publish", side_effect=OSError):
            self.recover(good)
        self.assertEqual(self.recover(replace(good, decision_digest="d" * 64)), DENIED)
        self.assertEqual(self.recover(good), DONE)

    def test_unresolved_consume_intent_blocks_recovery(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=None):
            self.run_consume()
        self.anchor.value = gate.Snapshot(KEY, (), 0).checkpoint()
        self.assertEqual(self.recover(self.decision()), DENIED)


class RollbackAndForkTests(Fixture):
    def test_anchor_ahead_of_the_ledger_stops(self):
        decision = self.lose_anchor()
        self.recover(decision)
        ahead = dict(self.anchor.value, sequence=4, event_watermark=4)
        self.anchor.value = ahead
        self.assertEqual(self.recover(self.decision(decision_id="recovery-002", anchored_checkpoint_id="f" * 64)),
                         "STOP_LEDGER_BEHIND_ANCHOR")
        self.assertEqual(self.anchor.value, ahead)

    def test_anchor_that_falls_back_behind_recorded_progress_stops(self):
        # A restored older anchor is signed and fits the history, so only the
        # recovery's own durable records can show that it was further before.
        decision = self.lose_anchor()
        self.assertEqual(self.recover(decision), DONE)
        writes, self.anchor.value = self.anchor.writes, self.behind
        self.assertEqual(self.recover(decision), "STOP_ANCHOR_REGRESSED")
        self.assertEqual((self.anchor.value, self.anchor.writes), (self.behind, writes))
        self.assertEqual(self.kinds(), ["START", "STEP", "STEP", "DONE"])

    def test_anchor_that_falls_back_during_an_open_recovery_stops(self):
        decision, publish = self.lose_anchor(), self.anchor.publish

        def once(current, following, nonce):
            if self.anchor.value != self.behind:
                raise OSError
            return publish(current, following, nonce)
        with mock.patch.object(self.anchor, "publish", once):
            self.assertEqual(self.recover(decision), PARTIAL)
        self.assertEqual(self.kinds(), ["START", "STEP"])
        forward, self.anchor.value = self.anchor.value, self.behind
        self.assertEqual(self.recover(decision), "STOP_ANCHOR_REGRESSED")
        self.anchor.value = forward
        self.assertEqual(self.recover(decision), DONE)

    def test_signed_checkpoint_of_another_history_stops(self):
        decision = self.lose_anchor()
        for change in ({"tip_digest": "f" * 64}, {"generation": 2}, {"checkpoint_id": "f" * 64}, {"extra": 1}):
            self.anchor.value = dict(self.behind, **change)
            self.assertEqual(self.recover(decision), "STOP_ANCHOR_FORK")
        self.assertEqual(self.kinds(), [])

    def test_unsigned_or_unreadable_position_is_no_position(self):
        decision = self.lose_anchor()
        for effect in (OSError, None, lambda key, nonce: gate.SignedReceipt(b"{}", b"0" * 64),
                       lambda key, nonce: gate.SignedReceipt(gate.canonical({"checkpoint": self.behind}), b"0" * 64)):
            kw = {"side_effect": effect} if effect else {"return_value": None}
            with mock.patch.object(self.anchor, "latest", **kw):
                self.assertEqual(self.recover(decision), DENIED)
        self.anchor.value = dict(self.behind, sequence=-1)
        self.assertEqual(self.recover(decision), DENIED)

    def test_long_gap_needs_its_own_analysis(self):
        decision = self.lose_anchor()
        with mock.patch.object(rec, "MAX_STEPS", 1):
            self.assertEqual(self.recover(decision), DENIED)
        with mock.patch.object(rec, "MAX_STEPS", 2):
            self.assertEqual(self.recover(decision), DONE)


class InterruptionTests(Fixture):
    def test_every_interruption_can_be_continued_with_the_same_decision(self):
        def after(target, name, count):
            original, calls = getattr(target, name), [0]

            def run(*args):
                result = original(*args)
                calls[0] += 1
                if calls[0] == count:
                    raise TimeoutError
                return result
            return mock.patch.object(target, name, side_effect=run)
        for name, count in (("publish", 1), ("publish", 2), ("append", 1), ("append", 2), ("append", 4)):
            with self.subTest(name=name, count=count):
                self.setUp()
                decision = self.lose_anchor()
                target, method = ((self.anchor, "publish") if name == "publish"
                                  else (self.store, "append_recovery_locked"))
                with after(target, method, count):
                    self.assertIn(self.recover(decision), (PARTIAL, DENIED))
                self.store = self.reopen()
                self.assertIn(self.recover(decision), (DONE, "ANCHOR_RECOVERY_ALREADY_DONE"))
                self.assertEqual(self.anchor.value, self.store.value.checkpoint())
                self.assertEqual((self.kinds()[0], self.kinds()[-1], self.kinds().count("DONE")), ("START", "DONE", 1))

    def test_anchor_does_not_move_before_the_start_is_durable(self):
        decision, writes = self.lose_anchor(), self.anchor.writes
        with mock.patch.object(self.store, "append_recovery_locked", return_value=False):
            self.assertEqual(self.recover(decision), DENIED)
        self.assertEqual(self.anchor.writes, writes)

    def test_lying_publish_or_final_readback_is_not_success(self):
        decision = self.lose_anchor()
        original = self.anchor.publish
        with mock.patch.object(self.anchor, "publish", side_effect=lambda a, b, n: original(a, b, "0" * 64)):
            self.assertEqual(self.recover(decision), PARTIAL)
        self.assertEqual(self.recover(decision), DONE)

    def test_final_readback_must_show_the_tip(self):
        decision, real = self.lose_anchor(), self.anchor.latest
        calls = [0]

        def stale(key, nonce):
            calls[0] += 1
            if calls[0] < 2:
                return real(key, nonce)
            good, self.anchor.value = self.anchor.value, self.behind
            try:
                return real(key, nonce)
            finally:
                self.anchor.value = good
        with mock.patch.object(self.anchor, "latest", side_effect=stale):
            self.assertEqual(self.recover(decision), PARTIAL)
        self.assertNotIn("DONE", self.kinds())

    def test_lease_lost_while_publishing(self):
        decision, original = self.lose_anchor(), self.anchor.publish

        def slow(*args):
            self.clock.mono += 400
            return original(*args)
        with mock.patch.object(self.anchor, "publish", side_effect=slow):
            self.recover(decision)
        self.assertEqual(self.kinds(), ["START"])
        self.clock.mono += 400
        self.assertEqual(self.recover(decision), DONE)


class StoreTests(Fixture):
    def test_store_enforces_order_and_binding_itself(self):
        decision = self.lose_anchor()
        lease = self.lease()
        receipt = self.anchor.latest(KEY, "0" * 64)
        item = lambda n, kind: rec.RecoveryRecord(n, kind, "a" * 64, receipt)
        append = lambda d, e, i: self.store.append_recovery_locked(lease, d, e, i)
        self.assertFalse(append(decision, (), item(1, "STEP")))
        self.assertFalse(append(decision, (), item(2, "START")))
        self.assertFalse(append(replace(decision, ledger_checkpoint_id="f" * 64), (), item(1, "START")))
        self.assertFalse(append(decision, (), None))
        self.assertTrue(append(decision, (), item(1, "START")))
        self.assertFalse(append(decision, (), item(2, "STEP")))
        self.assertFalse(append(decision, (item(1, "START"),), item(2, "START")))
        self.assertTrue(append(decision, (item(1, "START"),), item(2, "DONE")))
        self.assertFalse(append(decision, (item(1, "START"), item(2, "DONE")), item(3, "STEP")))


if __name__ == "__main__":
    unittest.main()
