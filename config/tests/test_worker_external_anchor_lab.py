"""Test-only Ed25519 checkpoints and rollback detection."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import patch

from scripts import worker_external_anchor_lab as a
from scripts.worker_release_governance import Hold

B = ("LAB-AUTH-001", "a"*40, 1, "b"*64)
OTHER = ("LAB-AUTH-002", "a"*40, 1, "b"*64)


class AnchorTests(TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"VORNEQ_C3_ANCHOR_LAB": a.MODE,
                                          "PATH": os.environ.get("PATH", os.defpath)},
                              clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.anchor = a.LabAnchor.bootstrap(self.root)

    def test_signed_sequence_and_restart(self):
        self.assertEqual(self.anchor.current()[0], 0)
        self.anchor.reserve(B)
        self.assertEqual(a.LabAnchor.open(self.root).current()[0], 1)
        self.anchor.complete(B)
        self.assertEqual(a.LabAnchor.open(self.root).current()[0], 2)
        for binding in (B, OTHER):
            with self.assertRaises(Hold):
                self.anchor.reserve(binding)
        with self.assertRaises(Hold):
            self.anchor.complete(B)

    def test_atomic_competition(self):
        def run(b):
            try:
                self.anchor.reserve(b)
                return "win"
            except Hold:
                return "hold"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, (B, OTHER))), ["hold", "win"])
        self.assertEqual(self.anchor.current()[0], 1)

    def test_crash_after_witness_commit(self):
        def fail():
            raise Hold("SIMULATED_CRASH")
        with self.assertRaisesRegex(Hold, "SIMULATED_CRASH"):
            self.anchor.reserve(B, fail)
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            self.anchor.current()
        for binding in (B, OTHER):
            with self.assertRaises(Hold):
                self.anchor.reserve(binding)

    def test_anchor_rollback(self):
        backup = self.root / "stale"
        shutil.copyfile(self.anchor.anchor, backup)
        self.anchor.reserve(B)
        self.anchor.complete(B)
        shutil.copyfile(backup, self.anchor.anchor)
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            self.anchor.reserve(OTHER)

    def test_offline_rollback(self):
        backup = self.root / "stale"
        shutil.copyfile(self.anchor.offline, backup)
        self.anchor.reserve(B)
        shutil.copyfile(backup, self.anchor.offline)
        with self.assertRaisesRegex(Hold, "DIVERGENCE"):
            self.anchor.reserve(B)

    def test_missing_store_not_recreated(self):
        self.anchor.offline.unlink()
        with self.assertRaises(Hold):
            self.anchor.reserve(B)
        self.assertFalse(self.anchor.offline.exists())

    def test_signature_tamper(self):
        self.anchor.reserve(B)
        with closing(sqlite3.connect(self.anchor.anchor)) as db, db:
            db.execute("DROP TRIGGER no_update")
            db.execute("UPDATE checkpoint SET sig=zeroblob(64) WHERE seq=1")
        with self.assertRaises(Hold):
            self.anchor.current()

    def test_valid_signature_wrong_predecessor(self):
        self.anchor.reserve(B)
        body, sig = a.make(self.anchor.key, 2, a.ZERO, B)
        for path in (self.anchor.anchor, self.anchor.offline):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO checkpoint VALUES(2,?,?)", (body, sig))
        with self.assertRaisesRegex(Hold, "CHAIN_INVALID"):
            self.anchor.current()

    def test_valid_signature_sequence_gap(self):
        body, sig = a.make(self.anchor.key, 2, a.ZERO, B)
        for path in (self.anchor.anchor, self.anchor.offline):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO checkpoint VALUES(2,?,?)", (body, sig))
        with self.assertRaisesRegex(Hold, "SEQUENCE_INVALID"):
            self.anchor.current()

    def test_signed_boolean_sequence_rejected(self):
        _, head, _ = self.anchor.current()
        record = a.event(1, head, B)
        record["sequence"] = True
        body = a.canonical(record)
        sig = a.sign(self.anchor.key, body)
        for path in (self.anchor.anchor, self.anchor.offline):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO checkpoint VALUES(1,?,?)", (body, sig))
        with self.assertRaisesRegex(Hold, "CHAIN_INVALID"):
            self.anchor.current()

    def test_append_only_sql_guards(self):
        self.anchor.reserve(B)
        for path in (self.anchor.anchor, self.anchor.offline):
            for sql in ("UPDATE checkpoint SET sig=zeroblob(64) WHERE seq=1",
                        "DELETE FROM checkpoint WHERE seq=1"):
                with closing(sqlite3.connect(path)) as db, db, self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        self.assertEqual(self.anchor.current()[0], 1)

    def test_wrong_completion_binding(self):
        self.anchor.reserve(B)
        with self.assertRaises(Hold):
            self.anchor.complete(OTHER)
        self.assertEqual(self.anchor.current()[0], 1)

    def test_pg_failure_burns_grant(self):
        with self.assertRaisesRegex(Hold, "PG_WRITE_HOLD"):
            a.candidate(self.anchor, B, lambda *_: False, lambda *_: None)
        self.assertEqual(self.anchor.current()[0], 1)
        with self.assertRaises(Hold):
            self.anchor.reserve(OTHER)

    def test_hosted_guard(self):
        with patch.dict(os.environ, {"RENDER": "true"}), self.assertRaises(Hold):
            self.anchor.reserve(B)
