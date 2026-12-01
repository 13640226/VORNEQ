"""Synthetic durable-anchor contract; no real release grants or transport."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from scripts.worker_external_anchor_lab import openssl
from scripts import ops06b_migration_anchor_lab as lab
from scripts.worker_release_governance import Hold


def binding(n=1, target="lab-staging"):
    return dict(release=f"lab-release-{n}", comment=f"lab-comment-{n}",
                target=target, source="a"*40, plan="b"*64,
                backup="c"*64, owner_body="d"*64)


class DurableMigrationAnchorTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"VORNEQ_OPS06B_LAB": lab.MODE})
        env.start()
        self.addCleanup(env.stop)
        for name in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT",
                     "DATABASE_URL", "GH_TOKEN", "GITHUB_TOKEN",
                     "VORNEQ_AI_LEDGER_DATABASE_URL"):
            os.environ.pop(name, None)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.w, self.a = self.root / "w.db", self.root / "a.db"
        self.key, self.pub = self.root / "signer.pem", self.root / "trusted.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.key.chmod(0o600)
        openssl("pkey", "-in", self.key, "-pubout", "-out", self.pub)
        self.pin = lab.fingerprint(self.pub)
        first = lab.signed(self.key, 0, lab.ZERO, "genesis", None)
        self.genesis = lab.digest(first[1], first[2])
        lab.bootstrap(self.w, first)
        lab.bootstrap(self.a, first)

    def coordinator(self):
        return lab.FixtureCoordinator(self.w, self.a, self.key, self.pub,
                                      self.pin, self.genesis)

    def complete(self, c, head, m, outcome="synthetic_success"):
        return c.synthetic_outcome(c.reserve(head, m), m, outcome)

    def test_multiple_grants_and_reopen(self):
        head = self.complete(self.coordinator(), self.genesis, binding())
        head = self.complete(self.coordinator(), head, binding(2), "synthetic_failed")
        rows, actual, pending = self.coordinator().observe(self.a)
        self.assertEqual(len(rows), 5)
        self.assertEqual(head, actual)
        self.assertIsNone(pending)

    def test_release_and_comment_global_replay(self):
        head = self.complete(self.coordinator(), self.genesis, binding())
        for field in ("release", "comment"):
            replay = binding(2, "lab-other-db")
            replay[field] = binding()[field]
            with self.assertRaisesRegex(Hold, "GLOBAL_REPLAY"):
                self.coordinator().reserve(head, replay)
        self.assertEqual(len(self.coordinator().observe(self.w)[0]), 3)

    def test_pending_blocks_new_release_even_for_other_database(self):
        head = self.coordinator().reserve(self.genesis, binding())
        with self.assertRaisesRegex(Hold, "UNRESOLVED_OUTCOME_HOLD"):
            self.coordinator().reserve(head, binding(2, "lab-other-db"))

    def test_wrong_outcome_binding(self):
        head = self.coordinator().reserve(self.genesis, binding())
        with self.assertRaisesRegex(Hold, "OUTCOME_BINDING"):
            self.coordinator().synthetic_outcome(head, binding(2), "synthetic_success")
        with self.assertRaisesRegex(Hold, "OUTCOME_NOT_PROVEN"):
            self.coordinator().synthetic_outcome(head, binding(), "unknown")

    def test_timeout_after_witness_burn(self):
        with self.assertRaisesRegex(Hold, "TIMEOUT"):
            self.coordinator().reserve(self.genesis, binding(), "after_burn")
        with self.assertRaisesRegex(Hold, "WITNESS_DIVERGENCE"):
            self.coordinator().reserve(self.genesis, binding(2))

    def test_timeout_after_public_cas_holds_on_reopen(self):
        with self.assertRaisesRegex(Hold, "UNKNOWN_OUTCOME"):
            self.coordinator().reserve(self.genesis, binding(), "after_cas")
        c = self.coordinator()
        _, head, _ = c.observe(self.a)
        with self.assertRaisesRegex(Hold, "UNCONFIRMED_WITNESS_HOLD"):
            c.synthetic_outcome(head, binding(), "synthetic_success")

    def test_terminal_cas_timeout_cannot_unlock_next_grant(self):
        head = self.coordinator().reserve(self.genesis, binding())
        with self.assertRaisesRegex(Hold, "UNKNOWN_OUTCOME"):
            self.coordinator().synthetic_outcome(head, binding(), "synthetic_success", "readback")
        c = self.coordinator()
        _, head, _ = c.observe(self.a)
        with self.assertRaisesRegex(Hold, "UNCONFIRMED_WITNESS_HOLD"):
            c.reserve(head, binding(2))

    def test_public_restore_detected(self):
        old = self.root / "old.db"
        shutil.copyfile(self.a, old)
        self.complete(self.coordinator(), self.genesis, binding())
        shutil.copyfile(old, self.a)
        with self.assertRaisesRegex(Hold, "WITNESS_DIVERGENCE"):
            self.coordinator().reserve(self.genesis, binding(2))

    def test_witness_restore_detected(self):
        old = self.root / "old.db"
        shutil.copyfile(self.w, old)
        head = self.complete(self.coordinator(), self.genesis, binding())
        shutil.copyfile(old, self.w)
        with self.assertRaisesRegex(Hold, "WITNESS_DIVERGENCE"):
            self.coordinator().reserve(head, binding(2))

    def test_stale_head_refused(self):
        self.coordinator().reserve(self.genesis, binding())
        with self.assertRaisesRegex(Hold, "EXPECTED_HEAD_CAS_CONFLICT"):
            self.coordinator().reserve(self.genesis, binding(2))

    def test_wrong_signer_and_genesis_refused(self):
        with self.assertRaisesRegex(Hold, "SIGNER_PIN_MISMATCH"):
            lab.FixtureCoordinator(self.w, self.a, self.key, self.pub,
                                   "0"*64, self.genesis).reserve(self.genesis, binding())
        with self.assertRaisesRegex(Hold, "GENESIS_PIN"):
            lab.FixtureCoordinator(self.w, self.a, self.key, self.pub,
                                   self.pin, "0"*64).reserve(self.genesis, binding())

    def test_append_only_and_missing_store(self):
        c = self.coordinator()
        with self.assertRaisesRegex(Hold, "JOURNAL_UNAVAILABLE"):
            with lab.tx(self.w, True) as db:
                db.execute("DELETE FROM checkpoint")
        self.a.unlink()
        with self.assertRaisesRegex(Hold, "JOURNAL_UNAVAILABLE"):
            c.reserve(self.genesis, binding())
        self.assertFalse(self.a.exists())

    def test_concurrent_competing_releases(self):
        def attempt(n):
            try:
                self.coordinator().reserve(self.genesis, binding(n))
                return True
            except Hold:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            result = list(pool.map(attempt, range(1, 13)))
        self.assertEqual(sum(result), 1)
        self.assertEqual(len(self.coordinator().observe(self.w)[0]), 2)
        self.assertEqual(self.coordinator().observe(self.w), self.coordinator().observe(self.a))

    def test_hosted_and_nonfixture_refused(self):
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": "synthetic"}):
            with self.assertRaisesRegex(Hold, "OPS06B_LAB_ONLY"):
                self.coordinator()
        invalid = binding()
        invalid["release"] = "not-a-fixture"
        with self.assertRaisesRegex(Hold, "SYNTHETIC_ID_REQUIRED"):
            self.coordinator().reserve(self.genesis, invalid)

    def test_separation_and_no_implicit_bootstrap(self):
        with self.assertRaisesRegex(Hold, "TRUST_DOMAINS_NOT_SEPARATE"):
            lab.FixtureCoordinator(self.w, self.w, self.key, self.pub, self.pin, self.genesis)
        first = lab.signed(self.key, 0, lab.ZERO, "genesis", None)
        with self.assertRaises(FileExistsError):
            lab.bootstrap(self.w, first)
