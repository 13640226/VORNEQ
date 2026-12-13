"""Real local Git receive-pack/CAS, simulated offline trust domain."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import tempfile
from unittest import TestCase
from unittest.mock import patch

from scripts import worker_operational_anchor_lab as g
from scripts import worker_external_anchor_lab as cp
from scripts.worker_release_governance import Hold

B = ("LAB-AUTH-001", "a" * 40, 1, "b" * 64)
OTHER = ("LAB-AUTH-002", "a" * 40, 1, "b" * 64)


class GitAnchorTests(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"PATH": os.environ.get("PATH", os.defpath),
            "HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1",
            "VORNEQ_C3_ANCHOR_LAB": cp.MODE,
            "VORNEQ_C3_OPERATIONAL_ANCHOR_LAB": g.MODE}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.offline = self.root / "offline"
        self.server = self.root / "anchor.git"
        genesis, self.pin = g.init_offline(self.offline)
        self.pub = self.root / "pinned.pem"
        shutil.copyfile(self.offline / "trusted.pem", self.pub)
        g.init_server(self.server, self.pub, self.pin)
        self.genesis = self.prepare_push(g.NULL, genesis, "genesis")

    def read(self):
        tip = g.head(self.server)
        rows, _ = g.history(self.server, tip, self.pub, self.pin)
        return tip, rows

    def prepare_push(self, old, signed, name):
        client = self.root / name
        new = g.prepare(client, self.server, old, signed)
        g.push(client, self.server, new)
        return new

    def reserve(self):
        old, rows = self.read()
        signed = g.offline_advance(self.offline, self.pin, rows, 1, B)
        return self.prepare_push(old, signed, "reserved")

    def test_signed_append_sequence(self):
        old = self.reserve()
        _, rows = self.read()
        signed = g.offline_advance(self.offline, self.pin, rows, 2, B)
        self.prepare_push(old, signed, "completed")
        _, rows = self.read()
        self.assertEqual(g.compare_offline(self.offline, rows, self.pin)[0], 2)
        for binding in (B, OTHER):
            with self.assertRaises(Hold):
                g.offline_advance(self.offline, self.pin, rows, 1, binding)

    def test_receive_rejects_bad_signature(self):
        old, rows = self.read()
        body, sig = cp.make(self.offline / "signer.pem", 1,
                            cp.digest(*rows[-1][1:]), B)
        client = self.root / "invalid"
        new = g.prepare(client, self.server, old, (body, bytes(64)))
        with self.assertRaises(Hold):
            g.push(client, self.server, new)
        self.assertEqual(g.head(self.server), old)

    def test_receive_rejects_valid_signature_wrong_chain(self):
        old, _ = self.read()
        signed = cp.make(self.offline / "signer.pem", 1, cp.ZERO, B)
        with self.assertRaises(Hold):
            self.prepare_push(old, signed, "wrong-chain")
        self.assertEqual(g.head(self.server), old)

    def test_server_rejects_delete_rewrite_and_other_ref(self):
        tip = self.reserve()
        client = self.root / "reserved"
        for args in ((":" + g.REF,), ("+" + self.genesis + ":" + g.REF,),
                     (tip + ":refs/heads/other",)):
            with self.assertRaises(Hold):
                g.git(client, "push", str(self.server), *args)
        self.assertEqual(g.head(self.server), tip)

    def test_multi_ref_push_is_rejected(self):
        old, rows = self.read()
        signed = g.offline_advance(self.offline, self.pin, rows, 1, B)
        client = self.root / "multi"
        new = g.prepare(client, self.server, old, signed)
        with self.assertRaises(Hold):
            g.git(client, "push", "--atomic", str(self.server),
                  new + ":" + g.REF, new + ":refs/heads/other")
        self.assertEqual(g.head(self.server), old)
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            g.compare_offline(self.offline, rows, self.pin)

    def test_lost_push_outcome_is_not_a_new_grant(self):
        tip = self.reserve()
        _, rows = self.read()
        with self.assertRaisesRegex(Hold, "CAS_NO_NEW_UPDATE"):
            g.push(self.root / "reserved", self.server, tip)
        with self.assertRaises(Hold):
            g.offline_advance(self.offline, self.pin, rows, 1, B)

    def test_missing_signing_key_fails_closed(self):
        _, rows = self.read()
        (self.offline / "signer.pem").unlink()
        with self.assertRaisesRegex(Hold, "SIGNING_KEY_UNAVAILABLE"):
            g.offline_advance(self.offline, self.pin, rows, 1, B)

    def test_concurrent_git_cas(self):
        old, rows = self.read()
        signed = g.offline_advance(self.offline, self.pin, rows, 1, B)
        clients = [self.root / name for name in ("cas-a", "cas-b")]
        commits = [g.prepare(c, self.server, old, signed) for c in clients]
        self.assertNotEqual(*commits)
        def attempt(pair):
            try:
                g.push(pair[0], self.server, pair[1])
                return "win"
            except Hold:
                return "hold"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, zip(clients, commits))), ["hold", "win"])
        self.assertIn(g.head(self.server), commits)
        _, rows = self.read()
        self.assertEqual(g.compare_offline(self.offline, rows, self.pin)[0], 1)

    def test_offline_consumption_race(self):
        _, rows = self.read()
        def attempt(binding):
            try:
                g.offline_advance(self.offline, self.pin, rows, 1, binding)
                return "win"
            except Hold:
                return "hold"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, (B, OTHER))), ["hold", "win"])
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            g.compare_offline(self.offline, rows, self.pin)

    def test_admin_git_rollback_detected_by_offline(self):
        tip = self.reserve()
        # Simulate privileged storage rollback, not a supported release path.
        g.git(self.server, "update-ref", g.REF, self.genesis, tip)
        _, rows = self.read()
        for binding in (B, OTHER):
            with self.assertRaisesRegex(Hold, "DIVERGENCE"):
                g.offline_advance(self.offline, self.pin, rows, 1, binding)

    def test_offline_rollback_detected_by_git(self):
        backup = self.root / "witness-before.db"
        shutil.copyfile(self.offline / "witness.db", backup)
        self.reserve()
        shutil.copyfile(backup, self.offline / "witness.db")
        _, rows = self.read()
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            g.compare_offline(self.offline, rows, self.pin)

    def test_pin_substitution(self):
        other = self.root / "other-signer"
        g.init_offline(other)
        shutil.copyfile(other / "trusted.pem", self.pub)
        with self.assertRaisesRegex(Hold, "PIN_MISMATCH"):
            self.read()

    def test_key_permissions_and_git_tree(self):
        key = self.offline / "signer.pem"
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        _, rows = self.read()
        key.chmod(0o644)
        with self.assertRaisesRegex(Hold, "PERMISSIONS_INVALID"):
            g.offline_advance(self.offline, self.pin, rows, 1, B)
        self.assertEqual(g.git(self.server, "ls-tree", "--name-only", g.REF).splitlines(),
                         [b"checkpoint.json", b"checkpoint.sig"])

    def test_stale_expected_head_refused_before_append(self):
        old, rows = self.read()
        signed = g.offline_advance(self.offline, self.pin, rows, 1, B)
        self.prepare_push(old, signed, "winner")
        with self.assertRaisesRegex(Hold, "FETCH_CAS_REFUSED"):
            g.prepare(self.root / "stale-client", self.server, old, signed)

    def test_signing_key_symlink_and_hardlink_denied(self):
        _, rows = self.read()
        key = self.offline / "signer.pem"
        moved = self.root / "moved-key"
        key.rename(moved)
        key.symlink_to(moved)
        with self.assertRaisesRegex(Hold, "PERMISSIONS_INVALID"):
            g.offline_advance(self.offline, self.pin, rows, 1, B)
        key.unlink()
        os.link(moved, key)
        with self.assertRaisesRegex(Hold, "PERMISSIONS_INVALID"):
            g.offline_advance(self.offline, self.pin, rows, 1, B)
        self.assertEqual(g.compare_offline(self.offline, rows, self.pin)[0], 0)

    def test_signer_directory_permissions_denied(self):
        _, rows = self.read()
        self.offline.chmod(0o755)
        with self.assertRaisesRegex(Hold, "PERMISSIONS_INVALID"):
            g.offline_advance(self.offline, self.pin, rows, 1, B)

    def test_private_key_substitution_denied_without_consumption(self):
        _, rows = self.read()
        other = self.root / "other-private"
        g.init_offline(other)
        key = self.offline / "signer.pem"
        shutil.copyfile(other / "signer.pem", key)
        with self.assertRaises(Hold):
            g.offline_advance(self.offline, self.pin, rows, 1, B)
        self.assertEqual(g.compare_offline(self.offline, rows, self.pin)[0], 0)

    def test_extra_git_tree_entry_rejected(self):
        old, rows = self.read()
        signed = cp.make(self.offline / "signer.pem", 1, cp.digest(*rows[-1][1:]), B)
        client = self.root / "extra-tree"
        new = g.prepare(client, self.server, old, signed)
        entries = g.git(client, "ls-tree", new)
        blob = g.git(client, "hash-object", "-w", "--stdin", data=b"extra").strip()
        tree = g.git(client, "mktree",
                     data=entries + b"100644 blob " + blob + b"\textra.txt\n").decode().strip()
        invalid = g.git(client, "commit-tree", tree, "-p", old, "-m", "invalid tree").decode().strip()
        with self.assertRaisesRegex(Hold, "GIT_CHECKPOINT_TREE_INVALID"):
            g.push(client, self.server, invalid)
        self.assertEqual(g.head(self.server), old)

    def test_missing_signer_journal_fails_closed(self):
        _, rows = self.read()
        (self.offline / "witness.db").unlink()
        with self.assertRaises(Hold):
            g.offline_advance(self.offline, self.pin, rows, 1, B)
        self.assertFalse((self.offline / "witness.db").exists())

    def test_hosted_refused(self):
        with patch.dict(os.environ, {"RENDER": "true"}), self.assertRaises(Hold):
            self.read()
