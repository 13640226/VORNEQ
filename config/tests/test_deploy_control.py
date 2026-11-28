"""Tests for scripts/deploy_control.py and the /health/ release identifier (G4)."""

import importlib.util
import os
import sys
import urllib.error
from pathlib import Path
from unittest import TestCase, mock

from django.test import TestCase as DjangoTestCase
from django.urls import reverse

from config.health import release_identifier

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "deploy_control.py"
_SPEC = importlib.util.spec_from_file_location("vorneq_deploy_control", _PATH)
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

OWNER = "13640226"
SHA = "a" * 40
OTHER = "b" * 40
T0 = "2026-11-05T10:00:00Z"
T1 = "2026-11-05T10:05:00Z"


def comment(body, *, cid=1, login=OWNER, assoc="OWNER", created=T0, updated=None, user_type="User"):
    return {"id": cid, "body": body, "user": {"login": login, "type": user_type},
            "author_association": assoc, "created_at": created, "updated_at": updated or created}


def auth(env="staging", sha=SHA, auth_id="OWNER-AUTH-DEPLOY-TEST-01"):
    return f"OWNER-AUTH-DEPLOY {auth_id} {env} @ {sha}"


class DecideDeployTests(TestCase):
    def test_no_authorization_denies(self):
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment("bitte deployen")]).allowed)

    def test_valid_authorization_allows(self):
        decision = dc.decide_deploy("staging", SHA, [comment(auth())])
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.auth_id, "OWNER-AUTH-DEPLOY-TEST-01")

    def test_other_environment_denies(self):
        self.assertFalse(dc.decide_deploy("production", SHA, [comment(auth("staging"))]).allowed)

    def test_other_sha_denies(self):
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(sha=OTHER))]).allowed)

    def test_short_sha_and_extra_text_deny(self):
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(sha=SHA[:7]))]).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth() + " jetzt")]).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment("> " + auth())]).allowed)

    def test_other_account_or_bot_denies(self):
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(), login="hamidrezaasadian7-boop", assoc="COLLABORATOR")]).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(), assoc="COLLABORATOR")]).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(), user_type="Bot")]).allowed)

    def test_edited_authorization_denies(self):
        self.assertFalse(dc.decide_deploy("staging", SHA, [comment(auth(), updated=T1)]).allowed)

    def test_revoke_cancels_only_that_authorization(self):
        revoked = [comment(auth(), cid=1), comment("OWNER-AUTH-DEPLOY-REVOKE OWNER-AUTH-DEPLOY-TEST-01", cid=2, created=T1)]
        self.assertFalse(dc.decide_deploy("staging", SHA, revoked).allowed)
        other_revoked = [comment(auth(), cid=1), comment("OWNER-AUTH-DEPLOY-REVOKE OTHER-ID-01", cid=2, created=T1)]
        self.assertTrue(dc.decide_deploy("staging", SHA, other_revoked).allowed)

    def test_revoke_by_other_account_is_ignored(self):
        comments = [comment(auth(), cid=1),
                    comment("OWNER-AUTH-DEPLOY-REVOKE OWNER-AUTH-DEPLOY-TEST-01", cid=2, created=T1, login="x", assoc="NONE")]
        self.assertTrue(dc.decide_deploy("staging", SHA, comments).allowed)

    def test_invalid_inputs_deny(self):
        self.assertFalse(dc.decide_deploy("prod", SHA, [comment(auth())]).allowed)
        self.assertFalse(dc.decide_deploy("staging", "A" * 40, [comment(auth())]).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, None).allowed)
        self.assertFalse(dc.decide_deploy("staging", SHA, [{"body": auth()}]).allowed)


class HelperTests(TestCase):
    def test_sha_contained_in_main(self):
        self.assertTrue(dc.sha_contained_in_main("identical"))
        self.assertTrue(dc.sha_contained_in_main("ahead"))
        for status in ("behind", "diverged", None, ""):
            self.assertFalse(dc.sha_contained_in_main(status))

    def test_required_checks(self):
        green = [{"name": n, "status": "completed", "conclusion": "success", "completed_at": T0}
                 for n in dc.REQUIRED_MAIN_CHECKS]
        self.assertTrue(dc.required_checks_green(green)[0])
        self.assertFalse(dc.required_checks_green(green[:-1])[0])
        red = green[:-1] + [{**green[-1], "conclusion": "failure"}]
        self.assertFalse(dc.required_checks_green(red)[0])
        rerun = red + [{**green[-1], "completed_at": T1}]
        self.assertFalse(dc.required_checks_green(rerun)[0])
        self.assertFalse(dc.required_checks_green(None)[0])

    def test_deployment_succeeded_uses_newest_status(self):
        self.assertTrue(dc.deployment_succeeded([{"state": "success"}, {"state": "in_progress"}]))
        self.assertFalse(dc.deployment_succeeded([{"state": "failure"}, {"state": "success"}]))
        self.assertFalse(dc.deployment_succeeded([]))

    def test_watch_verdict_is_fail_closed(self):
        self.assertTrue(dc.watch_verdict("staging", SHA, SHA)[0])
        self.assertTrue(dc.watch_verdict("staging", SHA[:12], SHA)[0])
        self.assertFalse(dc.watch_verdict("staging", OTHER, SHA)[0])
        self.assertFalse(dc.watch_verdict("staging", "unknown", SHA)[0])
        self.assertFalse(dc.watch_verdict("staging", None, SHA)[0])
        self.assertFalse(dc.watch_verdict("staging", SHA, None)[0])


class MainWorkflowGateTests(TestCase):
    def setUp(self):
        self.gh = dc.GitHub("synthetic", "o/r")
        self.ci = self.run_record("ci.yml", 101, 20)
        self.security = self.run_record("security.yml", 102, 30)
        self.ci_jobs = self.job_records(self.ci, dc.CI_MAIN_CHECKS)
        self.security_jobs = self.job_records(self.security, dc.SECURITY_MAIN_CHECKS)
        self.ci_runs = [self.ci]
        self.security_runs = [self.security]

    @staticmethod
    def run_record(workflow, run_id, number, **overrides):
        result = dict(id=run_id, run_number=number, run_attempt=1,
                      head_sha=SHA, head_branch="main", event="push",
                      path=f".github/workflows/{workflow}",
                      status="completed", conclusion="success")
        result.update(overrides)
        return result

    @staticmethod
    def job_records(run, names):
        return [dict(name=name, head_sha=SHA, run_id=run["id"],
                     run_attempt=run["run_attempt"], status="completed",
                     conclusion="success") for name in sorted(names)]

    @staticmethod
    def page(key, items):
        return {key: items, "total_count": len(items)}

    def api(self, method, path):
        self.assertEqual(method, "GET")
        if path.startswith("/actions/workflows/ci.yml/runs?"):
            self.assertIn("event=push", path)
            self.assertIn("head_sha=" + SHA, path)
            self.assertIn("branch=main", path)
            return self.page("workflow_runs", self.ci_runs)
        if path.startswith("/actions/workflows/security.yml/runs?"):
            self.assertIn("head_sha=" + SHA, path)
            self.assertIn("branch=main", path)
            return self.page("workflow_runs", self.security_runs)
        if path == f"/actions/runs/{self.ci['id']}/attempts/{self.ci['run_attempt']}/jobs?per_page=100":
            return self.page("jobs", self.ci_jobs)
        if path == f"/actions/runs/{self.security['id']}/attempts/{self.security['run_attempt']}/jobs?per_page=100":
            return self.page("jobs", self.security_jobs)
        self.fail(f"unexpected API path {path}")

    def check(self):
        with mock.patch.object(self.gh, "request", side_effect=self.api):
            return self.gh.check_runs(SHA)

    def test_exact_ten_checks(self):
        self.assertEqual(dc.REQUIRED_MAIN_CHECKS, frozenset({
            "test (3.11)", "test (3.12)", "test (3.14)",
            "test-postgres (3.11)", "test-postgres (3.12)", "test-postgres (3.14)",
            "test-postgres-18 (3.11)", "test-postgres-18 (3.12)", "test-postgres-18 (3.14)",
            "dependencies",
        }))
        self.assertEqual(len(self.check()), 10)

    def test_each_required_job_missing_or_red_denies(self):
        for job in self.ci_jobs + self.security_jobs:
            with self.subTest(job=job["name"]):
                for status, conclusion in (("completed", "failure"), ("queued", None),
                                           ("in_progress", None), ("completed", "cancelled"),
                                           ("completed", "skipped"), ("completed", "neutral")):
                    before = job.copy()
                    job.update(status=status, conclusion=conclusion)
                    try:
                        with self.assertRaises(dc.DeployRejected):
                            self.check()
                    finally:
                        job.update(before)
                group = self.ci_jobs if job in self.ci_jobs else self.security_jobs
                group.remove(job)
                try:
                    with self.assertRaises(dc.DeployRejected):
                        self.check()
                finally:
                    group.append(job)

    def test_newer_pending_run_cannot_reuse_old_success(self):
        self.ci_runs.append(self.run_record("ci.yml", 201, 21, status="queued", conclusion=None))
        with self.assertRaisesRegex(dc.DeployRejected, "latest main run"):
            self.check()

    def test_newer_failed_scheduled_audit_blocks(self):
        self.security_runs.append(self.run_record("security.yml", 202, 31, event="schedule",
                                                 conclusion="failure"))
        with self.assertRaisesRegex(dc.DeployRejected, "latest main run"):
            self.check()

    def test_schedule_cannot_replace_missing_main_push(self):
        self.security["event"] = "schedule"
        with self.assertRaisesRegex(dc.DeployRejected, "missing main push"):
            self.check()

    def test_workflow_identity_mismatch_denies(self):
        for field, value in (("head_sha", OTHER), ("head_branch", "feature"),
                             ("event", "pull_request"), ("path", ".github/workflows/other.yml"),
                             ("run_number", None), ("run_attempt", 0)):
            with self.subTest(field=field):
                before = self.ci[field]
                self.ci[field] = value
                try:
                    with self.assertRaisesRegex(dc.DeployRejected, "workflow identity"):
                        self.check()
                finally:
                    self.ci[field] = before

    def test_job_identity_mismatch_denies(self):
        for field, value in (("head_sha", OTHER), ("run_id", 999), ("run_attempt", 2)):
            with self.subTest(field=field):
                before = self.ci_jobs[0][field]
                self.ci_jobs[0][field] = value
                try:
                    with self.assertRaisesRegex(dc.DeployRejected, "job identity"):
                        self.check()
                finally:
                    self.ci_jobs[0][field] = before

    def test_duplicate_jobs_denied_even_if_both_green(self):
        self.ci_jobs.append(self.ci_jobs[0].copy())
        with self.assertRaisesRegex(dc.DeployRejected, "duplicate check"):
            self.check()

    def test_partial_rerun_cannot_borrow_old_jobs(self):
        self.ci["run_attempt"] = 2
        self.ci_jobs = self.job_records(self.ci, {"test (3.11)"})
        with self.assertRaisesRegex(dc.DeployRejected, "missing checks"):
            self.check()

    def test_complete_rerun_accepted(self):
        self.ci["run_attempt"] = 2
        self.ci_jobs = self.job_records(self.ci, dc.CI_MAIN_CHECKS)
        self.assertEqual(len(self.check()), 10)

    def test_missing_workflow_and_truncated_response_deny(self):
        self.ci_runs = []
        with self.assertRaisesRegex(dc.DeployRejected, "no main workflow"):
            self.check()
        for data in (None, {}, {"total_count": 101, "workflow_runs": [self.ci]},
                     {"total_count": 2, "workflow_runs": [self.ci]}):
            with mock.patch.object(self.gh, "request", return_value=data):
                with self.assertRaises(dc.DeployRejected):
                    self.gh.check_runs(SHA)

    def test_security_job_cannot_be_substituted_by_same_name_in_ci(self):
        self.security_jobs = []
        self.ci_jobs.extend(self.job_records(self.ci, {"dependencies"}))
        with self.assertRaisesRegex(dc.DeployRejected, "missing checks"):
            self.check()


class PreflightTests(TestCase):
    def _gh(self, *, compare="ahead", checks=None, comments=None, staged=True):
        gh = mock.Mock()
        gh.compare_status.return_value = compare
        gh.check_runs.return_value = checks if checks is not None else [
            {"name": n, "status": "completed", "conclusion": "success", "completed_at": T0}
            for n in dc.REQUIRED_MAIN_CHECKS]
        gh.issue_comments.return_value = comments if comments is not None else [comment(auth("staging")), comment(auth("production"), cid=2)]
        gh.deployments.return_value = [{"id": 7}] if staged else []
        gh.deployment_statuses.return_value = [{"state": "success"}]
        return gh

    def test_staging_allows(self):
        self.assertEqual(dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER), "OWNER-AUTH-DEPLOY-TEST-01")

    def test_other_actor_rejected(self):
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(), "staging", SHA, 448, "someone", OWNER)
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(), "staging", SHA, 448, OWNER, "someone")

    def test_sha_not_on_main_rejected(self):
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(compare="diverged"), "staging", SHA, 448, OWNER, OWNER)

    def test_red_ci_rejected(self):
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(checks=[]), "staging", SHA, 448, OWNER, OWNER)

    def test_missing_authorization_rejected(self):
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(comments=[]), "staging", SHA, 448, OWNER, OWNER)

    def test_production_requires_successful_staging(self):
        self.assertTrue(dc.preflight(self._gh(), "production", SHA, 448, OWNER, OWNER))
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(staged=False), "production", SHA, 448, OWNER, OWNER)

    def test_main_preflight_api_error_is_fail_closed(self):
        env = {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GITHUB_ACTOR": OWNER, "GITHUB_TRIGGERING_ACTOR": OWNER}
        gh = self._gh()
        gh.compare_status.side_effect = urllib.error.URLError("down")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(dc, "GitHub", return_value=gh):
            self.assertEqual(dc.main(["preflight", "--environment", "staging", "--sha", SHA]), 1)

    def test_trigger_rejects_malformed_hook_without_network(self):
        with mock.patch.dict(os.environ, {"RENDER_DEPLOY_HOOK_URL": "https://example.com/x"}, clear=True), \
                mock.patch.object(dc.urllib.request, "urlopen") as urlopen:
            self.assertEqual(dc.main(["trigger", "--environment", "staging", "--sha", SHA]), 1)
            urlopen.assert_not_called()


class HardeningTests(TestCase):
    """Fixes from the 2026-11-05 staging/production runs (OWNER-AUTH-BUILD-DEPLOY-CONTROL-02)."""

    STAGING_HOOK = "https://api.render.com/deploy/srv-dbm7dvc9v7es7393g70g?key=abc"
    PROD_HOOK = "https://api.render.com/deploy/srv-dadn07eq1p3s73eccau0?key=abc"

    def _gh(self, deployments=None):
        gh = PreflightTests._gh(PreflightTests())
        if deployments is not None:
            gh.deployments.side_effect = lambda env, sha=None: deployments.get(env, [])
        return gh

    def test_normalize_sha_strips_pasted_whitespace(self):
        self.assertEqual(dc.normalize_sha("   " + SHA + "\n"), SHA)
        self.assertEqual(dc.normalize_sha(SHA.upper()), SHA)
        self.assertEqual(dc.normalize_sha(None), "")

    def test_main_accepts_padded_sha_input(self):
        env = {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GITHUB_ACTOR": OWNER, "GITHUB_TRIGGERING_ACTOR": OWNER}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(dc, "GitHub", return_value=self._gh()):
            self.assertEqual(dc.main(["preflight", "--environment", "staging", "--sha", "   " + SHA]), 0)

    def test_hook_of_other_service_is_rejected_without_network(self):
        with mock.patch.object(dc.urllib.request, "urlopen") as urlopen:
            with self.assertRaises(dc.DeployRejected):
                dc.trigger_hook(self.STAGING_HOOK, SHA, "production")
            with self.assertRaises(dc.DeployRejected):
                dc.trigger_hook(self.PROD_HOOK, SHA, "staging")
            with self.assertRaises(dc.DeployRejected):
                dc.trigger_hook("https://api.render.com/deploy/srv-other?key=x", SHA, "production")
            urlopen.assert_not_called()

    def test_hook_of_expected_service_is_called(self):
        response = mock.MagicMock(status=200)
        response.__enter__.return_value = response
        with mock.patch.object(dc.urllib.request, "urlopen", return_value=response) as urlopen:
            dc.trigger_hook(self.PROD_HOOK, SHA, "production")
        self.assertIn("ref=" + SHA, urlopen.call_args[0][0].full_url)

    def test_authorization_is_single_use(self):
        used = {"staging": [{"id": 1, "description": "authorized by OWNER-AUTH-DEPLOY-TEST-01"}]}
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(used), "staging", SHA, 448, OWNER, OWNER)
        other = {"staging": [{"id": 1, "description": "authorized by OTHER-01"}]}
        self.assertEqual(dc.preflight(self._gh(other), "staging", SHA, 448, OWNER, OWNER), "OWNER-AUTH-DEPLOY-TEST-01")

    def test_authorization_used_is_fail_closed(self):
        with self.assertRaises(dc.DeployRejected):
            dc.authorization_used(None, "X-01")

    def test_manual_live_recovery_requires_new_sha(self):
        """Manual Render deploy must not be laundered into official deployment proof."""
        with self.assertRaisesRegex(dc.DeployRejected, "reviewed new commit on main"):
            dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER, live_release=SHA)
        # A genuinely new, authorized SHA may pass normal preflight; no bypass flag.
        self.assertEqual(
            dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER, live_release=OTHER),
            "OWNER-AUTH-DEPLOY-TEST-01",
        )
    def test_sha_already_live_is_rejected(self):
        with self.assertRaises(dc.DeployRejected):
            dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER, live_release=SHA)
        self.assertTrue(dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER, live_release=OTHER))
        self.assertTrue(dc.preflight(self._gh(), "staging", SHA, 448, OWNER, OWNER, live_release=None))

    def test_unknown_sha_gets_clear_message(self):
        gh = dc.GitHub("t", "o/r")
        error = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with mock.patch.object(gh, "request", side_effect=error):
            with self.assertRaisesRegex(dc.DeployRejected, "not found"):
                gh.compare_status(SHA)


class HealthReleaseTests(DjangoTestCase):
    def test_release_prefers_override_then_render_commit(self):
        with mock.patch.dict(os.environ, {"RENDER_GIT_COMMIT": SHA}, clear=False):
            os.environ.pop("VORNEQ_RELEASE", None)
            self.assertEqual(release_identifier(), SHA)
        with mock.patch.dict(os.environ, {"VORNEQ_RELEASE": "abc1234", "RENDER_GIT_COMMIT": SHA}, clear=False):
            self.assertEqual(release_identifier(), "abc1234")

    def test_release_never_echoes_non_sha_values(self):
        with mock.patch.dict(os.environ, {"VORNEQ_RELEASE": "<script>", "RENDER_GIT_COMMIT": "main"}, clear=False):
            self.assertEqual(release_identifier(), "unknown")

    def test_health_endpoint_reports_render_commit(self):
        with mock.patch.dict(os.environ, {"RENDER_GIT_COMMIT": SHA}, clear=False):
            os.environ.pop("VORNEQ_RELEASE", None)
            payload = self.client.get(reverse("health")).json()
        self.assertEqual(payload["release"], SHA)


class TriggerTimeRevalidationTests(TestCase):
    """G4-TOCTOU-T01..T15: "trigger" repeats the full preflight right before the hook."""

    AUTH = "OWNER-AUTH-DEPLOY-TEST-01"
    OWN_ID = 900
    STAGING_HOOK = "https://api.render.com/deploy/srv-dbm7dvc9v7es7393g70g?key=abc"
    PROD_HOOK = "https://api.render.com/deploy/srv-dadn07eq1p3s73eccau0?key=abc"

    def env(self, **overrides):
        base = {
            "GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r",
            "GITHUB_ACTOR": OWNER, "GITHUB_TRIGGERING_ACTOR": OWNER,
            "DEPLOY_AUTH_ISSUE": "448",
            "STAGING_BASE_URL": "https://staging.example.test",
            "PRODUCTION_BASE_URL": "https://production.example.test",
            "RENDER_DEPLOY_HOOK_URL": self.STAGING_HOOK,
        }
        base.update(overrides)
        return base

    def gh(self, *, comments=None, checks=None, compare="ahead", deployments=None, staged=True):
        gh = mock.Mock()
        gh.compare_status.return_value = compare
        gh.check_runs.return_value = checks if checks is not None else [
            {"name": n, "status": "completed", "conclusion": "success", "completed_at": T0}
            for n in dc.REQUIRED_MAIN_CHECKS]
        gh.issue_comments.return_value = comments if comments is not None else [
            comment(auth("staging", auth_id=self.AUTH)),
            comment(auth("production", auth_id="OWNER-AUTH-DEPLOY-PROD-01"), cid=2)]
        own = {"id": self.OWN_ID, "description": f"authorized by {self.AUTH}"}
        records = deployments if deployments is not None else {"staging": [own], "production": []}

        def list_deployments(env, sha=None):
            if sha is not None:  # staging prerequisite lookup for production
                return [{"id": 1}] if staged else []
            return records.get(env, [])

        gh.deployments.side_effect = list_deployments
        gh.deployment_statuses.return_value = [{"state": "success"}]
        return gh

    def run_trigger(self, gh, *, env="staging", expect=AUTH, deployment_id=OWN_ID, live=None, environ=None,
                    hook_status=200):
        argv = ["trigger", "--environment", env, "--sha", SHA]
        if expect is not None:
            argv += ["--expect-auth-id", expect]
        if deployment_id is not None:
            argv += ["--deployment-id", str(deployment_id)]
        response = mock.MagicMock(status=hook_status)
        response.__enter__.return_value = response
        with mock.patch.dict(os.environ, environ or self.env(), clear=True), \
                mock.patch.object(dc, "GitHub", return_value=gh), \
                mock.patch.object(dc, "fetch_release", return_value=live), \
                mock.patch.object(dc.urllib.request, "urlopen", return_value=response) as urlopen:
            code = dc.main(argv)
        return code, urlopen

    def assert_denied_before_hook(self, result):
        code, urlopen = result
        self.assertEqual(code, 1)
        urlopen.assert_not_called()

    # T01
    def test_t01_same_authorization_triggers_hook_once(self):
        code, urlopen = self.run_trigger(self.gh())
        self.assertEqual(code, 0)
        urlopen.assert_called_once()
        self.assertIn("ref=" + SHA, urlopen.call_args[0][0].full_url)

    # T02
    def test_t02_changed_authorization_id_denied(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(), expect="OWNER-AUTH-DEPLOY-OTHER-02"))

    # T03 / T12 — revoked after preflight and after the deployment record was created
    def test_t03_t12_revoked_after_record_denied_before_hook(self):
        comments = [comment(auth("staging", auth_id=self.AUTH)),
                    comment(f"OWNER-AUTH-DEPLOY-REVOKE {self.AUTH}", cid=3, created=T1)]
        self.assert_denied_before_hook(self.run_trigger(self.gh(comments=comments)))

    def test_edited_authorization_denied(self):
        comments = [comment(auth("staging", auth_id=self.AUTH), updated=T1)]
        self.assert_denied_before_hook(self.run_trigger(self.gh(comments=comments)))

    # T04
    def test_t04_required_check_no_longer_green_denied(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(checks=[])))

    # T05
    def test_t05_sha_no_longer_on_main_denied(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(compare="diverged")))

    # T06
    def test_t06_github_api_unavailable_denied(self):
        gh = self.gh()
        gh.compare_status.side_effect = urllib.error.URLError("down")
        self.assert_denied_before_hook(self.run_trigger(gh))

    # T07
    def test_t07_sha_already_live_denied(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(), live=SHA[:12]))

    # T08
    def test_t08_production_without_successful_staging_denied(self):
        own = {"id": self.OWN_ID, "description": "authorized by OWNER-AUTH-DEPLOY-PROD-01"}
        gh = self.gh(deployments={"staging": [], "production": [own]}, staged=False)
        self.assert_denied_before_hook(self.run_trigger(
            gh, env="production", expect="OWNER-AUTH-DEPLOY-PROD-01",
            environ=self.env(RENDER_DEPLOY_HOOK_URL=self.PROD_HOOK)))

    def test_t08_production_with_staging_and_prod_hook_triggers(self):
        own = {"id": self.OWN_ID, "description": "authorized by OWNER-AUTH-DEPLOY-PROD-01"}
        gh = self.gh(deployments={"staging": [], "production": [own]}, staged=True)
        code, urlopen = self.run_trigger(gh, env="production", expect="OWNER-AUTH-DEPLOY-PROD-01",
                                         environ=self.env(RENDER_DEPLOY_HOOK_URL=self.PROD_HOOK))
        self.assertEqual(code, 0)
        urlopen.assert_called_once()

    # T09
    def test_t09_invalid_environment_rejected(self):
        with self.assertRaises(SystemExit):
            dc.main(["trigger", "--environment", "prod", "--sha", SHA, "--expect-auth-id", self.AUTH,
                     "--deployment-id", "1"])

    def test_t09_missing_base_url_denied(self):
        env = self.env()
        del env["STAGING_BASE_URL"]
        self.assert_denied_before_hook(self.run_trigger(self.gh(), environ=env))

    # T10
    def test_t10_hook_of_other_service_denied(self):
        self.assert_denied_before_hook(self.run_trigger(
            self.gh(), environ=self.env(RENDER_DEPLOY_HOOK_URL=self.PROD_HOOK)))

    # T11 — replay: another deployment already used this authorization
    def test_t11_concurrent_or_replayed_authorization_denied(self):
        own = {"id": self.OWN_ID, "description": f"authorized by {self.AUTH}"}
        other = {"id": 777, "description": f"authorized by {self.AUTH}"}
        gh = self.gh(deployments={"staging": [other, own]})
        self.assert_denied_before_hook(self.run_trigger(gh))

    def test_t11_unknown_own_deployment_id_denied(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(), deployment_id=12345))

    def test_t11_own_record_with_other_authorization_denied(self):
        mine = {"id": self.OWN_ID, "description": "authorized by OWNER-AUTH-DEPLOY-OTHER-02"}
        self.assert_denied_before_hook(self.run_trigger(self.gh(deployments={"staging": [mine]})))

    # T13
    def test_t13_hook_http_error_fails(self):
        code, urlopen = self.run_trigger(self.gh(), hook_status=500)
        self.assertEqual(code, 1)
        urlopen.assert_called_once()

    # T14
    def test_t14_non_owner_dispatch_denied(self):
        self.assert_denied_before_hook(self.run_trigger(
            self.gh(), environ=self.env(GITHUB_ACTOR="someone", GITHUB_TRIGGERING_ACTOR="someone")))

    # T15
    def test_t15_missing_hook_secret_denied(self):
        env = self.env()
        del env["RENDER_DEPLOY_HOOK_URL"]
        self.assert_denied_before_hook(self.run_trigger(self.gh(), environ=env))

    def test_trigger_requires_revalidation_arguments(self):
        self.assert_denied_before_hook(self.run_trigger(self.gh(), expect=None))
        self.assert_denied_before_hook(self.run_trigger(self.gh(), deployment_id=None))
        self.assert_denied_before_hook(self.run_trigger(self.gh(), deployment_id="abc"))

    def test_revalidation_arguments_rejected_for_other_commands(self):
        with mock.patch.dict(os.environ, self.env(), clear=True):
            self.assertEqual(dc.main(["verify", "--environment", "staging", "--sha", SHA,
                                      "--expect-auth-id", self.AUTH]), 1)
            self.assertEqual(dc.main(["watch", "--deployment-id", "1"]), 1)

    def test_hook_secret_never_printed(self):
        with mock.patch("sys.stdout") as stdout, mock.patch("sys.stderr") as stderr:
            self.run_trigger(self.gh())
            self.run_trigger(self.gh(), environ=self.env(RENDER_DEPLOY_HOOK_URL=self.PROD_HOOK))
        printed = "".join(str(c) for c in stdout.write.call_args_list + stderr.write.call_args_list)
        self.assertNotIn("key=abc", printed)
        self.assertNotIn("api.render.com/deploy", printed)

    def test_workflow_passes_revalidation_context_to_trigger(self):
        workflow = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "deploy.yml").read_text()
        deploy_job = workflow[workflow.index("\n  deploy:\n"):]
        record = deploy_job.index("name: Record GitHub deployment")
        trigger = deploy_job.index("name: Trigger Render deploy of the authorized SHA")
        verify = deploy_job.index("name: Wait until /health/ reports the SHA")
        self.assertLess(record, trigger)
        step = deploy_job[trigger:verify]
        for required in ('GITHUB_TOKEN: ${{ github.token }}', 'DEPLOY_AUTH_ISSUE: "448"',
                         "STAGING_BASE_URL: ${{ vars.STAGING_BASE_URL }}",
                         "PRODUCTION_BASE_URL: ${{ vars.PRODUCTION_BASE_URL }}",
                         "DEPLOYMENT_ID: ${{ steps.record.outputs.id }}",
                         '--expect-auth-id "$AUTH_ID"', '--deployment-id "$DEPLOYMENT_ID"'):
            self.assertIn(required, step)
        permissions = deploy_job[:record]
        self.assertIn("actions: read", permissions)
        preflight_job = workflow[:workflow.index("\n  deploy:\n")]
        self.assertIn("actions: read", preflight_job)
        self.assertNotIn("actions: write", workflow)
        self.assertIn("issues: read", permissions)
        self.assertNotIn("issues: write", permissions)
        self.assertNotIn("checks: write", permissions)
