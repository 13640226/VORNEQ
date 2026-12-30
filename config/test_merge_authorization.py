"""Acceptance tests T1-T9 for scripts/merge_authorization.py (GOV_BREACH_01)."""

import importlib.util
import sys
import urllib.error
from pathlib import Path
from unittest import TestCase, mock

_PATH = Path(__file__).resolve().parent.parent / "scripts" / "merge_authorization.py"
_SPEC = importlib.util.spec_from_file_location("vorneq_merge_authorization", _PATH)
ma = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ma
_SPEC.loader.exec_module(ma)

OWNER = "13640226"
OWNER_ID = 199411505
OTHER_ID = 123456789
PR = 600
HEAD = "a" * 40
BASE = "c" * 40
OLD = "b" * 40
T0 = "2026-11-05T01:00:00Z"
T1 = "2026-11-05T01:05:00Z"


def comment(body, *, cid=1, login=OWNER, assoc="OWNER", created=T0, updated=None, user_type="User", user_id=OWNER_ID):
    return {
        "id": cid,
        "body": body,
        "user": {"login": login, "type": user_type, "id": user_id},
        "author_association": assoc,
        "created_at": created,
        "updated_at": updated or created,
    }


def auth(sha=HEAD, pr=PR, auth_id="OWNER-AUTH-MERGE-TEST-01"):
    return f"OWNER-AUTH-MERGE {auth_id} PR #{pr} @ {sha} BASE @ {BASE}"


class MergeAuthorizationDecisionTests(TestCase):
    def test_t1_no_authorization_denies(self):
        d = ma.decide(PR, HEAD, BASE, [comment("LGTM")])
        self.assertFalse(d.allowed)

    def test_t1_empty_comment_list_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, []).allowed)

    def test_t2_valid_authorization_allows(self):
        d = ma.decide(PR, HEAD, BASE, [comment(auth())])
        self.assertTrue(d.allowed)
        self.assertEqual(d.auth_id, "OWNER-AUTH-MERGE-TEST-01")

    def test_t3_authorization_for_old_sha_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(sha=OLD))]).allowed)

    def test_t4_other_account_denies(self):
        c = comment(auth(), login="hamidrezaasadian7-boop", assoc="COLLABORATOR", user_id=OTHER_ID)
        self.assertFalse(ma.decide(PR, HEAD, BASE, [c]).allowed)

    def test_t4_owner_login_without_owner_association_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(), assoc="COLLABORATOR")]).allowed)

    def test_t4_bot_account_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(), user_type="Bot")]).allowed)

    def test_owner_identity_wrong_or_noninteger_id_denies(self):
        for value in (OTHER_ID, None, str(OWNER_ID), True, float(OWNER_ID)):
            with self.subTest(value=value):
                self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(), user_id=value)]).allowed)

    def test_owner_identity_missing_id_or_type_denies(self):
        for field in ("id", "type"):
            with self.subTest(field=field):
                record = comment(auth())
                del record["user"][field]
                self.assertFalse(ma.decide(PR, HEAD, BASE, [record]).allowed)

    def test_owner_identity_malformed_user_denies(self):
        for user in (None, [], "owner", {}):
            with self.subTest(user=user):
                record = comment(auth())
                record["user"] = user
                self.assertFalse(ma.decide(PR, HEAD, BASE, [record]).allowed)

    def test_owner_identity_inconsistent_revocation_denies_prior_grant(self):
        revoke = f"OWNER-AUTH-REVOKE PR #{PR}"
        for record in (
            comment(revoke, cid=2, created=T1, user_id=OTHER_ID),
            comment(revoke, cid=2, created=T1, login="renamed-owner"),
            comment(revoke, cid=2, created=T1, user_type=None),
            comment(revoke, cid=2, created=T1, assoc="NONE"),
        ):
            with self.subTest(record=record):
                self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth()), record]).allowed)

    def test_owner_identity_login_change_requires_explicit_consistency(self):
        renamed = comment(auth(), login="renamed-owner")
        self.assertFalse(ma.decide(PR, HEAD, BASE, [renamed]).allowed)
        self.assertTrue(ma.decide(PR, HEAD, BASE, [renamed], "renamed-owner").allowed)
        wrong_id = comment(auth(), login="renamed-owner", user_id=OTHER_ID)
        self.assertFalse(ma.decide(PR, HEAD, BASE, [wrong_id], "renamed-owner").allowed)

    def test_owner_identity_malformed_body_denies_prior_grant(self):
        malformed = comment(None, cid=2, created=T1)
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth()), malformed]).allowed)

    def test_t5_short_sha_denies(self):
        body = f"OWNER-AUTH-MERGE OWNER-AUTH-MERGE-TEST-01 PR #{PR} @ {HEAD[:7]}"
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(body)]).allowed)

    def test_t5_uppercase_sha_denies(self):
        self.assertFalse(ma.decide(PR, "A" * 40, BASE, [comment(auth(sha="A" * 40))]).allowed)

    def test_t5_extra_text_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth() + " please merge")]).allowed)

    def test_t5_quoted_authorization_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment("> " + auth())]).allowed)

    def test_t6_authorization_for_other_pr_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(pr=PR + 1))]).allowed)

    def test_t7_edited_authorization_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment(auth(), updated=T1)]).allowed)

    def test_t7_deleted_authorization_denies(self):
        # A deleted comment is simply absent from the API response.
        self.assertFalse(ma.decide(PR, HEAD, BASE, [comment("LGTM", cid=2)]).allowed)

    def test_t8_revoke_after_authorization_denies(self):
        comments = [comment(auth(), cid=1), comment(f"OWNER-AUTH-REVOKE PR #{PR}", cid=2, created=T1)]
        self.assertFalse(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_t8_revoke_with_trailing_annotation_denies_same_pr(self):
        comments = [
            comment(auth(), cid=1),
            comment(f"OWNER-AUTH-REVOKE PR #{PR} -- urgent", cid=2, created=T1),
        ]
        self.assertFalse(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_t8_annotated_revoke_for_other_pr_is_ignored(self):
        comments = [
            comment(auth(), cid=1),
            comment(f"OWNER-AUTH-REVOKE PR #{PR + 1} -- urgent", cid=2, created=T1),
        ]
        self.assertTrue(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_t8_authorization_after_revoke_allows(self):
        comments = [comment(f"OWNER-AUTH-REVOKE PR #{PR}", cid=1), comment(auth(), cid=2, created=T1)]
        self.assertTrue(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_t8_revoke_for_other_pr_is_ignored(self):
        comments = [comment(auth(), cid=1), comment(f"OWNER-AUTH-REVOKE PR #{PR + 1}", cid=2, created=T1)]
        self.assertTrue(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_t8_revoke_by_other_account_is_ignored(self):
        comments = [
            comment(auth(), cid=1),
            comment(f"OWNER-AUTH-REVOKE PR #{PR}", cid=2, created=T1, login="someone", assoc="NONE", user_id=OTHER_ID),
        ]
        self.assertTrue(ma.decide(PR, HEAD, BASE, comments).allowed)

    def test_authorization_for_another_base_denies(self):
        # The owner approved a merge onto BASE. The same head on a moved base
        # needs a new authorization (S-05). Requirement taken over from #939.
        self.assertTrue(ma.decide(PR, HEAD, BASE, [comment(auth())]).allowed)
        self.assertFalse(ma.decide(PR, HEAD, OLD, [comment(auth())]).allowed)

    def test_t9_malformed_comment_data_denies(self):
        self.assertFalse(ma.decide(PR, HEAD, BASE, [{"body": auth()}]).allowed)

    def test_t9_invalid_inputs_deny(self):
        self.assertFalse(ma.decide(0, HEAD, BASE, [comment(auth())]).allowed)
        self.assertFalse(ma.decide(PR, "not-a-sha", BASE, [comment(auth())]).allowed)
        self.assertFalse(ma.decide(PR, HEAD, BASE, None).allowed)


REPO = {"id": ma.REPOSITORY_ID, "full_name": ma.REPOSITORY_NAME}


def bound_pr(state="open", head=HEAD, base=BASE, number=PR):
    return {"number": number, "state": state, "draft": False,
            "head": {"sha": head, "repo": dict(REPO)},
            "base": {"sha": base, "ref": "main", "repo": dict(REPO)}}


def bound_event(event_name="pull_request_target"):
    if event_name == "issue_comment":
        return {"action": "created", "repository": dict(REPO), "issue": {"number": PR, "pull_request": {}}}
    return {"action": "synchronize", "repository": dict(REPO), "pull_request": bound_pr()}


def bound_env(event_name="pull_request_target"):
    env = {"GITHUB_TOKEN": "synthetic", "GITHUB_REPOSITORY": ma.REPOSITORY_NAME,
           "PR_NUMBER": str(PR), "MERGE_AUTH_EVALUATOR_SHA": BASE, "GITHUB_SHA": BASE,
           "MERGE_AUTH_TARGET_PR": str(PR), "MERGE_AUTH_TARGET_HEAD_SHA": HEAD,
           "MERGE_AUTH_TARGET_BASE_SHA": BASE, "GITHUB_REPOSITORY_ID": str(ma.REPOSITORY_ID),
           "GITHUB_RUN_ID": "999", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_EVENT_NAME": event_name,
           "GITHUB_WORKFLOW_SHA": BASE, "GITHUB_WORKFLOW_REF": ma.WORKFLOW_REF}
    for key in ("REPOSITORY_ID", "RUN_ID", "RUN_ATTEMPT", "EVENT_NAME", "WORKFLOW_SHA", "WORKFLOW_REF"):
        env["MERGE_AUTH_" + key] = env["GITHUB_" + key]
    return env


def bound_run(event_name="pull_request_target"):
    return {"id": 999, "run_attempt": 2, "event": event_name, "repository": dict(REPO),
            "workflow_id": ma.WORKFLOW_ID, "path": ma.WORKFLOW_PATH,
            "head_sha": BASE if event_name == "issue_comment" else HEAD,
            "pull_requests": [] if event_name == "issue_comment" else [bound_pr()]}


class BoundMainTests(TestCase):
    def setUp(self):
        patcher = mock.patch.object(ma, "read_event", side_effect=lambda: bound_event())
        patcher.start()
        self.addCleanup(patcher.stop)


class MergeAuthorizationMainFailClosedTests(BoundMainTests):
    ENV = bound_env()

    def _client(self, comments=None, comments_error=None):
        client = mock.Mock()
        client.pull_request.return_value = bound_pr()
        client.workflow_run_attempt.return_value = bound_run()
        client.open_pulls.return_value = [{"number": PR, "state": "open", "head": {"sha": HEAD}, "base": {"ref": "main", "sha": BASE}}]
        if comments_error:
            client.issue_comments.side_effect = comments_error
        else:
            client.issue_comments.return_value = comments or []
        return client

    def test_evaluator_sha_must_match_current_pr_base(self):
        client = self._client(comments=[comment(auth())])
        client.pull_request.return_value["base"]["sha"] = OLD
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")
        client.issue_comments.assert_not_called()

    def test_missing_evaluator_sha_fails_closed_after_target_sha_is_known(self):
        client = self._client(comments=[comment(auth())])
        env = dict(self.ENV)
        env.pop("MERGE_AUTH_EVALUATOR_SHA")
        with mock.patch.dict("os.environ", env, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_not_called()
        client.issue_comments.assert_not_called()

    def test_t9_api_error_sets_failure_status(self):
        client = self._client(comments_error=urllib.error.URLError("down"))
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_t9_missing_token_denies(self):
        env = dict(self.ENV, GITHUB_TOKEN="")
        with mock.patch.dict("os.environ", env, clear=True):
            self.assertEqual(ma.main(), 1)

    def test_main_deny_sets_failure_status_and_fails_required_check_run(self):
        # The GitHub Actions job check-run is the App-bound required check.
        # Publishing a failing legacy status must not make the job green.
        client = self._client(comments=[comment("LGTM")])
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_called_once()
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_initial_pr_api_failure_fails_app_check_without_guessing_sha(self):
        client = self._client()
        client.pull_request.side_effect = urllib.error.URLError("initial GET unavailable")
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_issue_comment_initial_api_failure_has_no_independent_target(self):
        client = self._client()
        client.workflow_run_attempt.return_value = bound_run("issue_comment")
        client.pull_request.side_effect = urllib.error.URLError("initial GET unavailable")
        with mock.patch.dict("os.environ", bound_env("issue_comment"), clear=True), \
                mock.patch.object(ma, "read_event", return_value=bound_event("issue_comment")), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_not_called()
        client.begin_evaluation.assert_not_called()

    def test_status_publication_failure_fails_required_check_run(self):
        client = self._client(comments=[comment(auth())])
        client.set_status.side_effect = urllib.error.URLError("status POST unavailable")
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)

    def test_main_closed_pr_is_skipped_without_status(self):
        for state in ("closed", None):
            client = self._client(comments=[comment(auth())])
            client.pull_request.return_value = bound_pr(state=state)
            with mock.patch.dict("os.environ", self.ENV, clear=True), \
                    mock.patch.object(ma, "GitHubClient", return_value=client):
                self.assertEqual(ma.main(), 0 if state == "closed" else 1)
            if state == "closed":
                client.set_status.assert_not_called()
            else:
                client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")
            client.issue_comments.assert_not_called()

    def test_t9_pull_request_api_error_exits_one(self):
        client = self._client()
        client.pull_request.side_effect = urllib.error.URLError("down")
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)

    def test_s06_marker_before_comment_or_final_read_blocks_success(self):
        for effects in ([RuntimeError("revoked")], [None, RuntimeError("revoked")]):
            client = self._client(comments=[comment(auth())])
            client.require_sha_not_revoked.side_effect = effects
            with mock.patch.dict("os.environ", self.ENV, clear=True), \
                    mock.patch.object(ma, "GitHubClient", return_value=client):
                self.assertEqual(ma.main(), 1)
            client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_s06_post_success_marker_replaces_success_with_failure(self):
        client = self._client(comments=[comment(auth())])
        client.require_sha_not_revoked.side_effect = [None, None, RuntimeError("revoked")]
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        self.assertEqual([x.args[1] for x in client.set_status.call_args_list], ["success", "failure"])
        self.assertEqual(client.require_sha_not_revoked.call_args_list, [mock.call(HEAD)] * 3)

    def test_s06_post_read_and_failure_publication_error_fails_job(self):
        client = self._client(comments=[comment(auth())])
        client.require_sha_not_revoked.side_effect = [None, None, urllib.error.URLError("post-read unavailable")]
        client.set_status.side_effect = [None, urllib.error.URLError("failure publication unavailable")]
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        self.assertEqual([x.args[1] for x in client.set_status.call_args_list], ["success", "failure"])

    def test_m03_pending_failure_aborts_before_comment_or_success(self):
        client = self._client(comments=[comment(auth())])
        client.begin_evaluation.side_effect = RuntimeError("unconfirmed pending")
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.begin_evaluation.assert_called_once_with(HEAD)
        client.issue_comments.assert_not_called()
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_m03_pending_precedes_revocation_and_comment_read(self):
        client = self._client(comments=[comment(auth())])
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 0)
        names = [c[0] for c in client.mock_calls]
        self.assertLess(names.index("begin_evaluation"), names.index("require_sha_not_revoked"))
        self.assertLess(names.index("begin_evaluation"), names.index("issue_comments"))

    def test_h01_changed_authorization_id_at_final_gate_denies(self):
        client = self._client()
        client.issue_comments.side_effect = [[comment(auth())],
            [comment(auth(auth_id="NEW-AUTH-02"), cid=2)]]
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_h01_deleted_or_revoked_comment_after_publication_attempts_failure(self):
        for final in ([], [comment(auth()), comment(f"OWNER-AUTH-REVOKE PR #{PR}", cid=2, created=T1)]):
            client = self._client()
            client.issue_comments.side_effect = [[comment(auth())], [comment(auth())], final]
            with mock.patch.dict("os.environ", self.ENV, clear=True), \
                    mock.patch.object(ma, "GitHubClient", return_value=client):
                self.assertEqual(ma.main(), 1)
            self.assertEqual([x.args[1] for x in client.set_status.call_args_list], ["success", "failure"])

    def test_main_allow_sets_success_status(self):
        client = self._client(comments=[comment(auth())])
        with mock.patch.dict("os.environ", self.ENV, clear=True), \
                mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 0)
        self.assertEqual(client.set_status.call_args.args[1], "success")


class S06RevocationReaderTests(TestCase):
    def client(self):
        return ma.GitHubClient("synthetic", ma.REPOSITORY_NAME)

    def status(self, sid=1, context="other-check", **extra):
        return {"id": sid, "context": context, **extra}

    def page_link(self, page, relation="next", sha=HEAD):
        return f'<https://api.github.com/repos/{ma.REPOSITORY_NAME}/commits/{sha}/statuses?per_page=100&page={page}>; rel="{relation}"'

    def test_s06_case_insensitive_marker_denies_any_state_or_recorder(self):
        for state in ("success", "failure", "pending", "error", None):
            for creator in ({"id": OWNER_ID}, {"id": OTHER_ID}, None):
                with self.subTest(state=state, creator=creator):
                    client = self.client()
                    marker = self.status(context="MERGE-Authorization/REVOKE", state=state, creator=creator)
                    with mock.patch.object(client, "_request", return_value=([marker], None)):
                        with self.assertRaisesRegex(RuntimeError, "permanently revoked"):
                            client.require_sha_not_revoked(HEAD)

    def test_s06_empty_or_unrelated_statuses_not_a_grant(self):
        for batch in ([], [self.status(context="merge-authorization")]):
            client = self.client()
            with mock.patch.object(client, "_request", return_value=(batch, None)) as request:
                self.assertIsNone(client.require_sha_not_revoked(HEAD))
                request.assert_called_once_with("GET",
                    f"/repos/{ma.REPOSITORY_NAME}/commits/{HEAD}/statuses?per_page=100&page=1",
                    include_link=True)

    def test_s06_marker_on_second_page_denies(self):
        client = self.client()
        first = [self.status(i) for i in range(1, 101)]
        marker = self.status(101, "merge-authorization/revoke")
        with mock.patch.object(client, "_request",
                side_effect=[(first, self.page_link(2)), ([marker], None)]) as request:
            with self.assertRaisesRegex(RuntimeError, "permanently revoked"):
                client.require_sha_not_revoked(HEAD)
            self.assertEqual(request.call_count, 2)

    def test_s06_full_page_requires_terminal_read_even_without_link(self):
        client = self.client()
        first = [self.status(i) for i in range(1, 101)]
        with mock.patch.object(client, "_request", side_effect=[(first, None), ([], None)]) as request:
            client.require_sha_not_revoked(HEAD)
            self.assertEqual(request.call_count, 2)

    def test_s06_malformed_inventory_denies(self):
        for batch in (None, {}, [None], [{"id": 1}], [self.status(True)],
                      [self.status(1), self.status(1)], [self.status(i) for i in range(1, 102)]):
            client = self.client()
            with self.subTest(batch=batch), mock.patch.object(client, "_request", return_value=(batch, None)):
                with self.assertRaises(RuntimeError):
                    client.require_sha_not_revoked(HEAD)

    def test_s06_duplicate_across_pages_denies(self):
        client = self.client()
        first = [self.status(i) for i in range(1, 101)]
        with mock.patch.object(client, "_request", side_effect=[(first, self.page_link(2)), ([self.status(100)], None)]):
            with self.assertRaises(RuntimeError):
                client.require_sha_not_revoked(HEAD)

    def test_s06_bad_pagination_or_short_next_page_denies(self):
        links = ("malformed", self.page_link(3), self.page_link(2, sha=OLD),
                 self.page_link(2).replace("api.github.com", "unexpected.example"),
                 self.page_link(2) + ", " + self.page_link(2),
                 self.page_link(3, relation="last"), self.page_link(2))
        for link in links:
            client = self.client()
            with self.subTest(link=link), mock.patch.object(client, "_request", return_value=([self.status()], link)):
                with self.assertRaises((RuntimeError, ValueError)):
                    client.require_sha_not_revoked(HEAD)

    def test_s06_page_limit_and_api_failure_deny(self):
        client = self.client()
        first = [self.status(i) for i in range(1, 101)]
        with mock.patch.object(ma, "_REVOCATION_MAX_PAGES", 1), mock.patch.object(client, "_request", return_value=(first, self.page_link(2))):
            with self.assertRaisesRegex(RuntimeError, "pagination limit"):
                client.require_sha_not_revoked(HEAD)
        with mock.patch.object(client, "_request", side_effect=urllib.error.URLError("unavailable")):
            with self.assertRaises(urllib.error.URLError):
                client.require_sha_not_revoked(HEAD)

    def test_s06_invalid_or_foreign_target_does_not_read(self):
        for repo, sha in (("other/repo", HEAD), (ma.REPOSITORY_NAME, HEAD[:12]), (ma.REPOSITORY_NAME, None)):
            client = ma.GitHubClient("synthetic", repo)
            with mock.patch.object(client, "_request") as request:
                with self.assertRaises(RuntimeError):
                    client.require_sha_not_revoked(sha)
                request.assert_not_called()


class MA01MA02HardeningTests(BoundMainTests):
    """Reproducible read-only tests: synthetic PR inventory and mocked API calls."""

    ENV = bound_env()

    def _client(self):
        client = mock.Mock()
        client.pull_request.return_value = bound_pr()
        client.workflow_run_attempt.return_value = bound_run()
        client.issue_comments.return_value = [comment(auth())]
        client.open_pulls.return_value = [
            {"state": "open", "number": PR, "head": {"sha": HEAD}, "base": {"ref": "main"}},
        ]
        return client

    def _run(self, client):
        with mock.patch.dict("os.environ", self.ENV, clear=True), mock.patch.object(
            ma, "GitHubClient", return_value=client
        ):
            return ma.main()

    def test_ma01_only_one_open_pr_with_sha_allows(self):
        self.assertTrue(ma.require_unique_open_head(PR, HEAD, self._client().open_pulls.return_value).allowed)

    def test_ma01_two_prs_same_sha_denies_even_different_base(self):
        client = self._client()
        client.open_pulls.return_value.append({
            "state": "open", "number": PR + 1, "head": {"sha": HEAD},
            "base": {"ref": "develop", "sha": BASE},
        })
        self.assertEqual(self._run(client), 1)
        client.set_status.assert_called_once()
        self.assertEqual(client.set_status.call_args.args[1], "failure")
        self.assertIn("shared", client.set_status.call_args.args[2])

    def test_ma01_target_missing_from_inventory_denies(self):
        client = self._client()
        client.open_pulls.return_value = [
            {"state": "open", "number": PR + 1, "head": {"sha": HEAD}, "base": {"ref": "main"}},
        ]
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma01_empty_inventory_denies(self):
        client = self._client()
        client.open_pulls.return_value = []
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma01_malformed_inventory_denies(self):
        client = self._client()
        client.open_pulls.return_value.append({"number": PR + 1, "head": None})
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma01_duplicate_item_in_inventory_denies(self):
        client = self._client()
        client.open_pulls.return_value.append(client.open_pulls.return_value[0].copy())
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma01_inventory_api_error_fails_closed(self):
        client = self._client()
        client.open_pulls.side_effect = urllib.error.URLError("synthetic API outage")
        self.assertEqual(self._run(client), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_ma01_invalid_comment_does_not_need_inventory(self):
        client = self._client()
        client.issue_comments.return_value = [comment("not authorized")]
        self._run(client)
        client.open_pulls.assert_not_called()
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma02_current_base_other_than_main_fails_required_check(self):
        client = self._client()
        client.pull_request.return_value["base"]["ref"] = "develop"
        self.assertEqual(self._run(client), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")
        client.issue_comments.assert_not_called()

    def test_ma02_retarget_between_fetches_denies(self):
        client = self._client()
        original = client.pull_request.return_value
        changed = {**original, "base": {"ref": "develop"}}
        client.pull_request.side_effect = [original, changed]
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")
        self.assertIn("changed", client.set_status.call_args.args[2])

    def test_ma02_head_change_between_fetches_denies(self):
        client = self._client()
        original = client.pull_request.return_value
        changed = {**original, "head": {"sha": OLD}}
        client.pull_request.side_effect = [original, changed]
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "failure")

    def test_ma02_draft_rejects_and_fails_required_check(self):
        client = self._client()
        client.pull_request.return_value["draft"] = True
        self.assertEqual(self._run(client), 1)
        self.assertEqual(client.set_status.call_args.args[1], "failure")
        client.open_pulls.assert_not_called()

    def test_ma02_retarget_to_main_allows_after_auth(self):
        client = self._client()
        self._run(client)
        self.assertEqual(client.set_status.call_args.args[1], "success")

    def test_ma01_pagination_two_pages(self):
        client = ma.GitHubClient("synthetic", "o/r")
        batch = [{"number": i + 1} for i in range(100)]
        with mock.patch.object(client, "_request", side_effect=[batch, [{"number": 101}]]) as request:
            self.assertEqual(len(client.open_pulls()), 101)
            self.assertEqual(request.call_count, 2)
            self.assertIn("page=2", request.call_args_list[1].args[1])

    def test_ma01_pagination_malformed_raises(self):
        client = ma.GitHubClient("synthetic", "o/r")
        with mock.patch.object(client, "_request", return_value={"items": []}):
            with self.assertRaises(RuntimeError):
                client.open_pulls()

    def test_h02_owner_login_is_passed_to_both_evaluator_jobs(self):
        workflow = (_PATH.parent.parent / ".github/workflows/merge-authorization.yml").read_text(encoding="utf-8")
        self.assertIn("  evaluate:", workflow)
        pr_job = workflow.split("  evaluate:", 1)[1].split(
            "  evaluate_merge_group:", 1
        )[0]
        self.assertIn("MERGE_AUTH_OWNER_LOGIN:", pr_job)
        merge_group = workflow.split("  evaluate_merge_group:", 1)[1]
        self.assertIn("MERGE_AUTH_OWNER_LOGIN:", merge_group)

    def test_workflow_base_edit_event_and_no_filter(self):
        workflow = (_PATH.parent.parent / ".github/workflows/merge-authorization.yml").read_text(encoding="utf-8")
        self.assertIn("edited", workflow)
        self.assertIn("converted_to_draft", workflow)
        self.assertNotIn("    branches: [main]", workflow)
        self.assertIn("pull_request_target:", workflow)
        self.assertIn("merge_group:", workflow)
        self.assertIn("evaluate_merge_group:", workflow)
        self.assertIn("ref: ${{ steps.evaluator.outputs.sha }}", workflow)
        self.assertIn("git rev-parse HEAD", workflow)
        self.assertNotIn("ref: main", workflow)

    def test_ma01_duplicate_appearing_at_final_readback_denies(self):
        client = self._client()
        duplicate = self._client().open_pulls.return_value + [
            {"state": "open", "number": PR + 1, "head": {"sha": HEAD},
             "base": {"ref": "release", "sha": BASE}},
        ]
        client.open_pulls.side_effect = [self._client().open_pulls.return_value, duplicate]
        self._run(client)
        self.assertEqual(client.open_pulls.call_count, 2)
        self.assertEqual(client.set_status.call_args.args[1], "failure")
        self.assertIn("shared", client.set_status.call_args.args[2])

    def test_ma01_final_uniqueness_readback_is_repeated(self):
        # Assert the real evaluator performs both the initial and final inventory reads.
        # The SHA-scoped status write is still not atomic with the final readback.
        client = self._client()
        self._run(client)
        self.assertEqual(client.open_pulls.call_count, 2)
        self.assertEqual(client.set_status.call_args.args[1], "success")

class WorkflowIdentityTests(TestCase):
    def identity(self, event_name="pull_request_target", env=None, event=None):
        with mock.patch.dict("os.environ", env or bound_env(event_name), clear=True):
            return ma.WorkflowIdentity.from_environment(ma._PR_EVENTS, event or bound_event(event_name))

    def test_exact_attempt_and_status_target(self):
        identity = self.identity()
        client = mock.Mock()
        client.workflow_run_attempt.return_value = bound_run()
        identity.verify_run(client)
        client.workflow_run_attempt.assert_called_once_with(999, 2)
        self.assertEqual(client.status_target_url, f"https://github.com/{ma.REPOSITORY_NAME}/actions/runs/999/attempts/2")

    def test_each_context_pair_missing_or_mismatch_denies(self):
        for key in ("REPOSITORY_ID", "RUN_ID", "RUN_ATTEMPT", "EVENT_NAME", "WORKFLOW_SHA", "WORKFLOW_REF"):
            with self.subTest(key=key):
                env = bound_env()
                env.pop("MERGE_AUTH_" + key)
                with self.assertRaises(RuntimeError):
                    self.identity(env=env)
                env = bound_env()
                env["MERGE_AUTH_" + key] = "invalid"
                with self.assertRaises(RuntimeError):
                    self.identity(env=env)

    def test_short_sha_wrong_pr_and_non_main_workflow_denied(self):
        for key, value in (("MERGE_AUTH_TARGET_HEAD_SHA", "a"*7), ("MERGE_AUTH_TARGET_PR", "601"),
                           ("MERGE_AUTH_EVALUATOR_SHA", OLD)):
            env = bound_env(); env[key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                self.identity(env=env)
        env = bound_env()
        env["GITHUB_WORKFLOW_REF"] = env["MERGE_AUTH_WORKFLOW_REF"] = ma.WORKFLOW_REF.replace("main", "candidate")
        with self.assertRaises(RuntimeError):
            self.identity(env=env)

    def test_event_repo_identity_mismatch_denied(self):
        event = bound_event()
        event["repository"]["id"] = 123
        with self.assertRaises(RuntimeError):
            self.identity(event=event)

    def test_run_metadata_mismatches_denied(self):
        identity = self.identity()
        for key, value in (("id", 998), ("run_attempt", 1), ("event", "issue_comment"),
                           ("repository", {"id": 1}), ("head_sha", OLD), ("path", "other.yml"),
                           ("workflow_id", -1), ("pull_requests", [])):
            with self.subTest(key=key):
                client = mock.Mock()
                run = bound_run(); run[key] = value
                client.workflow_run_attempt.return_value = run
                with self.assertRaises(RuntimeError):
                    identity.verify_run(client)

    def test_issue_comment_uses_resolved_pr_and_attempt(self):
        identity = self.identity("issue_comment")
        identity.require_pr(bound_pr(), PR, HEAD)
        client = mock.Mock(); client.workflow_run_attempt.return_value = bound_run("issue_comment")
        identity.verify_run(client)
        with self.assertRaises(RuntimeError):
            identity.require_pr(bound_pr(head=OLD), PR, HEAD)

    def test_foreign_head_repo_and_pr_number_denied(self):
        identity = self.identity()
        pr = bound_pr(); pr["head"]["repo"]["id"] = 1
        with self.assertRaises(RuntimeError):
            identity.require_pr(pr, PR, HEAD)
        with self.assertRaises(RuntimeError):
            identity.require_pr(bound_pr(number=PR+1), PR, HEAD)

    def test_final_attempt_change_cannot_publish_success(self):
        client = mock.Mock()
        client.pull_request.return_value = bound_pr()
        client.workflow_run_attempt.side_effect = [bound_run(), dict(bound_run(), run_attempt=3)]
        client.issue_comments.return_value = [comment(auth())]
        client.open_pulls.return_value = [bound_pr()]
        with mock.patch.dict("os.environ", bound_env(), clear=True), mock.patch.object(ma, "read_event", return_value=bound_event()), mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_called_once_with(HEAD, "failure", "evaluation error (fail-closed)")

    def test_run_lookup_failure_no_status(self):
        client = mock.Mock()
        client.workflow_run_attempt.side_effect = urllib.error.URLError("unavailable")
        with mock.patch.dict("os.environ", bound_env(), clear=True), mock.patch.object(ma, "read_event", return_value=bound_event()), mock.patch.object(ma, "GitHubClient", return_value=client):
            self.assertEqual(ma.main(), 1)
        client.set_status.assert_not_called()
        client.pull_request.assert_not_called()

    def test_exact_attempt_get_and_status_url_payload(self):
        client = ma.GitHubClient("synthetic", ma.REPOSITORY_NAME)
        with mock.patch.object(client, "_request", return_value=bound_run()) as request:
            self.identity().verify_run(client)
            request.assert_called_once_with("GET", f"/repos/{ma.REPOSITORY_NAME}/actions/runs/999/attempts/2")
            request.reset_mock()
            payload = {
                "state": "failure", "context": ma.STATUS_CONTEXT, "description": "fixture",
                "target_url": f"https://github.com/{ma.REPOSITORY_NAME}/actions/runs/999/attempts/2",
            }
            record = dict(payload, id=90)
            request.side_effect = [record, {"sha": HEAD, "statuses": [record]}]
            client.set_status(HEAD, "failure", "fixture")
            self.assertEqual(request.call_args_list, [
                mock.call("POST", f"/repos/{ma.REPOSITORY_NAME}/statuses/{HEAD}", payload),
                mock.call("GET", f"/repos/{ma.REPOSITORY_NAME}/commits/{HEAD}/status?per_page=100&page=1"),
            ])

    def test_both_workflow_jobs_wire_exact_context(self):
        workflow = (_PATH.parent.parent / ".github/workflows/merge-authorization.yml").read_text(encoding="utf-8")
        for job in workflow.split("  evaluate:", 1)[1].split("  evaluate_merge_group:", 1):
            for name in ("REPOSITORY_ID", "RUN_ID", "RUN_ATTEMPT", "EVENT_NAME", "WORKFLOW_SHA", "WORKFLOW_REF",
                         "TARGET_PR", "TARGET_HEAD_SHA", "TARGET_BASE_SHA", "EVALUATOR_SHA"):
                self.assertIn("MERGE_AUTH_" + name + ":", job)
            self.assertIn("actions: read", job)
            self.assertIn("GITHUB_WORKFLOW_REF", job)
            self.assertIn("GITHUB_WORKFLOW_SHA", job)


class M03StatusReadbackTests(TestCase):
    def fixture(self, state="pending"):
        client = ma.GitHubClient("synthetic", ma.REPOSITORY_NAME)
        client.status_target_url = f"https://github.com/{ma.REPOSITORY_NAME}/actions/runs/999/attempts/2"
        record = {"id": 90, "state": state, "context": ma.STATUS_CONTEXT,
                  "description": "authorization re-evaluation in progress",
                  "target_url": client.status_target_url}
        return client, record

    def test_pending_exact_post_and_readback(self):
        client, record = self.fixture()
        with mock.patch.object(client, "_request", side_effect=[record, {"sha": HEAD, "statuses": [record]}]) as req:
            client.begin_evaluation(HEAD)
        self.assertEqual(req.call_args_list[0].args[2]["state"], "pending")
        self.assertEqual(req.call_args_list[1].args[0], "GET")

    def test_malformed_or_ambiguous_post_denies_without_readback(self):
        for record in (None, {}, {"id": True}, {"id": 90, "state": "success"}):
            client, _ = self.fixture()
            with mock.patch.object(client, "_request", return_value=record) as req, self.assertRaises(RuntimeError):
                client.begin_evaluation(HEAD)
            self.assertEqual(req.call_count, 1)

    def test_stale_wrong_duplicate_or_missing_latest_status_denies(self):
        client, record = self.fixture()
        for result in ({"sha": OLD, "statuses": [record]},
                       {"sha": HEAD, "statuses": []},
                       {"sha": HEAD, "statuses": [record, dict(record, context=ma.STATUS_CONTEXT.upper())]},
                       {"sha": HEAD, "statuses": [dict(record, id=91)]},
                       {"sha": HEAD, "statuses": [dict(record, state="success")]},
                       {"sha": HEAD, "statuses": [dict(record, target_url="other")]},
                       {"sha": HEAD, "statuses": [None]}):
            with self.subTest(result=result), mock.patch.object(client, "_request", side_effect=[record, result]), self.assertRaises(RuntimeError):
                client.begin_evaluation(HEAD)

    def test_stale_readback_converges_without_second_post(self):
        client, record = self.fixture()
        stale = {"sha": HEAD, "statuses": [dict(record, id=89, state="failure")]}
        exact = {"sha": HEAD, "statuses": [record]}
        with mock.patch.object(client, "_request", side_effect=[record, stale, exact]) as req, mock.patch.object(ma.time, "sleep") as delay:
            client.begin_evaluation(HEAD)
        self.assertEqual([c.args[0] for c in req.call_args_list], ["POST", "GET", "GET"])
        delay.assert_called_once_with(0.5)

    def test_persistent_stale_readback_denies_with_bounded_reads(self):
        client, record = self.fixture()
        stale = {"sha": HEAD, "statuses": [dict(record, id=89)]}
        with mock.patch.object(client, "_request", side_effect=[record] + [stale] * 4) as req, mock.patch.object(ma.time, "sleep") as delay, self.assertRaises(RuntimeError):
            client.begin_evaluation(HEAD)
        self.assertEqual([c.args[0] for c in req.call_args_list], ["POST"] + ["GET"] * 4)
        self.assertEqual(delay.call_count, 3)

    def test_post_or_readback_api_failure_propagates(self):
        client, record = self.fixture()
        for effects in ([urllib.error.URLError("post")], [record, urllib.error.URLError("readback")]):
            with mock.patch.object(client, "_request", side_effect=effects), self.assertRaises(urllib.error.URLError):
                client.begin_evaluation(HEAD)

    def test_unverified_target_never_posts(self):
        for target in (None, "https://example.invalid", "https://github.com/13640226/VORNEQ/actions/runs/99"):
            client, _ = self.fixture()
            client.status_target_url = target
            with mock.patch.object(client, "_request") as req, self.assertRaises(RuntimeError):
                client.begin_evaluation(HEAD)
            req.assert_not_called()
        client, _ = self.fixture()
        client.api_url = "https://example.invalid"
        with mock.patch.object(client, "_request") as req, self.assertRaises(RuntimeError):
            client.begin_evaluation(HEAD)
        req.assert_not_called()


class S06OwnerWriterTests(TestCase):
    def fixture(self):
        client = ma.GitHubClient("synthetic", ma.REPOSITORY_NAME)
        actor = {"id": OWNER_ID, "login": OWNER, "type": "User"}
        repo = {"id": ma.REPOSITORY_ID, "full_name": ma.REPOSITORY_NAME, "owner": {"id": OWNER_ID}}
        payload = {"state": "failure", "context": ma.REVOKE_STATUS_CONTEXT,
                   "description": "Owner permanent SHA revocation"}
        record = dict(payload, id=900, creator={"id": OWNER_ID})
        return client, [actor, repo, {"sha": HEAD}], payload, record

    def test_owner_write_exact_sha_and_history_readback(self):
        client, checks, payload, record = self.fixture()
        with mock.patch.object(client, "_request", side_effect=[*checks, ([], None), record, ([record], None)]) as req:
            evidence = client.record_sha_revocation(HEAD)
        self.assertEqual(evidence, ma.SHARevocationEvidence(HEAD, 900, "OWNER"))
        self.assertEqual(req.call_args_list[4], mock.call("POST", f"/repos/{ma.REPOSITORY_NAME}/statuses/{HEAD}", payload))

    def test_existing_marker_is_terminal_no_post_including_unknown_recorder(self):
        for creator, label in (({"id": OWNER_ID}, "OWNER"), ({"id": OTHER_ID}, "UNAUTHORIZED_RECORDER"),
                               (None, "UNKNOWN_RECORDER")):
            client, checks, _, record = self.fixture()
            with mock.patch.object(client, "_request", side_effect=[*checks, ([dict(record, creator=creator)], None)]) as req:
                evidence = client.record_sha_revocation(HEAD)
            self.assertEqual(evidence.recorder, label)
            self.assertTrue(all(call.args[0] == "GET" for call in req.call_args_list))

    def test_wrong_owner_repository_or_commit_never_writes(self):
        for index, value in ((0, {"id": OTHER_ID, "login": OWNER, "type": "User"}),
                             (1, {"id": 123}), (2, {"sha": OLD})):
            client, checks, _, _ = self.fixture()
            checks[index] = value
            with mock.patch.object(client, "_request", side_effect=checks) as req, self.assertRaises(RuntimeError):
                client.record_sha_revocation(HEAD)
            self.assertTrue(all(call.args[0] == "GET" for call in req.call_args_list))

    def test_missing_history_no_write(self):
        client, checks, _, _ = self.fixture()
        with mock.patch.object(client, "_request", side_effect=[*checks, urllib.error.URLError("history")]) as req, self.assertRaises(urllib.error.URLError):
            client.record_sha_revocation(HEAD)
        self.assertTrue(all(call.args[0] == "GET" for call in req.call_args_list))

    def test_post_error_no_ack_or_automatic_retry(self):
        client, checks, _, _ = self.fixture()
        with mock.patch.object(client, "_request", side_effect=[*checks, ([], None), urllib.error.URLError("ambiguous POST")]) as req, self.assertRaises(urllib.error.URLError):
            client.record_sha_revocation(HEAD)
        self.assertEqual(sum(call.args[0] == "POST" for call in req.call_args_list), 1)

    def test_write_response_and_exact_readback_required(self):
        for mode in ("bad-receipt", "missing", "different-marker"):
            client, checks, _, record = self.fixture()
            effects = [*checks, ([], None), record]
            if mode == "bad-receipt":
                effects[-1] = dict(record, creator={"id": OTHER_ID})
            else:
                effects.append(([] if mode == "missing" else [dict(record, id=901)], None))
            with mock.patch.object(client, "_request", side_effect=effects), self.assertRaises(RuntimeError):
                client.record_sha_revocation(HEAD)

    def test_writer_refuses_non_github_api_host(self):
        client, _, _, _ = self.fixture()
        client.api_url = "https://example.invalid"
        with mock.patch.object(client, "_request") as req, self.assertRaises(RuntimeError):
            client.record_sha_revocation(HEAD)
        req.assert_not_called()

    def test_invalid_target_never_reads_or_writes(self):
        client, _, _, _ = self.fixture()
        with mock.patch.object(client, "_request") as req, self.assertRaises(RuntimeError):
            client.record_sha_revocation("abc")
        req.assert_not_called()


# Offline H-01/S-06 reference model tests in the existing explicit CI label.
from dataclasses import replace
import unittest

_LEDGER_PATH = Path(__file__).resolve().parent.parent / "scripts" / "merge_authorization_ledger_model.py"
_LEDGER_SPEC = importlib.util.spec_from_file_location("vorneq_mae_ledger_model", _LEDGER_PATH)
L = importlib.util.module_from_spec(_LEDGER_SPEC)
sys.modules[_LEDGER_SPEC.name] = L
_LEDGER_SPEC.loader.exec_module(L)

SCOPE = L.Scope(L.REPOSITORY_ID, 12, "AUTH-001", "a" * 40, "b" * 40)


def cmd(kind="AUTHORIZE", eid="evt-1", scope=SCOPE, **extra):
    return L.Command(eid, kind, scope, extra.get("actor", L.OWNER_USER_ID),
                     extra.get("digest", "c" * 64))


def append(entries, anchor, command):
    return L.plan_append(entries, anchor, command, source_authenticated=True)


class LedgerModelTests(unittest.TestCase):
    def active(self):
        return append((), L.genesis(), cmd())

    def revoked(self):
        e, a = self.active()
        return append(e, a, cmd("REVOKE", "evt-2"))

    def test_absence_not_eligible(self):
        self.assertFalse(L.eligible_reference((), L.genesis(), SCOPE, sha_revocation_clear=True))

    def test_active_exact_scope_and_sha_clear_only(self):
        e, a = self.active()
        self.assertTrue(L.eligible_reference(e, a, SCOPE, sha_revocation_clear=True))
        for value in (False, None, 1, "true"):
            self.assertFalse(L.eligible_reference(e, a, SCOPE, sha_revocation_clear=value))
        self.assertFalse(L.eligible_reference(e, a, replace(SCOPE, pr_number=13), sha_revocation_clear=True))

    def test_revoke_survives_absence_of_source_comments(self):
        e, a = self.revoked()
        # The persisted snapshot is the input; no comment objects are needed.
        self.assertFalse(L.eligible_reference(tuple(e), replace(a), SCOPE, sha_revocation_clear=True))

    def test_same_id_cannot_be_reauthorized(self):
        e, a = self.revoked()
        with self.assertRaises(L.LedgerError):
            append(e, a, cmd(eid="evt-3"))

    def test_revoke_before_authorize_never_resurrects(self):
        e, a = append((), L.genesis(), cmd("REVOKE", "evt-2"))
        self.assertFalse(L.eligible_reference(e, a, SCOPE, sha_revocation_clear=True))
        with self.assertRaises(L.LedgerError):
            append(e, a, cmd())

    def test_new_id_is_distinct_but_sha_deny_overrides(self):
        e, a = self.revoked()
        new = replace(SCOPE, authorization_id="AUTH-002")
        e, a = append(e, a, cmd(eid="evt-3", scope=new))
        self.assertFalse(L.eligible_reference(e, a, SCOPE, sha_revocation_clear=True))
        self.assertFalse(L.eligible_reference(e, a, new, sha_revocation_clear=False))
        self.assertTrue(L.eligible_reference(e, a, new, sha_revocation_clear=True))

    def test_exact_replay_is_idempotent_including_lost_response(self):
        e, a = self.revoked()
        self.assertEqual(append(e, a, cmd("REVOKE", "evt-2")), (e, a))
        self.assertEqual(append(e, a, cmd()), (e, a))

    def test_conflicting_replay_denies(self):
        e, a = self.active()
        with self.assertRaises(L.LedgerError):
            append(e, a, cmd("REVOKE", "evt-1"))

    def test_cross_scope_id_reuse_denies(self):
        e, a = self.active()
        for other in (replace(SCOPE, pr_number=13), replace(SCOPE, head_sha="d"*40),
                      replace(SCOPE, base_sha="e"*40)):
            with self.assertRaises(L.LedgerError):
                append(e, a, cmd("REVOKE", "evt-2", other))

    def test_wrong_actor_or_unverified_intake_denies(self):
        for actor in (1, str(L.OWNER_USER_ID), True):
            with self.assertRaises(L.LedgerError):
                append((), L.genesis(), cmd(actor=actor))
        for authenticated in (False, None, 1):
            with self.assertRaises(L.LedgerError):
                L.plan_append((), L.genesis(), cmd(), source_authenticated=authenticated)

    def test_foreign_repo_bad_sha_and_digest_deny(self):
        for scope in (replace(SCOPE, repository_id=1), replace(SCOPE, head_sha="a"*7),
                      replace(SCOPE, pr_number=True)):
            with self.assertRaises(L.LedgerError):
                append((), L.genesis(), cmd(scope=scope))
        with self.assertRaises(L.LedgerError):
            append((), L.genesis(), cmd(digest="bad"))

    def test_stale_restore_with_new_anchor_denies(self):
        old, _ = self.active()
        _, latest = self.revoked()
        with self.assertRaises(L.LedgerError):
            L.eligible_reference(old, latest, SCOPE, sha_revocation_clear=True)

    def test_missing_or_unavailable_snapshot_anchor_deny(self):
        e, a = self.active()
        for entries, anchor in ((None, a), (e, None), (list(e), a), (e, replace(a, repository_id=1))):
            with self.assertRaises(L.LedgerError):
                L.inspect(entries, anchor)

    def test_tamper_drop_duplicate_reorder_deny(self):
        e, a = self.revoked()
        for broken in ((replace(e[0], command=cmd(digest="d"*64)), e[1]),
                       (e[1], e[0]), (e[0], e[0]), (e[1],),
                       (e[0], replace(e[1], previous_digest=L.GENESIS))):
            with self.assertRaises(L.LedgerError):
                L.inspect(broken, a)

    def test_bad_anchor_tip_denies(self):
        e, a = self.active()
        with self.assertRaises(L.LedgerError):
            L.inspect(e, replace(a, digest="f"*64))

    def test_plan_is_not_committed_and_conflicting_plans_need_cas(self):
        original, anchor = self.active()
        r, ra = append(original, anchor, cmd("REVOKE", "evt-2"))
        n, na = append(original, anchor, cmd(eid="evt-3", scope=replace(SCOPE, authorization_id="AUTH-002")))
        self.assertNotEqual(ra.digest, na.digest)
        self.assertEqual(len(original), 1)
        with self.assertRaises(L.LedgerError):
            L.inspect(n, ra)
        with self.assertRaises(L.LedgerError):
            L.inspect(r, na)
