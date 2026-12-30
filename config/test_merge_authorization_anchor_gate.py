"""Synthetic, fully offline signed-anchor and freshness contract tests."""
from dataclasses import replace
import hashlib
from threading import Barrier, Lock, Thread
import unittest
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_ledger_model as ledger

SCOPE = ledger.Scope(ledger.REPOSITORY_ID, 943, "AUTH-TEST-1", "a" * 40, "b" * 40)
KEY = gate.StreamKey(SCOPE, 1, 1, "V2.2")
ATTEMPT = gate.Attempt(KEY, SCOPE.base_sha, 800, 1)


def command(kind="AUTHORIZE", eid="event-1", scope=SCOPE):
    return ledger.Command(eid, kind, scope, ledger.OWNER_USER_ID, "c" * 64)


class Clock:
    def __init__(self):
        self.wall = 1000000
        self.mono = 1000

    def wall_ms(self):
        return self.wall

    def monotonic_ms(self):
        return self.mono


class Authority:
    def __init__(self, name, clock, domain):
        self.key = Ed25519PrivateKey.generate()  # ephemeral synthetic keys only
        raw = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.pin = gate.KeyPin(name, raw, hashlib.sha256(raw).hexdigest())
        self.clock, self.domain = clock, domain
        self.mutate = None
        self.override = None
        self.receipts = []

    def signed(self, fields):
        data = dict(fields, issued_ms=self.clock.wall, expires_ms=self.clock.wall + 500)
        if self.mutate:
            data = self.mutate(data)
        body = gate.canonical(data)
        receipt = gate.SignedReceipt(body, self.key.sign(self.domain + body))
        self.receipts.append(receipt)
        return self.override if self.override is not None else receipt


class MemoryLedger:
    """Atomic synthetic fixture, not a durable store."""
    def __init__(self):
        self.value = gate.Snapshot(KEY, (), 0)
        self.lock = Lock()
        self.writes = 0

    def read(self, key):
        with self.lock:
            return self.value

    def unresolved_consume(self, key):
        # This pre-CONSUME fixture has no pending operation.
        return False

    def compare_and_swap(self, expected, proposed):
        with self.lock:
            if self.value != expected:
                return False
            if (proposed.key != expected.key or proposed.entries[:-1] != expected.entries
                    or proposed.event_watermark != expected.event_watermark + 1):
                return False
            self.value = proposed
            self.writes += 1
            return True


class Anchor(Authority):
    """Independent synthetic signer/CAS state, never reads ledger storage."""
    def __init__(self, clock, genesis):
        super().__init__("anchor-fixture", clock, gate.ANCHOR_DOMAIN)
        self.value = genesis.checkpoint()
        self.writes = 0
        self.lock = Lock()

    def latest(self, key, nonce):
        with self.lock:
            return self.signed(gate.anchor_fields(self.value, self.pin.authority_id, nonce))

    def publish(self, expected, proposed, nonce):
        with self.lock:
            if (self.value != expected or proposed["stream_id"] != expected["stream_id"]
                    or proposed["scope"] != expected["scope"]
                    or proposed["generation"] != expected["generation"]
                    or proposed["fencing_token"] != expected["fencing_token"]
                    or proposed["sequence"] != expected["sequence"] + 1
                    or proposed["event_watermark"] != expected["event_watermark"] + 1
                    or proposed["previous_tip_digest"] != expected["tip_digest"]
                    or proposed["previous_checkpoint_id"] != expected["checkpoint_id"]):
                raise gate.GateError("FIXTURE_ANCHOR_CAS_REFUSED")
            self.value = proposed
            self.writes += 1
            return self.signed(gate.anchor_fields(self.value, self.pin.authority_id, nonce, "PUBLISH"))


class Observer(Authority):
    """Independent synthetic event/attempt observer; never echoes caller state."""
    def __init__(self, clock, snapshot, attempt):
        super().__init__("freshness-fixture", clock, gate.FRESHNESS_DOMAIN)
        self.value, self.attempt = snapshot.checkpoint(), attempt

    def latest(self, attempt, nonce):
        return self.signed(gate.freshness_fields(self.value, self.attempt, self.pin.authority_id, nonce))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.store = MemoryLedger()
        self.anchor = Anchor(self.clock, self.store.value)
        self.observer = Observer(self.clock, self.store.value, ATTEMPT)
        self.policy = gate.Policy(self.anchor.pin, self.observer.pin, 600, 500)
        self.sha_clear = mock.Mock(return_value=True)

    def append(self, cmd=None, intake=lambda _: True):
        return gate.append_anchored(self.store, self.anchor, KEY, cmd or command(),
                                    intake, self.policy, self.clock)

    def activate(self):
        receipt = self.append()
        # The independent fixture observer catches up to the accepted lifecycle
        # event; a real source must derive this independently, not copy ledger.
        self.observer.value = self.store.value.checkpoint()
        return receipt

    def evaluate(self, attempt=ATTEMPT, policy=None, sha=None):
        return gate.evaluate_reference(self.store, self.anchor, self.observer, attempt,
                                       self.sha_clear if sha is None else sha,
                                       self.policy if policy is None else policy, self.clock)

    def assertDenied(self, result):
        self.assertFalse(result.eligible)
        self.assertIsNone(result.checkpoint_id)


class AnchoredAppendTests(Fixture):
    def test_exact_tip_cas_ancestry_and_post_readback(self):
        genesis = self.store.value.checkpoint()
        receipt = self.activate()
        tip = self.store.value.checkpoint()
        self.assertTrue(receipt.changed)
        self.assertEqual(receipt.sequence, 1)
        self.assertEqual(receipt.checkpoint_id, tip["checkpoint_id"])
        self.assertEqual(tip["previous_checkpoint_id"], genesis["checkpoint_id"])
        self.assertEqual(tip["previous_tip_digest"], genesis["tip_digest"])
        self.assertEqual(self.anchor.value, tip)
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 1))
        self.assertEqual(len(self.anchor.receipts), 3)  # pre, publish, post

    def test_replay_is_idempotent_only_after_current_anchor_confirmed(self):
        self.activate()
        replay = self.append()
        self.assertFalse(replay.changed)
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 1))

    def test_revoke_is_anchored_and_blocks_gate(self):
        self.activate()
        self.append(command("REVOKE", "event-2"))
        self.observer.value = self.store.value.checkpoint()
        self.assertEqual(self.anchor.value["sequence"], 2)
        self.assertDenied(self.evaluate())

    def test_revoke_before_authorize_never_resurrects(self):
        self.append(command("REVOKE", "event-2"))
        with self.assertRaises(ledger.LedgerError):
            self.append()
        self.assertEqual(self.store.writes, 1)

    def test_cross_scope_and_unverified_intake_never_write(self):
        for cmd, verify in ((command(scope=replace(SCOPE, pr_number=944)), lambda _: True),
                            (command(), lambda _: False), (command(), lambda _: 1)):
            with self.assertRaises(gate.GateError):
                self.append(cmd, verify)
        self.assertEqual((self.store.writes, self.anchor.writes), (0, 0))

    def test_old_local_snapshot_cannot_match_new_anchor(self):
        old = self.store.value
        self.activate()
        self.store.value = old
        with self.assertRaises(gate.GateError):
            self.append()
        self.assertEqual(self.store.writes, 1)

    def test_anchor_rollback_with_current_ledger_rejected(self):
        old = self.anchor.value
        self.activate()
        self.anchor.value = old
        with self.assertRaises(gate.GateError):
            self.append(command("REVOKE", "event-2"))
        self.assertEqual(self.store.writes, 1)

    def test_store_cas_failure_never_publishes(self):
        with mock.patch.object(self.store, "compare_and_swap", return_value=False), self.assertRaises(gate.GateError):
            self.append()
        self.assertEqual(self.anchor.writes, 0)

    def test_crash_after_ledger_commit_no_ack_or_auto_repair(self):
        with mock.patch.object(self.anchor, "publish", side_effect=OSError("lost anchor")), self.assertRaises(OSError):
            self.append()
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 0))
        self.assertDenied(self.evaluate())
        with self.assertRaises(gate.GateError):
            self.append()
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 0))

    def test_lost_publish_response_idempotent_after_exact_readback(self):
        original = self.anchor.publish
        def lost(*a):
            original(*a)
            raise OSError("response lost")
        with mock.patch.object(self.anchor, "publish", side_effect=lost), self.assertRaises(OSError):
            self.append()
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 1))
        self.assertFalse(self.append().changed)

    def test_signed_publish_wrong_checkpoint_does_not_ack(self):
        old = self.anchor.publish
        def false_confirmation(expected, proposed, nonce):
            old(expected, proposed, nonce)
            return self.anchor.signed(gate.anchor_fields(expected, self.anchor.pin.authority_id, nonce, "PUBLISH"))
        with mock.patch.object(self.anchor, "publish", side_effect=false_confirmation), self.assertRaises(gate.GateError):
            self.append()
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 1))

    def test_read_receipt_cannot_substitute_for_publish_receipt(self):
        old = self.anchor.publish
        def wrong_kind(expected, proposed, nonce):
            old(expected, proposed, nonce)
            return self.anchor.signed(gate.anchor_fields(proposed, self.anchor.pin.authority_id, nonce, "READ"))
        with mock.patch.object(self.anchor, "publish", side_effect=wrong_kind), self.assertRaises(gate.GateError):
            self.append()

    def test_two_competing_appends_only_one_commits_with_cas(self):
        barrier = Barrier(2, timeout=3)
        real_cas = self.store.compare_and_swap
        result, result_lock = [], Lock()
        def simultaneous(expected, proposed):
            barrier.wait()
            return real_cas(expected, proposed)
        def run(cmd):
            try:
                self.append(cmd)
                outcome = "confirmed"
            except Exception:
                outcome = "denied"
            with result_lock:
                result.append(outcome)
        with mock.patch.object(self.store, "compare_and_swap", side_effect=simultaneous):
            workers = [Thread(target=run, args=(c,)) for c in (command(), command("REVOKE", "event-2"))]
            for t in workers:
                t.start()
            for t in workers:
                t.join(5)
            self.assertTrue(all(not t.is_alive() for t in workers))
        self.assertCountEqual(result, ["confirmed", "denied"])
        self.assertEqual((self.store.writes, self.anchor.writes), (1, 1))
        self.assertEqual(self.store.value.checkpoint(), self.anchor.value)

    def test_intake_deadline_exhausted_before_any_write(self):
        def slow(_):
            self.clock.mono += 500
            return True
        with self.assertRaises(gate.GateError):
            self.append(intake=slow)
        self.assertEqual((self.store.writes, self.anchor.writes), (0, 0))

    def test_anchor_cas_rejects_competing_tip(self):
        new = self.store.value
        self.activate()
        with self.assertRaises(gate.GateError):
            self.anchor.publish(new.checkpoint(), self.store.value.checkpoint(), "d"*64)


class FreshnessGateTests(Fixture):
    def test_positive_is_reference_eligibility_only_and_two_fresh_reads(self):
        self.activate()
        result = self.evaluate()
        self.assertTrue(result.eligible)
        self.assertEqual(result.code, "REFERENCE_ELIGIBLE_ONLY")
        self.assertEqual(result.checkpoint_id, self.anchor.value["checkpoint_id"])
        self.assertEqual(self.sha_clear.call_count, 2)
        self.assertEqual(len(self.observer.receipts), 2)
        self.assertNotEqual(self.observer.receipts[0].body, self.observer.receipts[1].body)

    def test_no_authorization_never_eligible(self):
        self.assertDenied(self.evaluate())

    def test_unavailable_anchor_observer_or_store_denies(self):
        self.activate()
        for obj, attr in ((self.anchor, "latest"), (self.observer, "latest"), (self.store, "read")):
            with mock.patch.object(obj, attr, side_effect=OSError):
                self.assertDenied(self.evaluate())

    def test_stale_independent_observer_even_if_anchor_and_store_agree(self):
        self.append()  # independent observer remains at genesis
        self.assertDenied(self.evaluate())

    def test_anchor_and_ledger_rollback_detected_by_current_observer(self):
        self.activate()
        old, old_checkpoint = self.store.value, self.anchor.value
        self.append(command("REVOKE", "event-2"))
        self.observer.value = self.store.value.checkpoint()
        self.store.value, self.anchor.value = old, old_checkpoint
        self.assertDenied(self.evaluate())

    def test_pending_event_hold_draft_revoke_and_wrong_branch_deny(self):
        self.activate()
        for key, value in (("pending_events", True), ("operational_hold", "HOLD"),
                           ("draft", True), ("revocation_state", "UNKNOWN"),
                           ("pr_state", "CLOSED"), ("target_branch", "other")):
            self.observer.mutate = lambda data, k=key, v=value: dict(data, **{k: v})
            self.assertDenied(self.evaluate())

    def test_unknown_sha_marker_read_denies(self):
        self.activate()
        for value in (False, None, 1, "true"):
            self.assertDenied(self.evaluate(sha=lambda _: value))
        self.assertDenied(self.evaluate(sha=mock.Mock(side_effect=OSError("API unavailable"))))

    def test_second_sha_read_denies_late_revocation(self):
        self.activate()
        self.assertDenied(self.evaluate(sha=mock.Mock(side_effect=[True, False])))

    def test_latest_attempt_or_evaluator_mismatch_denies(self):
        self.activate()
        for attempt in (replace(ATTEMPT, run_id=801), replace(ATTEMPT, run_attempt=2),
                        replace(ATTEMPT, evaluator_sha="c"*40)):
            self.assertDenied(self.evaluate(attempt=attempt))

    def test_cross_scope_generation_fence_policy_denies(self):
        self.activate()
        for key in (replace(KEY, scope=replace(SCOPE, base_sha="c"*40)),
                    replace(KEY, generation=2), replace(KEY, fencing_token=2),
                    replace(KEY, policy_version="V2.1")):
            self.assertDenied(self.evaluate(attempt=replace(ATTEMPT, key=key)))

    def test_distinct_authority_key_pin_and_fingerprint_required(self):
        self.activate()
        for p in (replace(self.policy, freshness=self.anchor.pin),
                  replace(self.policy, anchor=replace(self.anchor.pin, fingerprint="f"*64)),
                  replace(self.policy, freshness=replace(self.observer.pin, authority_id=self.anchor.pin.authority_id)),
                  replace(self.policy, max_age_ms=0)):
            self.assertDenied(self.evaluate(policy=p))

    def test_invalid_signature_and_wrong_domain_denies(self):
        self.activate()
        good = self.anchor.receipts[-1]
        self.anchor.override = replace(good, signature=b"x"*64)
        self.assertDenied(self.evaluate())
        self.anchor.override = gate.SignedReceipt(good.body, self.anchor.key.sign(gate.FRESHNESS_DOMAIN + good.body))
        self.assertDenied(self.evaluate())

    def test_validly_signed_old_nonce_is_not_fresh(self):
        self.activate()
        self.anchor.override = self.anchor.receipts[-1]
        self.assertDenied(self.evaluate())
        self.anchor.override = None
        self.assertTrue(self.evaluate().eligible)
        self.observer.override = self.observer.receipts[-1]
        self.assertDenied(self.evaluate())

    def test_expired_future_and_overlong_receipts_deny(self):
        self.activate()
        for mutate in (lambda d: dict(d, expires_ms=self.clock.wall),
                       lambda d: dict(d, issued_ms=self.clock.wall + 1),
                       lambda d: dict(d, expires_ms=self.clock.wall + 601)):
            self.observer.mutate = mutate
            self.assertDenied(self.evaluate())

    def test_malformed_extra_fields_and_bool_integer_substitution_deny(self):
        self.activate()
        for mutate in (lambda d: dict(d, surprise="extra"),
                       lambda d: dict(d, checkpoint=dict(d["checkpoint"], generation=True)),
                       lambda d: dict(d, checkpoint=dict(d["checkpoint"], previous_checkpoint_id="f"*64))):
            self.anchor.mutate = mutate
            self.assertDenied(self.evaluate())

    def test_signed_noncanonical_and_duplicate_json_rejected(self):
        self.activate()
        original = self.anchor.latest
        for duplicate in (False, True):
            def modified(key, nonce):
                r = original(key, nonce)
                body = r.body + b" " if not duplicate else b'{"nonce":"duplicate",' + r.body[1:]
                return gate.SignedReceipt(body, self.anchor.key.sign(gate.ANCHOR_DOMAIN + body))
            with mock.patch.object(self.anchor, "latest", side_effect=modified):
                self.assertDenied(self.evaluate())

    def test_clock_rollback_and_deadline_expiry_deny(self):
        self.activate()
        for delta in (-1, 500):
            def move(sha):
                self.clock.mono += delta
                return True
            self.assertDenied(self.evaluate(sha=move))

    def test_change_during_final_recheck_denies(self):
        self.activate()
        old = self.store.value
        def change(sha):
            self.append(command("REVOKE", "event-2"))
            return True
        self.assertDenied(self.evaluate(sha=change))
        self.assertNotEqual(self.store.value, old)

    def test_stream_watermark_gap_and_cross_stream_history_denied(self):
        self.activate()
        original = self.store.value
        self.store.value = replace(original, event_watermark=2)
        self.assertDenied(self.evaluate())
        foreign = replace(SCOPE, authorization_id="FOREIGN-1")
        entries, _ = ledger.plan_append((), ledger.genesis(), command(scope=foreign),
                                         source_authenticated=True)
        self.store.value = replace(original, entries=entries)
        self.assertDenied(self.evaluate())

    def test_ledger_changes_after_two_valid_proofs_denies(self):
        self.activate()
        first = self.store.value
        self.store.value = first
        reads = [first, first, first, replace(first, event_watermark=2)]
        with mock.patch.object(self.store, "read", side_effect=reads):
            self.assertDenied(self.evaluate())

    def test_missing_clock_or_policy_fails_closed(self):
        self.activate()
        self.assertDenied(gate.evaluate_reference(self.store, self.anchor, self.observer, ATTEMPT,
                                                   self.sha_clear, self.policy, None))
        self.assertDenied(gate.evaluate_reference(self.store, self.anchor, self.observer, ATTEMPT,
                                                   self.sha_clear, None, self.clock))


if __name__ == "__main__":
    unittest.main()
