"""Unit and negative tests for the isolated conditional-authorization model."""
from pathlib import Path
from unittest import TestCase
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import conditional_authorization as ca  # noqa: E402

PR = 943
HEAD = "a" * 40
BASE = "b" * 40
AUTH = "COND-TEST-001"
T0 = "2026-12-28T10:00:00Z"
T1 = "2026-12-28T10:05:00Z"
T2 = "2026-12-28T10:10:00Z"


def event(action, *, auth_id=AUTH, pr=PR, head=HEAD, base=BASE, cid=1,
          created=T0, updated=None, login=ca.DEFAULT_OWNER_LOGIN,
          association="OWNER", user_type="User", suffix="", user_id=ca.OWNER_USER_ID):
    body = ca.command(action, auth_id, pr, head, base) + suffix
    return {
        "id": cid, "body": body,
        "user": {"id": user_id, "login": login, "type": user_type},
        "author_association": association,
        "created_at": created, "updated_at": updated or created,
    }


def evidence(*, verified_at=T1, pr=PR, head=HEAD, base=BASE,
             contexts=None, **overrides):
    data = {
        "pr_number": pr, "head_sha": head, "base_sha": base,
        "verified_at": verified_at,
        "successful_contexts": list(ca.REQUIRED_CONTEXTS if contexts is None else contexts),
        "findings_resolved": True, "readiness_approved": True,
        "pre_activation_readback": True, "ruleset_verified": True,
    }
    data.update(overrides)
    return data


def evaluate(*args, **kwargs):
    """Treat fixture inventories as complete unless a test says otherwise."""
    kwargs.setdefault("comments_complete", True)
    return ca.evaluate(*args, **kwargs)


class ConditionalAuthorizationGrammarTests(TestCase):
    def test_strict_commands_format_exactly(self):
        for action, token in (("conditional", "CONDITIONAL"), ("activate", "ACTIVATE"), ("revoke", "REVOKE")):
            value = ca.command(action, AUTH, PR, HEAD, BASE)
            self.assertEqual(value, f"OWNER-AUTH-{token} {AUTH} PR #{PR} @ {HEAD} BASE @ {BASE}")

    def test_invalid_action_or_id_rejected(self):
        for action, auth_id in (("unknown", AUTH), ("conditional", "ab"), ("conditional", "bad id")):
            with self.assertRaises(ValueError):
                ca.command(action, auth_id, PR, HEAD, BASE)

    def test_invalid_pr_and_sha_rejected(self):
        with self.assertRaises(ValueError):
            ca.command("conditional", AUTH, 0, HEAD, BASE)
        with self.assertRaises(ValueError):
            ca.command("conditional", AUTH, PR, "A" * 40, BASE)
        with self.assertRaises(ValueError):
            ca.command("conditional", AUTH, PR, HEAD[:39], BASE)

    def test_extra_text_does_not_match_command(self):
        result = evaluate(PR, HEAD, BASE, [event("conditional", suffix=" please merge")])
        self.assertEqual(result.state, "NO_AUTHORIZATION")
        self.assertFalse(result.executable)


class ConditionalAuthorizationLifecycleTests(TestCase):
    def test_conditional_record_is_never_executable(self):
        result = evaluate(PR, HEAD, BASE, [event("conditional")])
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertFalse(result.executable)

    def test_activation_without_conditional_denies(self):
        result = evaluate(PR, HEAD, BASE, [event("activate", created=T2)], evidence())
        self.assertEqual(result.state, "NO_AUTHORIZATION")
        self.assertFalse(result.executable)

    def test_conditional_plus_activation_without_evidence_remains_conditional(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T2),
        ])
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertFalse(result.executable)

    def test_activation_with_all_prior_evidence_is_model_only(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T2),
        ], evidence(verified_at=T1))
        self.assertEqual(result.state, "ACTIVATION_ACCEPTED_MODEL_ONLY")
        self.assertFalse(result.executable)

    def test_evidence_arriving_after_activation_never_retroactively_activates(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T1),
        ], evidence(verified_at=T2))
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertFalse(result.executable)

    def test_all_pre_activation_contexts_are_required(self):
        for missing in ca.PRE_ACTIVATION_REQUIRED_CONTEXTS:
            contexts = set(ca.PRE_ACTIVATION_REQUIRED_CONTEXTS)
            contexts.remove(missing)
            result = evaluate(PR, HEAD, BASE, [
                event("conditional", cid=1, created=T0),
                event("activate", cid=2, created=T2),
            ], evidence(contexts=contexts))
            self.assertEqual(result.state, "CONDITIONAL_RECORDED", missing)
            self.assertFalse(result.executable, missing)

    def test_merge_authorization_is_post_activation_not_a_prerequisite(self):
        contexts = set(ca.PRE_ACTIVATION_REQUIRED_CONTEXTS)
        self.assertNotIn("merge-authorization", contexts)
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T2),
        ], evidence(contexts=contexts))
        self.assertEqual(result.state, "ACTIVATION_ACCEPTED_MODEL_ONLY")
        self.assertFalse(result.executable)

    def test_each_boolean_gate_is_required(self):
        for field in ("findings_resolved", "readiness_approved", "pre_activation_readback", "ruleset_verified"):
            result = evaluate(PR, HEAD, BASE, [
                event("conditional", cid=1, created=T0),
                event("activate", cid=2, created=T2),
            ], evidence(**{field: False}))
            self.assertEqual(result.state, "CONDITIONAL_RECORDED", field)
            self.assertFalse(result.executable, field)

    def test_evidence_must_match_exact_pr_head_and_base(self):
        for changes in ({"pr": PR + 1}, {"head": "c" * 40}, {"base": "d" * 40}):
            result = evaluate(PR, HEAD, BASE, [
                event("conditional", cid=1, created=T0),
                event("activate", cid=2, created=T2),
            ], evidence(**changes))
            self.assertEqual(result.state, "CONDITIONAL_RECORDED")
            self.assertFalse(result.executable)

    def test_revocation_overrides_prior_activation(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T1),
            event("revoke", cid=3, created=T2),
        ], evidence(verified_at=T0))
        self.assertEqual(result.state, "REVOKED")
        self.assertFalse(result.executable)

    def test_revocation_for_other_auth_id_does_not_revoke(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("revoke", auth_id="OTHER-001", cid=2, created=T1),
        ])
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertFalse(result.executable)

    def test_early_revocation_tombstone_blocks_later_registration(self):
        result = evaluate(PR, HEAD, BASE, [
            event("revoke", cid=1, created=T0),
            event("conditional", cid=2, created=T1),
        ])
        self.assertEqual(result.state, "NO_AUTHORIZATION")
        self.assertFalse(result.executable)

    def activated(self, *later):
        return evaluate(PR, HEAD, BASE, [event("conditional", created=T0, cid=1),
                                         event("activate", created=T1, cid=2), *later],
                        evidence(verified_at=T0)).state

    def test_same_login_with_another_account_id_is_not_the_owner(self):
        self.assertEqual(self.activated(), "ACTIVATION_ACCEPTED_MODEL_ONLY")
        for user_id in (1, None, True, str(ca.OWNER_USER_ID), float(ca.OWNER_USER_ID)):
            events = [event(a, created=t, cid=n, user_id=user_id)
                      for n, (a, t) in enumerate((("conditional", T0), ("activate", T1)), 1)]
            self.assertEqual(evaluate(PR, HEAD, BASE, events, evidence(verified_at=T0)).state, "NO_AUTHORIZATION")

    def test_imprecise_or_edited_revocation_still_revokes(self):
        revoke = lambda **kw: event("revoke", created=T2, cid=3, **kw)
        for later in (revoke(updated="2026-12-28T11:00:00Z"), revoke(base="c" * 40), revoke(head="c" * 40),
                      revoke(suffix=" please"), dict(revoke(), body=f"OWNER-AUTH-REVOKE PR #{PR}"),
                      dict(revoke(), body="OWNER-AUTH-REVOKE"), dict(revoke(), body=f"\nOWNER-AUTH-REVOKE\n{AUTH} PR #{PR}")):
            with self.subTest(body=later["body"]):
                self.assertEqual(self.activated(later), "REVOKED")

    def test_revocation_of_another_pr_or_by_a_stranger_does_not_apply(self):
        for later in (event("revoke", pr=PR + 1, created=T2, cid=3), event("revoke", login="x", user_id=1,
                                                                               association="NONE", created=T2, cid=3),
                      dict(event("revoke", created=T2, cid=3), body="We may OWNER-AUTH-REVOKE later")):
            self.assertEqual(self.activated(later), "ACTIVATION_ACCEPTED_MODEL_ONLY")

    def test_general_revocation_ends_known_ids_but_not_a_new_decision(self):
        general = dict(event("revoke", created=T2, cid=3), body=f"OWNER-AUTH-REVOKE PR #{PR}")
        late = "2026-12-28T10:20:00Z"
        self.assertEqual(self.activated(general, event("conditional", created=late, cid=4)), "REVOKED")
        self.assertEqual(self.activated(general, event("conditional", auth_id="COND-TEST-002", created=late, cid=4)),
                         "CONDITIONAL_RECORDED")

    def test_revoked_authorization_id_cannot_be_reused(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("revoke", cid=2, created=T1),
            event("conditional", cid=3, created=T2),
        ])
        self.assertEqual(result.state, "REVOKED")
        self.assertFalse(result.executable)

    def test_authorization_id_names_one_target_only(self):
        other = event("conditional", head="c" * 40, cid=1, created=T0)
        again = event("conditional", cid=3, created=T2)
        for between in ([], [dict(event("revoke", cid=2, created=T1), body=f"OWNER-AUTH-REVOKE PR #{PR}")]):
            with self.subTest(revoked=bool(between)):
                self.assertEqual(evaluate(PR, HEAD, BASE, [other, *between, again]).state, "NO_AUTHORIZATION")
        fresh = event("conditional", auth_id="COND-TEST-002", cid=3, created=T2)
        self.assertEqual(evaluate(PR, HEAD, BASE, [other, fresh]).state, "CONDITIONAL_RECORDED")
        self.assertEqual(evaluate(PR, HEAD, BASE, [event("conditional"), again]).state, "CONDITIONAL_RECORDED")

    def test_revocation_with_an_incomplete_owner_identity_still_counts(self):
        granted = [event("conditional", cid=1, created=T0), event("activate", cid=2, created=T1)]
        proof = evidence(verified_at=T0)
        self.assertEqual(evaluate(PR, HEAD, BASE, granted, proof).state, "ACTIVATION_ACCEPTED_MODEL_ONLY")
        for change in ({"user_type": None}, {"association": "NONE"}, {"login": "renamed"}, {"user_id": None}):
            with self.subTest(change):
                revoke = event("revoke", cid=3, created=T2, **change)
                self.assertEqual(evaluate(PR, HEAD, BASE, granted + [revoke], proof).state, "REVOKED")
                grant = event("conditional", cid=1, created=T0, **change)
                self.assertEqual(evaluate(PR, HEAD, BASE, [grant]).state, "NO_AUTHORIZATION")
        self.assertEqual(evaluate(PR, HEAD, BASE, granted + [dict(
            event("revoke", cid=3, created=T2, association="OWNER"), user=None)], proof).state, "REVOKED")

    def test_one_matching_owner_attribute_is_enough_to_revoke(self):
        nobody = {"login": "x", "user_id": 1, "association": "NONE"}
        own = event("conditional", cid=1, created=T0)["user"]
        for change, expected in (({}, "ACTIVATION_ACCEPTED_MODEL_ONLY"), ({"user_id": own["id"]}, "REVOKED"),
                                 ({"login": own["login"]}, "REVOKED"), ({"association": "OWNER"}, "REVOKED")):
            with self.subTest(change):
                self.assertEqual(self.activated(event("revoke", cid=3, created=T2, **(nobody | change))), expected)

    def test_new_conditional_record_does_not_inherit_old_activation(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T1),
            event("conditional", auth_id="COND-TEST-002", cid=3, created=T2),
        ], evidence(verified_at=T0))
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertEqual(result.auth_id, "COND-TEST-002")
        self.assertFalse(result.executable)


class ConditionalAuthorizationIdentityAndFailClosedTests(TestCase):
    def test_wrong_login_denies(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", login="attacker", association="COLLABORATOR")
        ])
        self.assertEqual(result.state, "NO_AUTHORIZATION")

    def test_owner_login_without_owner_association_denies(self):
        result = evaluate(PR, HEAD, BASE, [
            event("conditional", association="COLLABORATOR")
        ])
        self.assertEqual(result.state, "NO_AUTHORIZATION")

    def test_missing_user_type_denies(self):
        comment = event("conditional")
        del comment["user"]["type"]
        result = evaluate(PR, HEAD, BASE, [comment])
        self.assertEqual(result.state, "NO_AUTHORIZATION")
        self.assertFalse(result.executable)

    def test_duplicate_comment_ids_make_inventory_indeterminate(self):
        first = event("conditional", cid=7, created=T0)
        second = event("activate", cid=7, created=T1)
        result = evaluate(PR, HEAD, BASE, [first, second], evidence(verified_at=T0))
        self.assertEqual(result.state, "INDETERMINATE")
        self.assertFalse(result.executable)

    def test_bot_denies(self):
        result = evaluate(PR, HEAD, BASE, [event("conditional", user_type="Bot")])
        self.assertEqual(result.state, "NO_AUTHORIZATION")

    def test_edited_command_denies(self):
        result = evaluate(PR, HEAD, BASE, [event("conditional", updated=T1)])
        self.assertEqual(result.state, "NO_AUTHORIZATION")

    def test_wrong_pr_or_sha_denies(self):
        result = evaluate(PR, HEAD, BASE, [event("conditional", pr=PR + 1)])
        self.assertEqual(result.state, "NO_AUTHORIZATION")
        result = evaluate(PR, HEAD, BASE, [event("conditional", head="c" * 40)])
        self.assertEqual(result.state, "NO_AUTHORIZATION")

    def test_malformed_comment_inventory_is_indeterminate(self):
        result = evaluate(PR, HEAD, BASE, [{"id": 1, "body": "bad"}])
        self.assertEqual(result.state, "INDETERMINATE")
        self.assertFalse(result.executable)

    def test_incomplete_comment_inventory_is_indeterminate(self):
        comments = [
            event("conditional", cid=1, created=T0),
            event("activate", cid=2, created=T2),
        ]
        # The public evaluator defaults to an unverified inventory.
        result = ca.evaluate(PR, HEAD, BASE, comments, evidence(verified_at=T1))
        self.assertEqual(result.state, "INDETERMINATE")
        self.assertFalse(result.executable)
        # Explicitly false completeness must fail identically.
        result = evaluate(PR, HEAD, BASE, comments, comments_complete=False,
                          gate_evidence=evidence(verified_at=T1))
        self.assertEqual(result.state, "INDETERMINATE")
        self.assertFalse(result.executable)

    def test_invalid_inputs_deny(self):
        self.assertEqual(evaluate(0, HEAD, BASE, []).state, "INVALID")
        self.assertEqual(evaluate(PR, "bad", BASE, []).state, "INVALID")
        self.assertEqual(evaluate(PR, HEAD, BASE, None).state, "INDETERMINATE")

    def test_legacy_merge_token_is_not_a_conditional_command(self):
        legacy = f"OWNER-AUTH-MERGE LEGACY-001 PR #{PR} @ {HEAD} BASE @ {BASE}"
        result = evaluate(PR, HEAD, BASE, [event("conditional", cid=1, created=T0),
                                              {**event("conditional", cid=2, created=T1), "body": legacy}])
        self.assertEqual(result.state, "CONDITIONAL_RECORDED")
        self.assertFalse(result.executable)
