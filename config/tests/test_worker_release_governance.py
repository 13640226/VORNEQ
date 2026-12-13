"""C3 offline synthetic evidence, authorization and cross-connection race tests."""
import copy
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import worker_release_governance as g
from scripts import worker_release_preflight as p
from scripts.deploy_control import CI_MAIN_CHECKS, SECURITY_MAIN_CHECKS

NOW = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)
SHA = "a" * 40
AUTH = "C3-LAB-001"


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def evidence():
    return g.Evidence(
        service=g.SERVICE, sha=SHA, old_deployment="dep-old-001", old_sha="b"*40,
        barrier_id="barrier-001", web_service=g.WEB_SERVICE, web_sha=SHA,
        backup_receipt="c"*64, migration_receipt="d"*64,
        observed_at=iso(NOW-timedelta(seconds=30)), inventory_complete=True,
        old_process_count=0, running_jobs=0, unknown_paid_jobs=0, unresolved_reservations=0,
        web_gates_closed=True, worker_gates_closed=True, old_restart_blocked=True,
        auto_deploy_disabled=True, restore_verified=True, schema_verified=True, barrier_verified=True,
    )


def comment(e, auth=AUTH, id=1):
    return {"id": id, "user": {"login": g.OWNER, "type": "User"}, "author_association": "OWNER",
            "created_at": iso(NOW-timedelta(seconds=10)), "updated_at": iso(NOW-timedelta(seconds=10)),
            "body": f"OWNER-AUTH-WORKER-DEPLOY {auth} {g.ENVIRONMENT} {g.SERVICE} @ {SHA} EVIDENCE {e.digest()}"}


def inputs(e=None, auth=AUTH, id=1):
    e = e or evidence()
    return dict(actor=g.OWNER, triggering_actor=g.OWNER, main_sha=SHA, sha=SHA,
                checks=[dict(name=n, head_sha=SHA, status="completed", conclusion="success")
                        for n in sorted(g.REQUIRED_CHECKS)],
                evidence=e, comments=[comment(e, auth, id)], auth_id=auth, now=NOW)


class WorkerReleasePolicyTests(unittest.TestCase):
    def test_exact_owner_and_evidence(self):
        self.assertEqual(g.validate_release(**inputs()), 1)

    def test_wrong_actor_sha_or_check(self):
        for key, value in (("actor", "other"), ("triggering_actor", "other"),
                           ("main_sha", "b"*40), ("sha", "a"*7), ("checks", [])):
            with self.subTest(key=key), self.assertRaises(g.Hold):
                g.validate_release(**(inputs() | {key: value}))
        for modification in ({"head_sha": "b"*40}, {"status": "in_progress"}, {"conclusion": "failure"}):
            args = inputs()
            args["checks"][0].update(modification)
            with self.assertRaises(g.Hold):
                g.validate_release(**args)
        args = inputs()
        args["checks"].append(args["checks"][0])
        with self.assertRaises(g.Hold):
            g.validate_release(**args)

    def test_every_quiescence_and_receipt_condition_fails_closed(self):
        base = evidence()
        mutations = {"service": "srv-other", "sha": "b"*40, "old_deployment": "",
                     "old_sha": SHA, "barrier_id": "", "web_service": g.SERVICE, "web_sha": "b"*40,
                     "backup_receipt": "", "migration_receipt": "x"*64,
                     "observed_at": iso(NOW-timedelta(minutes=6)),
                     "inventory_complete": False, "old_process_count": 1, "running_jobs": 1,
                     "unknown_paid_jobs": 1, "unresolved_reservations": 1, "web_gates_closed": False,
                     "worker_gates_closed": False, "old_restart_blocked": False, "auto_deploy_disabled": False,
                     "restore_verified": False, "schema_verified": False, "barrier_verified": False}
        for key, value in mutations.items():
            with self.subTest(key=key), self.assertRaises(g.Hold):
                g.validate_release(**inputs(replace(base, **{key: value})))
        for key, value in (("old_process_count", False), ("inventory_complete", 1),
                           ("observed_at", iso(NOW+timedelta(seconds=1)))):
            with self.subTest(key=key), self.assertRaises(g.Hold):
                g.validate_release(**inputs(replace(base, **{key: value})))

    def test_grant_rejects_nonowner_edited_expired_revoked_duplicate_wrong_digest(self):
        for change in ({"author_association": "MEMBER"}, {"user": {"login": g.OWNER, "type": "Bot"}},
                       {"updated_at": iso(NOW)}, {"created_at": iso(NOW-timedelta(hours=1)),
                                               "updated_at": iso(NOW-timedelta(hours=1))}):
            args = inputs()
            args["comments"][0].update(change)
            with self.assertRaises(g.Hold):
                g.validate_release(**args)
        args = inputs()
        revoke = comment(evidence(), id=2)
        revoke["body"] = f"OWNER-AUTH-WORKER-REVOKE {AUTH}"
        for comments in ([args["comments"][0], revoke], [args["comments"][0], comment(evidence(), id=3)],
                         [args["comments"][0], args["comments"][0]]):
            with self.assertRaises(g.Hold):
                g.validate_release(**(args | {"comments": comments}))
        args["evidence"] = replace(evidence(), barrier_id="barrier-002")
        with self.assertRaises(g.Hold):
            g.validate_release(**args)

    def test_journal_replay_crash_and_parallel_grants(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "lab.sqlite3")
            first = g.LabJournal(path)
            second = g.LabJournal(path)
            barrier = threading.Barrier(2)
            def attempt(journal, auth, id):
                barrier.wait(timeout=5)
                try:
                    return journal.authorize_lab(**inputs(auth=auth, id=id))
                except g.Hold:
                    return "HOLD"
            with ThreadPoolExecutor(max_workers=2) as pool:
                a = pool.submit(attempt, first, AUTH, 1)
                b = pool.submit(attempt, second, "C3-LAB-002", 2)
                self.assertCountEqual([a.result(timeout=10), b.result(timeout=10)],
                                      ["LAB_RECEIPT_COMMITTED_LIVE_TRIGGER_DISABLED", "HOLD"])
            # New independent instance models a restarted/crashed orchestrator.
            for auth, id in ((AUTH, 1), ("C3-LAB-002", 2), ("C3-LAB-003", 3)):
                with self.assertRaises(g.Hold):
                    g.LabJournal(path).authorize_lab(**inputs(auth=auth, id=id))
            self.assertFalse(hasattr(first, "clear"))

    def test_failed_validation_does_not_consume(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = g.LabJournal(Path(temp, "lab.sqlite3"))
            with self.assertRaises(g.Hold):
                journal.authorize_lab(**inputs(replace(evidence(), old_process_count=1)))
            self.assertEqual(journal.authorize_lab(**inputs()),
                             "LAB_RECEIPT_COMMITTED_LIVE_TRIGGER_DISABLED")


class WorkerGithubPreflightTests(unittest.TestCase):
    def mock_github(self):
        gh = Mock()
        branch = {"protected": True, "commit": {"sha": SHA}}
        rules = [{"type": "pull_request"}, {"type": "required_status_checks", "parameters": {
            "strict_required_status_checks_policy": True, "required_status_checks": [
                {"context": n, "integration_id": 15368}
                for n in sorted(CI_MAIN_CHECKS | SECURITY_MAIN_CHECKS | {"merge-authorization"})]}}]
        gh.request.side_effect = lambda method, path: copy.deepcopy(
            branch if path == "/branches/main" else rules)
        gh.deployments.return_value = [{"sha": SHA, "environment": "staging", "id": 12}]
        gh.deployment_statuses.return_value = [{"state": "success"}]
        return gh, branch, rules

    def test_checks_include_worker_and_exact_main(self):
        gh, _, _ = self.mock_github()
        self.assertEqual(p.verify_github(gh, SHA, g.OWNER, g.OWNER, "refs/heads/main"),
                         "WORKER_GITHUB_PREFLIGHT_PASS")
        self.assertIn("worker-dependencies (3.14)", gh._workflow_jobs.call_args_list[0].args[2])
        self.assertTrue(all(call.args[0] == "GET" for call in gh.request.call_args_list))

    def test_no_owner_no_main_no_rules_no_staging_no_ci(self):
        for actor, triggering, ref in (("other", g.OWNER, "refs/heads/main"),
                                      (g.OWNER, "other", "refs/heads/main"),
                                      (g.OWNER, g.OWNER, "refs/heads/feature")):
            gh, _, _ = self.mock_github()
            with self.assertRaises(g.Hold):
                p.verify_github(gh, SHA, actor, triggering, ref)
            gh.request.assert_not_called()
        for case in ("branch", "rules", "stage", "ci"):
            gh, branch, rules = self.mock_github()
            if case == "branch":
                branch["protected"] = False
            if case == "rules":
                rules[1]["parameters"]["required_status_checks"][0]["integration_id"] = 0
            if case == "stage":
                gh.deployments.return_value = []
            if case == "ci":
                gh._workflow_jobs.side_effect = g.Hold("CI_HOLD")
            with self.subTest(case=case), self.assertRaises(g.Hold):
                p.verify_github(gh, SHA, g.OWNER, g.OWNER, "refs/heads/main")

    def test_even_green_github_never_enables_live_release(self):
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": p.REPO}), patch.object(p, "GitHub"), \
                patch.object(p, "verify_github", return_value="PASS"):
            self.assertEqual(p.main(), 1)
        self.assertFalse(hasattr(p, "trigger_hook"))
