"""MERGED / MERGE_FAILED candidate: synthetic signatures, temporary files only."""
from dataclasses import replace
import unittest
from unittest import mock

from config import test_merge_authorization_consume as base
from config import test_merge_authorization_durable_store as store_tests
from config.test_merge_authorization_anchor_gate import KEY, SCOPE, Authority, command
from scripts import merge_authorization_anchor_gate as gate
from scripts import merge_authorization_consume as consume
from scripts import merge_authorization_ledger_model as ledger
from scripts import merge_authorization_outcome as outcome
from scripts import merge_authorization_submission as submission

MERGE = "e" * 40
MERGED = {"outcome": "MERGED", "reason_code": "CONFIRMED_BY_GITHUB", "attempt_settled": True,
          "merge_commit_sha": MERGE, "observed_base_sha": SCOPE.base_sha}
FAILED = {"outcome": "MERGE_FAILED", "reason_code": "REJECTED_BY_GITHUB", "attempt_settled": True,
          "merge_commit_sha": None, "observed_base_sha": None}


class Observer(Authority):
    """Independent double: signs its own view of the attempt, not the query."""
    def __init__(self, case, claim):
        super().__init__("consume-observer", case.clock, outcome.OUTCOME_DOMAIN)
        self.key, self.pin = case.observer.key, case.observer.pin
        self.case, self.claim, self.calls, self.change = case, claim, 0, {}
        self.view = outcome.Query(KEY, case.consumed.event_id, case.submission)

    def observe_outcome(self, query, lease, nonce):
        self.calls += 1
        body = outcome.observation_fields(
            self.view, self.case.store.value.checkpoint(), self.case.store.active,
            self.case.consumed.request_digest, self.pin.authority_id, nonce, self.claim)
        return self.signed(dict(body, **self.change))


class Fixture(store_tests.DurableFixture, base.Fixture):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.run_consume().code, "REFERENCE_CONSUMED_POST_ANCHORED_NO_SUBMISSION")
        self.consumed = consume._consume(self.store.value)
        # The store accepts an outcome only for a recorded submission intent.
        self.assertEqual(submission.record_intent(
            self.store, self.anchor, self.observer, self.request, "merge-key-001", self.sha_clear,
            self.policy, self.clock, lease_ms=400).code, "SUBMISSION_INTENT_RECORDED_NO_SUBMISSION")
        self.submission = self.store.submission_records(KEY)[0].submission_digest
        self.query = outcome.Query(KEY, self.consumed.event_id, self.submission)

    def record(self, claim=MERGED, query=None, observer=None, lease_ms=400):
        self.outcomes = observer or Observer(self, claim)
        result = outcome.record_outcome(self.store, self.anchor, self.outcomes, query or self.query,
                                        self.policy, self.clock, lease_ms=lease_ms)
        self.assertFalse(result.submission_authorized)
        return result.code

    def unchanged(self, code, *args, **kw):
        before = self.store.value
        self.assertEqual(self.record(*args, **kw), code)
        self.assertEqual(self.store.value, before)


class RecordTests(Fixture):
    def test_merged_is_recorded_anchored_and_final(self):
        self.assertEqual(self.record(), "MERGED_RECORDED")
        event = self.store.value.entries[-1].command
        self.assertEqual((self.state(), event.merge_commit_sha, event.submission_digest),
                         ("MERGED", MERGE, self.submission))
        self.assertEqual(self.anchor.value, self.store.value.checkpoint())
        code, receipts = self.store.journal[self.request.client_request_id]["incidents"][-1]
        self.assertEqual((code, consume.receipt_digest(receipts[0][1])),
                         ("OUTCOME_OBSERVATION", event.observation_digest))
        self.assertIsNone(self.store.active)

    def test_each_definitive_failure_is_recorded_and_final(self):
        self.assertEqual(self.record(dict(FAILED, reason_code="PR_CLOSED_UNMERGED")), "MERGE_FAILED_RECORDED")
        self.assertEqual(self.state(), "MERGE_FAILED")
        self.assertIsNone(self.store.value.entries[-1].command.merge_commit_sha)

    def test_final_state_is_reported_not_rewritten(self):
        for first, second, state in ((FAILED, MERGED, "MERGE_FAILED"),):
            self.record(first)
            self.unchanged("OUTCOME_ALREADY_" + state, second)
            self.assertEqual(self.outcomes.calls, 0)
        self.assertEqual(self.run_consume().code, "IDEMPOTENT_RECONCILE_ONLY")

    def test_merge_onto_another_base_is_recorded_and_raised_to_the_owner(self):
        self.assertEqual(self.record(dict(MERGED, observed_base_sha="d" * 40)), "MERGED_BASE_DRIFT_OWNER_REVIEW")
        self.assertEqual(self.state(), "MERGED")
        self.assertEqual(self.store.value.entries[-1].command.observed_base_sha, "d" * 40)


class RefusalTests(Fixture):
    def test_unknown_or_unsettled_never_becomes_a_failure(self):
        for claim in (dict(FAILED, outcome="UNKNOWN"), dict(FAILED, attempt_settled=False),
                      dict(MERGED, attempt_settled=False), dict(FAILED, attempt_settled=1)):
            self.unchanged("OUTCOME_UNKNOWN_RECONCILE_NO_REPLAY", claim)
        self.assertEqual(self.record(), "MERGED_RECORDED")  # later certainty is accepted

    def test_malformed_claims_change_nothing(self):
        for claim in (dict(FAILED, reason_code="TIMEOUT"), dict(FAILED, reason_code="CONFIRMED_BY_GITHUB"),
                      dict(MERGED, reason_code="REJECTED_BY_GITHUB"), dict(MERGED, merge_commit_sha=None),
                      dict(MERGED, observed_base_sha=None), dict(MERGED, merge_commit_sha=SCOPE.base_sha),
                      dict(FAILED, merge_commit_sha=MERGE), dict(FAILED, outcome="ACTIVE"),
                      dict(FAILED, outcome=["MERGED"]), dict(FAILED, reason_code=None)):
            with self.subTest(claim):
                self.unchanged("OUTCOME_DENIED_NO_CHANGE", claim)

    def test_observation_must_match_every_bound_field(self):
        for change in ({"observed_head_sha": "d" * 40}, {"pr_number": 1}, {"repository_id": 1},
                       {"target_branch": "dev"}, {"submission_digest": "6" * 64}, {"nonce": "0" * 64},
                       {"request_digest": "0" * 64}, {"consume_event_id": "consume-x"}, {"checkpoint": {}},
                       {"lease": {}}, {"authority_id": "other"}, {"schema": "MAE-FRESHNESS-V1"}, {"extra": 1}):
            with self.subTest(change):
                observer = Observer(self, MERGED)
                observer.change = change
                self.unchanged("OUTCOME_DENIED_NO_CHANGE", observer=observer)

    def test_wrong_signer_other_domain_or_no_answer(self):
        stranger, domain, silent = (Observer(self, MERGED) for _ in range(3))
        stranger.key = Authority("stranger", self.clock, b"x").key
        domain.domain = consume.OBSERVER_DOMAIN
        silent.observe_outcome = mock.Mock(side_effect=TimeoutError)
        for observer in (stranger, domain, silent):
            self.unchanged("OUTCOME_DENIED_NO_CHANGE", observer=observer)

    def test_query_must_name_the_exact_attempt(self):
        for query in (replace(self.query, consume_event_id="consume-x"), replace(self.query, submission_digest="6" * 64),
                      replace(self.query, submission_digest=None), replace(self.query, key=replace(KEY, generation=2))):
            self.unchanged("OUTCOME_DENIED_NO_CHANGE", query=query)

    def test_wrong_query_is_not_told_the_final_state(self):
        self.record()
        self.unchanged("OUTCOME_DENIED_NO_CHANGE", query=replace(self.query, consume_event_id="consume-x"))

    def test_expired_lease_or_old_anchor_changes_nothing(self):
        observer = Observer(self, MERGED)
        original = observer.observe_outcome

        def slow(*args):
            receipt = original(*args)
            self.clock.mono += 400
            return receipt
        observer.observe_outcome = slow
        before = self.store.value
        self.record(observer=observer)
        self.assertEqual(self.store.value, before)
        self.clock.mono += 400
        self.anchor.value = before.checkpoint() | {"sequence": 1}
        self.unchanged("OUTCOME_DENIED_NO_CHANGE")
        self.assertEqual(self.outcomes.calls, 0)

    def test_missing_evidence_record_prevents_the_append(self):
        with mock.patch.object(self.store, "record_incident_locked", return_value=False):
            self.unchanged("OUTCOME_DENIED_NO_CHANGE")

    def test_invalid_lease_policy(self):
        self.unchanged("INVALID_LEASE_POLICY", lease_ms=10**6)


class FailureTests(Fixture):
    def test_refused_append_and_uncertain_append(self):
        with mock.patch.object(self.store, "compare_and_swap_locked", return_value=False):
            self.unchanged("OUTCOME_DENIED_NO_CHANGE")
        original = self.store.compare_and_swap_locked

        def lost(*args, **kw):
            original(*args, **kw)
            raise TimeoutError
        with mock.patch.object(self.store, "compare_and_swap_locked", side_effect=lost):
            self.assertEqual(self.record(), "OUTCOME_COMMIT_UNCERTAIN_RECONCILE")
        self.unchanged("OUTCOME_ALREADY_MERGED")

    def test_failed_anchor_is_not_reported_as_recorded(self):
        with mock.patch.object(self.anchor, "publish", side_effect=OSError):
            self.assertEqual(self.record(), "OUTCOME_COMMITTED_ANCHOR_UNCONFIRMED")
        self.assertEqual(self.state(), "MERGED")
        self.assertFalse(consume.inspect_recovery(
            self.store, self.anchor, KEY, self.policy, self.clock).anchor_verified)

    def test_unconfirmed_release_hides_no_result_as_clean(self):
        for claim in (dict(FAILED, outcome="UNKNOWN"), MERGED):
            with mock.patch.object(self.store, "release", side_effect=OSError):
                self.assertEqual(self.record(claim), "LEASE_RELEASE_UNCONFIRMED_NO_REPLAY")
            self.clock.mono += 400


class LifecycleTests(Fixture):
    def append(self, event):
        entries, _ = ledger.plan_protocol_event(self.store.value.entries, self.store.value.anchor(), event)
        return gate.Snapshot(KEY, entries, len(entries)).validate()

    def event(self, **change):
        return replace(ledger.OutcomeEvent("outcome-1", "MERGE_FAILED", SCOPE, 1, 9, self.consumed.event_id,
                                           self.submission, "7" * 64, "REJECTED_BY_GITHUB"), **change)

    def test_model_binds_consume_generation_and_fence(self):
        self.append(self.event())
        for change in ({"related_event_id": "consume-x"}, {"generation": 2}, {"lease_fence": 1},
                       {"lease_fence": self.consumed.lease_fence - 1}):
            with self.subTest(change), self.assertRaises(ValueError):
                self.append(self.event(**change))

    def test_snapshot_gate_checks_outcome_generation_and_fence_itself(self):
        old = self.store.value
        for change in ({"generation": 2}, {"lease_fence": KEY.fencing_token}):
            event = self.event(**change)
            entry = ledger.Entry(3, old.anchor().digest, event, ledger._entry_digest(3, old.anchor().digest, event))
            self.refused("PROTOCOL_EVENT_FENCE_OR_GENERATION_MISMATCH",
                         gate.Snapshot(KEY, (*old.entries, entry), 3).validate)

    def test_outcome_needs_a_consume(self):
        first = self.store.value.entries[:1]
        with self.assertRaises(ledger.LedgerError):
            ledger.plan_protocol_event(first, ledger.Anchor(ledger.REPOSITORY_ID, 1, first[0].digest), self.event())

    def test_store_binds_the_outcome_to_the_current_fence(self):
        lease, old = self.lease(), self.store.value
        for fence, accepted in ((lease.fencing_token + 1, False), (lease.fencing_token, True)):
            self.assertIs(self.store.compare_and_swap_locked(
                lease, old, consume._plan(old, self.event(lease_fence=fence)),
                isolation=consume.SERIALIZABLE), accepted)

    def test_later_revoke_is_audit_only_and_quarantine_is_impossible(self):
        for claim in (MERGED,):
            self.record(claim)
            with self.assertRaises(ledger.LedgerError):
                self.owner_append(command("REVOKE", "event-2"))
            self.owner_append(command("REVOKE_REQUESTED_AFTER_CONSUME", "event-3"))
            self.assertEqual(self.state(), "MERGED")
        with self.assertRaises(ledger.LedgerError):
            self.append(ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, 99,
                                             self.consumed.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED"))

    def test_quarantined_attempt_cannot_become_merged(self):
        lease, old = self.lease(), self.store.value
        q = ledger.RecoveryEvent("quarantine-1", "QUARANTINE", SCOPE, 1, lease.fencing_token,
                                 self.consumed.event_id, "e" * 64, "EVIDENCE_UNCONFIRMED")
        self.assertTrue(self.store.compare_and_swap_locked(
            lease, old, consume._plan(old, q), isolation=consume.SERIALIZABLE))
        self.store.release(lease)
        self.anchor.value = self.store.value.checkpoint()  # only the state may stop it
        self.unchanged("OUTCOME_DENIED_NO_CHANGE")
        self.assertEqual(self.outcomes.calls, 0)
        with self.assertRaises(ledger.LedgerError):
            self.append(self.event(lease_fence=99))

    def successor(self):
        key = gate.StreamKey(replace(SCOPE, authorization_id="AUTH-TEST-2"), 2, 50, "V2.2")
        self.store.provision(key)
        return store_tests.GenerationTests.authorize(self, key, "event-201")

    def test_new_generation_after_failure(self):
        self.record(FAILED)
        self.assertTrue(self.successor())

    def test_no_new_generation_after_merge(self):
        self.record(MERGED)
        self.assertFalse(self.successor())


if __name__ == "__main__":
    unittest.main()
