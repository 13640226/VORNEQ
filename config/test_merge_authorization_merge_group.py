"""Mocked acceptance tests for the fail-closed merge-group evaluator."""
import importlib.util
import json
import sys
from pathlib import Path
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

for name in ("merge_authorization", "merge_authorization_merge_group"):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)

mg = sys.modules["merge_authorization_merge_group"]
OWNER = "13640226"
OWNER_ID = 199411505
PR = 701
HEAD = "a" * 40
BASE = "b" * 40
GROUP = "d" * 40
T0 = "2026-12-01T00:00:00Z"


def authorization():
    return [{
        "id": 1,
        "body": f"OWNER-AUTH-MERGE TEST-MG-01 PR #{PR} @ {HEAD} BASE @ {BASE}",
        "user": {"login": OWNER, "type": "User", "id": OWNER_ID},
        "author_association": "OWNER",
        "created_at": T0,
        "updated_at": T0,
    }]


def event():
    return {
        "action": "checks_requested",
        "merge_group": {
            "head_sha": GROUP,
            "base_sha": BASE,
            "base_ref": "refs/heads/main",
            "head_ref": f"refs/heads/gh-readonly-queue/main/pr-{PR}-{HEAD[:12]}",
        },
    }


def pr(head=HEAD, base=BASE, state="open", draft=False):
    return {
        "number": PR, "state": state, "draft": draft,
        "head": {"sha": head}, "base": {"ref": "main", "sha": base},
    }


def queue_member(head=HEAD, number=PR, queue_state="AWAITING_CHECKS"):
    return {"position": 1, "solo": False, "number": number, "state": "OPEN",
            "queue_state": queue_state, "draft": False, "head_sha": head,
            "base_ref": "main", "base_sha": BASE}


def inventory(head=HEAD, number=PR):
    return [{"number": number, "state": "open", "head": {"sha": head},
             "base": {"ref": "main", "sha": BASE}}]


class MergeGroupEvaluatorTests(TestCase):
    def client(self):
        client = mock.Mock()
        client.pull_request.return_value = pr()
        client.issue_comments.return_value = authorization()
        client.open_pulls.return_value = inventory()
        client.merge_queue_members.return_value = [queue_member()]
        return client

    def test_main_denies_evaluator_sha_mismatch_before_evaluation(self):
        payload = event()
        env = {
            "GITHUB_TOKEN": "synthetic",
            "GITHUB_REPOSITORY": "o/r",
            "GITHUB_EVENT_PATH": "event.json",
            "GITHUB_SHA": GROUP,
            "MERGE_AUTH_EVALUATOR_SHA": "e" * 40,
        }
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(payload))):
            self.assertEqual(mg.main(), 1)

    def test_valid_group_passes_and_returns_synthetic_sha(self):
        client = self.client()
        sha, reason, member_heads = mg.evaluate(event(), client)
        self.assertEqual(sha, GROUP)
        self.assertIn("1 PR", reason)
        self.assertEqual(client.pull_request.call_count, 3)
        self.assertEqual(client.open_pulls.call_count, 1)
        self.assertEqual(client.issue_comments.call_count, 3)
        self.assertEqual(client.merge_queue_members.call_count, 2)
        self.assertEqual(member_heads, (HEAD,))
        client.merge_queue_members.assert_called_with(PR)

    def test_group_rejects_owner_identity_mismatch(self):
        for user_id in (None, "199411505", 123456789, True):
            with self.subTest(user_id=user_id):
                client = self.client()
                records = authorization()
                records[0]["user"]["id"] = user_id
                client.issue_comments.return_value = records
                with self.assertRaises(RuntimeError):
                    mg.evaluate(event(), client)

    def test_two_member_group_allows_each_independent_authorization(self):
        client = self.client()
        other_number = PR - 1
        other_head = "e" * 40
        members = [
            {"position": 1, "solo": False, "number": other_number,
             "state": "OPEN", "queue_state": "QUEUED", "draft": False,
             "head_sha": other_head, "base_ref": "main", "base_sha": BASE},
            {"position": 2, "solo": False, "number": PR,
             "state": "OPEN", "queue_state": "AWAITING_CHECKS", "draft": False,
             "head_sha": HEAD, "base_ref": "main", "base_sha": BASE},
        ]
        other_pr = {
            "number": other_number, "state": "open", "draft": False,
            "head": {"sha": other_head}, "base": {"ref": "main", "sha": BASE},
        }
        target_pr = pr()
        def auth_for(number, head, cid):
            return [{
                "id": cid,
                "body": f"OWNER-AUTH-MERGE TEST-MG-{number} PR #{number} @ {head} BASE @ {BASE}",
                "user": {"login": OWNER, "type": "User", "id": OWNER_ID},
                "author_association": "OWNER",
                "created_at": T0,
                "updated_at": T0,
            }]
        client.merge_queue_members.side_effect = [members, members]
        client.pull_request.side_effect = [
            other_pr, target_pr, other_pr, target_pr, other_pr, target_pr,
        ]
        client.issue_comments.side_effect = [
            auth_for(other_number, other_head, 10), auth_for(PR, HEAD, 11),
            auth_for(other_number, other_head, 10), auth_for(PR, HEAD, 11),
            auth_for(other_number, other_head, 10), auth_for(PR, HEAD, 11),
        ]
        client.open_pulls.return_value = inventory() + [
            {"number": other_number, "state": "open",
             "head": {"sha": other_head}, "base": {"ref": "main", "sha": BASE}},
        ]
        sha, reason, member_heads = mg.evaluate(event(), client)
        self.assertEqual(sha, GROUP)
        self.assertIn("2 PR(s)", reason)
        self.assertEqual(client.pull_request.call_count, 6)
        self.assertEqual(client.issue_comments.call_count, 6)
        self.assertEqual(client.merge_queue_members.call_count, 2)
        self.assertEqual(member_heads, (other_head, HEAD))
        self.assertIn(mock.call(other_head), client.require_sha_not_revoked.call_args_list)
        self.assertIn(mock.call(HEAD), client.require_sha_not_revoked.call_args_list)

    def test_two_member_group_denies_when_non_target_member_lacks_authorization(self):
        client = self.client()
        other_number = PR - 1
        other_head = "e" * 40
        members = [
            {"position": 1, "solo": False, "number": other_number,
             "state": "OPEN", "queue_state": "QUEUED", "draft": False,
             "head_sha": other_head, "base_ref": "main", "base_sha": BASE},
            {"position": 2, "solo": False, "number": PR,
             "state": "OPEN", "queue_state": "AWAITING_CHECKS", "draft": False,
             "head_sha": HEAD, "base_ref": "main", "base_sha": BASE},
        ]
        other_pr = {
            "number": other_number, "state": "open", "draft": False,
            "head": {"sha": other_head}, "base": {"ref": "main", "sha": BASE},
        }
        client.merge_queue_members.return_value = members
        client.pull_request.side_effect = [other_pr]
        client.issue_comments.return_value = []
        with self.assertRaisesRegex(RuntimeError, f"PR #{other_number} authorization denied"):
            mg.evaluate(event(), client)

    def test_graphql_queue_membership_is_complete_and_ordered(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")
        payload = {
            "repository": {
                "pullRequest": {
                    "mergeQueueEntry": {
                        "position": 1,
                        "solo": False,
                        "state": "AWAITING_CHECKS",
                        "mergeQueue": {
                            "entries": {
                                "nodes": [{
                                    "position": 1,
                                    "solo": False,
                                    "state": "AWAITING_CHECKS",
                                    "pullRequest": {
                                        "number": PR,
                                        "state": "OPEN",
                                        "isDraft": False,
                                        "headRefOid": HEAD,
                                        "baseRefName": "main",
                                        "baseRefOid": BASE,
                                    },
                                }],
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                            }
                        },
                    }
                }
            }
        }
        with mock.patch.object(client, "_graphql", return_value=payload):
            members = client.merge_queue_members(PR)
        self.assertEqual([item["number"] for item in members], [PR])
        self.assertEqual(members[0]["head_sha"], HEAD)
        self.assertEqual(members[0]["queue_state"], "AWAITING_CHECKS")

    def test_graphql_queue_pagination_and_entry_state_are_validated(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")

        def node(position, number, queue_state="QUEUED"):
            return {
                "position": position, "solo": False, "state": queue_state,
                "pullRequest": {
                    "number": number, "state": "OPEN", "isDraft": False,
                    "headRefOid": HEAD if number == PR else "c" * 40,
                    "baseRefName": "main", "baseRefOid": BASE,
                },
            }

        def page(nodes, has_next, cursor):
            return {"repository": {"pullRequest": {"mergeQueueEntry": {
                "position": 2, "solo": False, "state": "QUEUED",
                "mergeQueue": {"entries": {
                    "nodes": nodes,
                    "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
                }},
            }}}}

        with mock.patch.object(client, "_graphql", side_effect=[
            page([node(1, PR + 1)], True, "cursor-1"),
            page([node(2, PR)], False, None),
        ]) as graphql:
            members = client.merge_queue_members(PR)
        self.assertEqual([item["position"] for item in members], [1, 2])
        self.assertEqual([item["queue_state"] for item in members], ["QUEUED", "QUEUED"])
        self.assertEqual(graphql.call_count, 2)
        self.assertEqual(graphql.call_args_list[1].args[1]["after"], "cursor-1")

    def test_graphql_target_state_change_during_pagination_fails_closed(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")

        def page(target_state, node_state, position, number, has_next, cursor):
            return {"repository": {"pullRequest": {"mergeQueueEntry": {
                "position": 2, "solo": False, "state": target_state,
                "mergeQueue": {"entries": {
                    "nodes": [{
                        "position": position, "solo": False, "state": node_state,
                        "pullRequest": {
                            "number": number, "state": "OPEN", "isDraft": False,
                            "headRefOid": HEAD if number == PR else "c" * 40,
                            "baseRefName": "main", "baseRefOid": BASE,
                        },
                    }],
                    "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
                }},
            }}}}

        with mock.patch.object(client, "_graphql", side_effect=[
            page("QUEUED", "QUEUED", 1, PR + 1, True, "cursor-1"),
            page("MERGEABLE", "MERGEABLE", 2, PR, False, None),
        ]):
            with self.assertRaisesRegex(RuntimeError, "target state changed during pagination"):
                client.merge_queue_members(PR)

    def test_all_documented_nonterminal_queue_states_are_accepted(self):
        for state in ("AWAITING_CHECKS", "QUEUED", "MERGEABLE"):
            with self.subTest(queue_state=state):
                client = self.client()
                member = queue_member(queue_state=state)
                client.merge_queue_members.side_effect = [[member], [member]]
                sha, _, _ = mg.evaluate(event(), client)
                self.assertEqual(sha, GROUP)

    def test_graphql_unknown_or_ineligible_entry_state_fails_closed(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")
        payload = {
            "repository": {"pullRequest": {"mergeQueueEntry": {
                "position": 1, "solo": False, "state": "QUEUED",
                "mergeQueue": {"entries": {
                    "nodes": [{
                        "position": 1, "solo": False, "state": "LOCKED",
                        "pullRequest": {
                            "number": PR, "state": "OPEN", "isDraft": False,
                            "headRefOid": HEAD, "baseRefName": "main", "baseRefOid": BASE,
                        },
                    }],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }},
            }}}
        }
        with mock.patch.object(client, "_graphql", return_value=payload):
            with self.assertRaisesRegex(RuntimeError, "entry state unavailable or ineligible"):
                client.merge_queue_members(PR)

    def test_graphql_target_solo_must_be_explicit_boolean_false(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")
        payload = {
            "repository": {"pullRequest": {"mergeQueueEntry": {
                "position": 1, "solo": False, "state": "AWAITING_CHECKS",
                "mergeQueue": {"entries": {
                    "nodes": [{
                        "position": 1, "solo": False, "state": "AWAITING_CHECKS",
                        "pullRequest": {
                            "number": PR, "state": "OPEN", "isDraft": False,
                            "headRefOid": HEAD, "baseRefName": "main", "baseRefOid": BASE,
                        },
                    }],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }},
            }}}
        }
        for invalid_solo in (True, None, 0, "false"):
            with self.subTest(target_solo=invalid_solo):
                candidate = json.loads(json.dumps(payload))
                candidate["repository"]["pullRequest"]["mergeQueueEntry"]["solo"] = invalid_solo
                with mock.patch.object(client, "_graphql", return_value=candidate):
                    with self.assertRaisesRegex(RuntimeError, "target merge-queue entry is solo"):
                        client.merge_queue_members(PR)

        missing = json.loads(json.dumps(payload))
        del missing["repository"]["pullRequest"]["mergeQueueEntry"]["solo"]
        with mock.patch.object(client, "_graphql", return_value=missing):
            with self.assertRaisesRegex(RuntimeError, "target merge-queue entry is solo"):
                client.merge_queue_members(PR)

    def test_graphql_missing_target_entry_state_fails_closed(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")
        payload = {"repository": {"pullRequest": {"mergeQueueEntry": {
            "position": 1, "solo": False, "state": None,
            "mergeQueue": {"entries": {
                "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None},
            }},
        }}}}
        with mock.patch.object(client, "_graphql", return_value=payload):
            with self.assertRaisesRegex(RuntimeError, "target merge-queue entry state"):
                client.merge_queue_members(PR)

    def test_graphql_missing_queue_entry_fails_closed(self):
        client = sys.modules["merge_authorization"].GitHubClient("token", "owner/repo")
        with mock.patch.object(client, "_graphql", return_value={"repository": {"pullRequest": {"mergeQueueEntry": None}}}):
            with self.assertRaisesRegex(RuntimeError, "no readable merge-queue entry"):
                client.merge_queue_members(PR)

    def test_invalid_action_fails_closed(self):
        with self.assertRaises(RuntimeError):
            mg.evaluate({"action": "completed", "merge_group": {}}, self.client())

    def test_non_main_group_fails_closed(self):
        payload = event()
        payload["merge_group"]["base_ref"] = "refs/heads/release"
        with self.assertRaises(RuntimeError):
            mg.evaluate(payload, self.client())

    def test_group_base_mismatch_fails_closed(self):
        client = self.client()
        client.pull_request.return_value = pr(base="c" * 40)
        with self.assertRaises(RuntimeError):
            mg.evaluate(event(), client)

    def test_member_authorized_for_another_base_fails_closed(self):
        # The owner grant is valid for the PR base, but the group sits on another base.
        other = "c" * 40
        client = self.client()
        client.pull_request.return_value = pr(base=other)
        records = authorization()
        records[0]["body"] = records[0]["body"].replace(BASE, other)
        client.issue_comments.return_value = records
        with self.assertRaisesRegex(RuntimeError, "changed or is not eligible"):
            mg.evaluate(event(), client)

    def test_queue_entry_on_another_base_fails_closed(self):
        client = self.client()
        member = queue_member()
        member["base_sha"] = "c" * 40
        client.merge_queue_members.return_value = [member]
        with self.assertRaisesRegex(RuntimeError, "queue entry is stale or ineligible"):
            mg.evaluate(event(), client)

    def test_queue_membership_change_at_final_readback_fails_closed(self):
        client = self.client()
        extra = queue_member(head="e" * 40, number=PR + 1)
        extra["position"] = 1
        target = queue_member(queue_state="MERGEABLE")
        target["position"] = 2
        client.merge_queue_members.side_effect = [
            [queue_member()], [extra, target],
        ]
        with self.assertRaisesRegex(RuntimeError, "membership changed"):
            mg.evaluate(event(), client)

    def test_unknown_or_ineligible_queue_state_fails_closed(self):
        for state in ("LOCKED", "UNMERGEABLE", "UNKNOWN", None):
            with self.subTest(queue_state=state):
                client = self.client()
                client.merge_queue_members.return_value = [queue_member(queue_state=state)]
                with self.assertRaisesRegex(RuntimeError, "queue entry is stale or ineligible"):
                    mg.evaluate(event(), client)

    def test_shared_head_in_final_inventory_fails_closed(self):
        client = self.client()
        client.open_pulls.return_value = inventory() + [
            {"number": PR + 1, "state": "open", "head": {"sha": HEAD},
             "base": {"ref": "develop", "sha": BASE}}
        ]
        with self.assertRaisesRegex(RuntimeError, "final uniqueness"):
            mg.evaluate(event(), client)

    def test_pr_head_changes_after_final_inventory_fails_closed(self):
        client = self.client()
        client.pull_request.side_effect = [pr(), pr(), pr(head="e" * 40)]
        with self.assertRaisesRegex(RuntimeError, "changed after final inventory"):
            mg.evaluate(event(), client)

    def test_owner_revocation_at_final_gate_fails_closed(self):
        client = self.client()
        revoke = [{
            "id": 2,
            "body": f"OWNER-AUTH-REVOKE PR #{PR}",
            "user": {"login": OWNER, "type": "User", "id": OWNER_ID},
            "author_association": "OWNER",
            "created_at": "2026-12-01T00:01:00Z",
            "updated_at": "2026-12-01T00:01:00Z",
        }]
        client.issue_comments.side_effect = [authorization(), authorization(), revoke]
        with self.assertRaisesRegex(RuntimeError, "authorization changed at final gate"):
            mg.evaluate(event(), client)

    def test_draft_member_fails_closed(self):
        client = self.client()
        client.pull_request.return_value = pr(draft=True)
        with self.assertRaisesRegex(RuntimeError, "not eligible"):
            mg.evaluate(event(), client)

    def test_duplicate_member_number_fails_closed(self):
        client = self.client()
        client.merge_queue_members.return_value = [queue_member(), queue_member()]
        with self.assertRaisesRegex(RuntimeError, "duplicate PR"):
            mg.evaluate(event(), client)

    def test_incomplete_inventory_fails_closed(self):
        client = self.client()
        client.open_pulls.return_value = [{"number": PR, "state": "open", "head": None}]
        with self.assertRaisesRegex(RuntimeError, "final uniqueness"):
            mg.evaluate(event(), client)


class MergeGroupWorkflowIdentityTests(TestCase):
    def fixture(self):
        ma = sys.modules["merge_authorization"]
        repo = {"id": ma.REPOSITORY_ID, "full_name": ma.REPOSITORY_NAME}
        payload = event()
        payload["repository"] = repo
        env = {
            "GITHUB_TOKEN": "synthetic", "GITHUB_REPOSITORY": ma.REPOSITORY_NAME,
            "GITHUB_EVENT_PATH": "event.json", "GITHUB_SHA": GROUP,
            "MERGE_AUTH_EVALUATOR_SHA": BASE, "MERGE_AUTH_TARGET_PR": str(PR),
            "MERGE_AUTH_TARGET_HEAD_SHA": GROUP, "MERGE_AUTH_TARGET_BASE_SHA": BASE,
            "GITHUB_REPOSITORY_ID": str(ma.REPOSITORY_ID), "GITHUB_RUN_ID": "999",
            "GITHUB_RUN_ATTEMPT": "2", "GITHUB_EVENT_NAME": "merge_group",
            "GITHUB_WORKFLOW_SHA": BASE, "GITHUB_WORKFLOW_REF": ma.WORKFLOW_REF,
        }
        for key in ("REPOSITORY_ID", "RUN_ID", "RUN_ATTEMPT", "EVENT_NAME", "WORKFLOW_SHA", "WORKFLOW_REF"):
            env["MERGE_AUTH_" + key] = env["GITHUB_" + key]
        client = mock.Mock()
        client.pull_request.return_value = pr()
        client.pull_request.return_value["head"]["repo"] = repo
        client.pull_request.return_value["base"]["repo"] = repo
        client.issue_comments.return_value = authorization()
        client.open_pulls.return_value = inventory()
        client.merge_queue_members.return_value = [queue_member()]
        client.workflow_run_attempt.return_value = {"id": 999, "run_attempt": 2, "event": "merge_group",
            "repository": repo, "workflow_id": ma.WORKFLOW_ID, "path": ma.WORKFLOW_PATH, "head_sha": GROUP}
        return env, payload, client

    def execute(self, env, payload, client):
        with mock.patch.dict("os.environ", env, clear=True), mock.patch.object(mg, "read_event", return_value=payload), mock.patch.object(mg, "GitHubClient", return_value=client):
            return mg.main()

    def test_group_attempt_and_member_bound_before_success(self):
        env, payload, client = self.fixture()
        self.assertEqual(self.execute(env, payload, client), 0)
        self.assertEqual(client.workflow_run_attempt.call_count, 2)
        client.workflow_run_attempt.assert_called_with(999, 2)
        client.set_status.assert_called_once_with(GROUP, "success", "authorized merge group with 1 PR(s)")

    def test_m03_group_pending_precedes_member_reads(self):
        env, payload, client = self.fixture()
        self.assertEqual(self.execute(env, payload, client), 0)
        names = [c[0] for c in client.mock_calls]
        self.assertLess(names.index("begin_evaluation"), names.index("merge_queue_members"))
        client.begin_evaluation.assert_called_once_with(GROUP)

    def test_m03_group_pending_failure_never_evaluates_or_allows(self):
        env, payload, client = self.fixture()
        client.begin_evaluation.side_effect = RuntimeError("unconfirmed pending")
        self.assertEqual(self.execute(env, payload, client), 1)
        client.merge_queue_members.assert_not_called()
        client.set_status.assert_called_once_with(GROUP, "failure", "merge-group authorization denied (fail-closed)")

    def test_s06_group_revoked_member_or_synthetic_head_denies(self):
        for revoked in (HEAD, GROUP):
            env, payload, client = self.fixture()
            def check(sha):
                if sha == revoked:
                    raise RuntimeError("revoked")
            client.require_sha_not_revoked.side_effect = check
            self.assertEqual(self.execute(env, payload, client), 1)
            client.set_status.assert_called_once_with(GROUP, "failure", "merge-group authorization denied (fail-closed)")

    def test_s06_group_post_success_revocation_attempts_failure(self):
        env, payload, client = self.fixture()
        client.require_sha_not_revoked.side_effect = [None, None, None, None, RuntimeError("revoked")]
        self.assertEqual(self.execute(env, payload, client), 1)
        self.assertEqual([call.args[1] for call in client.set_status.call_args_list], ["success", "failure"])
        self.assertEqual(client.require_sha_not_revoked.call_args_list,
                         [mock.call(GROUP), mock.call(HEAD), mock.call(HEAD), mock.call(GROUP), mock.call(HEAD)])

    def test_group_wrong_run_event_no_status(self):
        env, payload, client = self.fixture()
        client.workflow_run_attempt.return_value["event"] = "issue_comment"
        self.assertEqual(self.execute(env, payload, client), 1)
        client.set_status.assert_not_called()

    def test_group_wrong_target_number_no_status(self):
        env, payload, client = self.fixture()
        env["MERGE_AUTH_TARGET_PR"] = str(PR+1)
        self.assertEqual(self.execute(env, payload, client), 1)
        client.set_status.assert_not_called()

    def test_group_non_base_workflow_no_status(self):
        env, payload, client = self.fixture()
        env["GITHUB_WORKFLOW_SHA"] = env["MERGE_AUTH_WORKFLOW_SHA"] = GROUP
        self.assertEqual(self.execute(env, payload, client), 1)
        client.set_status.assert_not_called()

    def test_group_foreign_member_repo_denies(self):
        env, payload, client = self.fixture()
        client.pull_request.return_value["head"]["repo"] = {"id": 42}
        self.assertEqual(self.execute(env, payload, client), 1)
        client.set_status.assert_called_once_with(GROUP, "failure", "merge-group authorization denied (fail-closed)")

    def test_group_attempt_changes_before_publish(self):
        env, payload, client = self.fixture()
        run = client.workflow_run_attempt.return_value
        client.workflow_run_attempt.side_effect = [run, dict(run, run_attempt=3)]
        self.assertEqual(self.execute(env, payload, client), 1)
        client.set_status.assert_called_once_with(GROUP, "failure", "merge-group authorization denied (fail-closed)")


if __name__ == "__main__":
    import unittest
    unittest.main()
