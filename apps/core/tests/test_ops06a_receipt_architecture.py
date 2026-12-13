"""OPS-06A: disposable PostgreSQL evidence, NOT a hosted migration runner."""
import json
import os
import uuid
from unittest import skipUnless

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

LOCK = 202612010509  # same database-wide lock as OPS-05D, independent of plan
EVENT = "ops06a.lab.synthetic_consumption"
TARGETS = [("ai_core", "0009_conversation_attachment"), ("memory", "0001_initial")]
EXPECTED = [
    ("ai_core", "0007_image_job_lease_recovery", False),
    ("ai_core", "0008_conversation_selected_model", False),
    ("ai_core", "0009_conversation_attachment", False),
    ("memory", "0001_initial", False),
]


def query(conn, sql, args=()):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() if cur.description else []


@skipUnless(connection.vendor == "postgresql", "real PostgreSQL receipt/DDL test")
class TargetReceiptArchitectureTests(TransactionTestCase):
    def setUp(self):
        super().setUp()
        # This test suite must NEVER run against a live database.
        self.assertEqual(settings.VORNEQ_ENV, "development")
        self.assertFalse(any(k.startswith("RENDER") for k in os.environ))
        self.assertTrue(str(connection.settings_dict["NAME"]).startswith("test_"))
        self.assertEqual(query(connection, "SELECT current_database()")[0][0],
                         connection.settings_dict["NAME"])

    def ids(self, release, comment):
        return [uuid.uuid5(uuid.NAMESPACE_URL, "vorneq:ops06a:lab:" + kind + ":" + value)
                for kind, value in (("release", release), ("comment", comment))]

    def insert_pair(self, receipt, release, comment):
        # Synthetic IDs only. One SQL statement: a collision on either key
        # rolls back both inserts. Never ON CONFLICT DO NOTHING for the pair.
        self.assertTrue(receipt.get_autocommit())
        self.assertEqual(query(receipt, "SELECT current_database()")[0][0],
                         connection.settings_dict["NAME"])
        self.assertNotEqual(query(receipt, "SELECT pg_backend_pid()"),
                            query(connection, "SELECT pg_backend_pid()"))
        ids = self.ids(release, comment)
        values = []
        for rid, kind in zip(ids, ("release", "comment")):
            values.extend([rid, EVENT, json.dumps({"kind": "synthetic_lab"}),
                           json.dumps({"kind": kind}), release,
                           json.dumps({"comment": comment})])
        row = "(%s,1,%s,%s::jsonb,%s::jsonb,'granted','OPS06A_LAB_ONLY',%s,%s::jsonb,'security',now())"
        result = query(receipt, """INSERT INTO public.audit_auditevent
            (event_id,schema_version,event_name,actor,target,outcome,reason_code,
             correlation_id,metadata,retention_class,timestamp) VALUES """
            + row + "," + row + " RETURNING event_id", values)
        self.assertEqual({r[0] for r in result}, set(ids))

    def test_pair_is_atomic_and_lock_is_plan_independent(self):
        receipt = connection.copy(alias="ops06a_lab_receipt")
        self.addCleanup(receipt.close)
        receipt.ensure_connection()
        with transaction.atomic():
            self.assertTrue(query(connection, "SELECT pg_try_advisory_xact_lock(%s)", [LOCK])[0][0])
            self.assertFalse(query(receipt, "SELECT pg_try_advisory_xact_lock(%s)", [LOCK])[0][0])
            self.insert_pair(receipt, "release-A", "comment-A")
            transaction.set_rollback(True)
        self.assertEqual(query(connection, "SELECT count(*) FROM audit_auditevent WHERE event_name=%s", [EVENT]), [(2,)])
        for release, comment in (("release-A", "comment-B"), ("release-B", "comment-A")):
            with self.assertRaises(IntegrityError):
                self.insert_pair(receipt, release, comment)
            self.assertEqual(query(connection, "SELECT count(*) FROM audit_auditevent WHERE event_name=%s", [EVENT]), [(2,)])
        self.assertTrue(query(receipt, "SELECT pg_try_advisory_xact_lock(%s)", [LOCK])[0][0])

    def test_exact_application_plan_and_receipt_survives_ddl_rollback(self):
        executor = MigrationExecutor(connection)
        applied = set(executor.loader.applied_migrations)
        leaves = [node for node in executor.loader.graph.leaf_nodes() if node in applied]
        receipt = connection.copy(alias="ops06a_lab_receipt")
        try:
            executor.migrate([("ai_core", "0006_message_feedback"), ("memory", None)])
            executor = MigrationExecutor(connection)
            before = set(executor.loader.applied_migrations)
            plan = executor.migration_plan(TARGETS)
            self.assertEqual([(m.app_label, m.name, reverse) for m, reverse in plan], EXPECTED)
            self.assertTrue(all(m.atomic for m, _ in plan))
            self.assertNotIn("memory_memoryrecord", connection.introspection.table_names())
            receipt.ensure_connection()
            with transaction.atomic():
                self.assertTrue(query(connection, "SELECT pg_try_advisory_xact_lock(%s)", [LOCK])[0][0])
                self.insert_pair(receipt, "release-DDL", "comment-DDL")
                executor.migrate(TARGETS, plan=plan)
                self.assertIn("memory_memoryrecord", connection.introspection.table_names())
                self.assertEqual(set(MigrationExecutor(connection).loader.applied_migrations),
                                 before | {(a, m) for a, m, _ in EXPECTED})
                transaction.set_rollback(True)
            self.assertEqual(set(MigrationExecutor(connection).loader.applied_migrations), before)
            self.assertNotIn("memory_memoryrecord", connection.introspection.table_names())
            self.assertEqual(query(connection, "SELECT count(*) FROM audit_auditevent WHERE event_name=%s", [EVENT]), [(2,)])
            with self.assertRaises(IntegrityError):
                self.insert_pair(receipt, "release-new", "comment-DDL")
        finally:
            receipt.close()
            MigrationExecutor(connection).migrate(leaves)
            self.assertEqual(set(MigrationExecutor(connection).loader.applied_migrations), applied)
