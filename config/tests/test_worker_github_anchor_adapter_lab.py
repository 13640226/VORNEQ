"""Contract tests with synthetic GitHub observations and actual Ed25519."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import os
from pathlib import Path
import shutil
import tempfile
from unittest import TestCase
from unittest.mock import patch

from scripts import worker_external_anchor_lab as cp
from scripts import worker_operational_anchor_lab as gitlab
from scripts import worker_github_anchor_adapter_lab as g
from scripts.worker_release_governance import Hold

B = ("LAB-AUTH-001", "a" * 40, 1, "b" * 64)
OTHER = ("LAB-AUTH-002", "a" * 40, 1, "b" * 64)


class GitHubAdapterTests(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"PATH": os.environ.get("PATH", os.defpath),
            "VORNEQ_C3_ANCHOR_LAB": cp.MODE,
            "VORNEQ_C3_OPERATIONAL_ANCHOR_LAB": gitlab.MODE,
            "VORNEQ_C3_GITHUB_ADAPTER_LAB": g.MODE}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.offline = self.root / "offline"
        signed, self.pin = gitlab.init_offline(self.offline)
        self.pub = self.root / "pinned.pem"
        shutil.copyfile(self.offline / "trusted.pem", self.pub)
        self.genesis = g.fixture_commit(None, signed)
        self.api = g.FixtureGitHub(self.genesis)

    def reserve(self, binding=B, expected=None):
        return g.reserve(self.api, self.offline, self.pub, self.pin,
                         self.genesis.oid, expected or self.genesis.oid, binding)

    def assert_burned(self):
        self.api.fault = None
        self.api.read_fault_at = None
        before = self.api.writes
        for binding in (B, OTHER):
            with self.assertRaises(Hold):
                self.reserve(binding, self.api.commits[-1].oid)
        self.assertEqual(self.api.writes, before)

    def test_exact_cas_and_signed_readback(self):
        self.assertEqual(self.reserve(), "LAB_GITHUB_ANCHOR_RESERVED_LIVE_HOLD")
        self.assertEqual(self.api.writes, 1)
        self.assertEqual(self.api.reads, 3)
        payload = self.api.write_inputs[0]
        self.assertEqual(payload["expectedHeadOid"], self.genesis.oid)
        self.assertEqual(payload["branch"], {"repositoryNameWithOwner": g.REPOSITORY, "branchName": "anchor"})
        self.assertEqual([x["path"] for x in payload["fileChanges"]["additions"]],
                         ["checkpoint.json", "checkpoint.sig"])
        self.assert_burned()

    def test_ruleset_and_permission_drift(self):
        changes = [
            ("enforcement", "evaluate"), ("bypass_actors", [1]),
            ("rules", list(g.RULES[:-1])), ("include", ["refs/heads/*"]),
            ("exclude", [g.REF]), ("unknown_effective_rules", ["new-rule"]),
            ("rulesets_complete", False), ("repository_id", 1),
            ("ref", "refs/heads/main"), ("ruleset_id", 1),
        ]
        for key, value in changes:
            with self.subTest(key=key):
                self.api.policy = g.policy_fixture()
                self.api.policy[key] = value
                with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
                    self.reserve()
        for key, value in (("app_id", 1), ("installation_id", 1),
                           ("repository_ids", [g.REPO_ID, 2]),
                           ("token_kind", "personal"), ("expired", True),
                           ("suspended", True),
                           ("permissions", {"contents": "write", "administration": "write",
                                            "metadata": "read"})):
            with self.subTest(writer=key):
                self.api.policy = g.policy_fixture()
                self.api.policy["writer"][key] = value
                with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
                    self.reserve()
        self.api.policy = g.policy_fixture()
        self.api.policy["observer"]["permissions"]["contents"] = "write"
        with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
            self.reserve()
        self.assertEqual(self.api.writes, 0)
        self.assertEqual(cp.read(self.offline / "witness.db", self.pub)[1][0], 0)

    def test_wrong_expected_head(self):
        with self.assertRaisesRegex(Hold, "CAS_CONFLICT"):
            self.reserve(expected="f" * 40)
        self.assertEqual(self.api.writes, 0)

    def test_concurrent_reservations(self):
        def attempt(binding):
            try:
                return self.reserve(binding)
            except Hold:
                return "HOLD"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, (B, OTHER))),
                             ["HOLD", "LAB_GITHUB_ANCHOR_RESERVED_LIVE_HOLD"])
        self.assertEqual(self.api.writes, 1)

    def test_fixture_cas_rejects_stale_writer(self):
        self.reserve()
        with self.assertRaisesRegex(Hold, "CAS_CONFLICT"):
            self.api.create_commit_on_branch(self.api.write_inputs[0])
        self.assertEqual(len(self.api.commits), 2)

    def test_timeout_before_commit(self):
        self.api.fault = "before_commit"
        with self.assertRaisesRegex(Hold, "UNKNOWN_OUTCOME_NO_RETRY"):
            self.reserve()
        self.assertEqual(len(self.api.commits), 1)
        self.assert_burned()

    def test_timeout_after_commit(self):
        self.api.fault = "after_commit"
        with self.assertRaisesRegex(Hold, "UNKNOWN_OUTCOME_NO_RETRY"):
            self.reserve()
        self.assertEqual(len(self.api.commits), 2)
        self.assert_burned()

    def test_prewrite_observer_failure(self):
        self.api.read_fault_at = 2
        with self.assertRaisesRegex(Hold, "OBSERVER_UNAVAILABLE"):
            self.reserve()
        self.assertEqual(self.api.writes, 0)
        self.assert_burned()

    def test_readback_unavailable(self):
        self.api.read_fault_at = 3
        with self.assertRaisesRegex(Hold, "OBSERVER_UNAVAILABLE"):
            self.reserve()
        self.assertEqual(self.api.writes, 1)
        self.assert_burned()

    def test_wrong_response(self):
        self.api.fault = "wrong_response"
        with self.assertRaisesRegex(Hold, "READBACK_MISMATCH"):
            self.reserve()
        self.assert_burned()

    def test_readback_policy_drift(self):
        self.api.fault = "policy_drift"
        with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
            self.reserve()
        self.api.policy = g.policy_fixture()
        self.assert_burned()

    def test_unverified_readback(self):
        self.api.fault = "readback_unverified"
        with self.assertRaisesRegex(Hold, "COMMIT_INVALID"):
            self.reserve()
        self.assert_burned()

    def test_rollback_of_github_history(self):
        self.reserve()
        self.api.commits = (self.genesis,)
        self.assert_burned()

    def test_genesis_and_signature_pins(self):
        self.api.commits = (replace(self.genesis, oid="f" * 40),)
        with self.assertRaisesRegex(Hold, "COMMIT_INVALID"):
            self.reserve(expected="f" * 40)
        self.api.commits = (replace(self.genesis, files=(
            self.genesis.files[0], ("checkpoint.sig", bytes(64)))),)
        with self.assertRaises(Hold):
            self.reserve()
        self.assertEqual(self.api.writes, 0)

    def test_prewrite_policy_drift_burns_without_write(self):
        observe = self.api.observe

        def drift():
            if self.api.reads == 1:
                self.api.policy["bypass_actors"] = [g.APP_ID]
            return observe()

        with patch.object(self.api, "observe", side_effect=drift):
            with self.assertRaisesRegex(Hold, "PREWRITE_DRIFT"):
                self.reserve()
        self.api.policy = g.policy_fixture()
        self.assertEqual(self.api.writes, 0)
        self.assert_burned()

    def test_cas_conflict_after_second_observation(self):
        create = self.api.create_commit_on_branch

        def competing_write(payload):
            body, sig = cp.make(self.offline / "signer.pem", 1,
                                cp.digest(self.genesis.files[0][1], self.genesis.files[1][1]),
                                OTHER)
            self.api.commits += (g.fixture_commit(self.genesis.oid, (body, sig)),)
            return create(payload)

        with patch.object(self.api, "create_commit_on_branch", side_effect=competing_write):
            with self.assertRaisesRegex(Hold, "CAS_CONFLICT"):
                self.reserve()
        self.assertEqual(self.api.writes, 1)
        self.assert_burned()

    def test_mutation_scope_rejects_extra_files_and_other_branch(self):
        signed = cp.make(self.offline / "signer.pem", 1,
                         cp.digest(self.genesis.files[0][1], self.genesis.files[1][1]), B)
        original = g.cas_input(self.genesis.oid, signed)
        for change in ("branch", "repository", "extra", "delete", "path", "invalid_base64"):
            with self.subTest(change=change):
                payload = deepcopy(original)
                if change == "branch":
                    payload["branch"]["branchName"] = "main"
                elif change == "repository":
                    payload["branch"]["repositoryNameWithOwner"] = "lab-only/other"
                elif change == "extra":
                    payload["fileChanges"]["additions"].append({"path": "extra", "contents": "YQ=="})
                elif change == "delete":
                    payload["fileChanges"]["deletions"] = [{"path": "checkpoint.json"}]
                elif change == "path":
                    payload["fileChanges"]["additions"][0]["path"] = "other.json"
                else:
                    payload["fileChanges"]["additions"][0]["contents"] = "!"
                with self.assertRaises(Hold):
                    self.api.create_commit_on_branch(payload)
        self.assertEqual(self.api.commits, (self.genesis,))

    def test_readback_signed_but_different_binding(self):
        create = self.api.create_commit_on_branch

        def substitute(payload):
            create(payload)
            signed = cp.make(self.offline / "signer.pem", 1,
                             cp.digest(self.genesis.files[0][1], self.genesis.files[1][1]), OTHER)
            commit = g.fixture_commit(self.genesis.oid, signed)
            self.api.commits = (self.genesis, commit)
            return commit

        with patch.object(self.api, "create_commit_on_branch", side_effect=substitute):
            with self.assertRaisesRegex(Hold, "READBACK_MISMATCH"):
                self.reserve()
        self.assert_burned()

    def test_offline_witness_rollback_denied(self):
        backup = self.root / "before.db"
        shutil.copyfile(self.offline / "witness.db", backup)
        self.reserve()
        shutil.copyfile(backup, self.offline / "witness.db")
        self.assert_burned()

    def test_incomplete_or_excess_observer_identity_denied(self):
        for key, value in (("installation_id", g.INSTALLATION_ID),
                           ("repository_ids", [g.REPO_ID, 2]),
                           ("permissions", {"administration": "write", "contents": "read",
                                            "metadata": "read"})):
            self.api.policy = g.policy_fixture()
            self.api.policy["observer"][key] = value
            with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
                self.reserve()
        self.api.policy = g.policy_fixture()
        del self.api.policy["observer"]
        with self.assertRaisesRegex(Hold, "POLICY_DRIFT"):
            self.reserve()
        self.assertEqual(self.api.writes, 0)

    def test_malformed_history_rejected_before_consumption(self):
        for files in ((("checkpoint.json", self.genesis.files[0][1]), ("checkpoint.sig", "bad")),
                      (("checkpoint.json",), self.genesis.files[1]),
                      self.genesis.files + (("extra", b"x"),)):
            self.api.commits = (replace(self.genesis, files=files),)
            with self.assertRaisesRegex(Hold, "COMMIT_INVALID"):
                self.reserve()
        self.assertEqual(self.api.writes, 0)
        self.assertEqual(cp.read(self.offline / "witness.db", self.pub)[1][0], 0)

    def test_hosted_and_real_transport_refused(self):
        with patch.dict(os.environ, {"RENDER": "true"}), self.assertRaises(Hold):
            self.reserve()
        with self.assertRaisesRegex(Hold, "REAL_GITHUB_TRANSPORT"):
            g.reserve(object(), self.offline, self.pub, self.pin,
                      self.genesis.oid, self.genesis.oid, B)
