"""MEMORY-01 concurrency on PostgreSQL (real row locks, separate connections).

SQLite has no row locks and Django's SQLite test database is per-connection,
so these tests are SKIPPED there (reported as skipped, never as passed). The
SQLite lock-conflict path is covered by a deterministic test in
test_memory_v1.ServiceTests.test_lock_conflict_is_bounded_and_controlled.
"""
import threading
import unittest

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings

from apps.memory import services
from apps.memory.models import MemoryRecord

ON = dict(VORNEQ_MEMORY_ENABLED=True, VORNEQ_MEMORY_RETRIEVAL_ENABLED=True)


def run_parallel(count, work):
    barrier = threading.Barrier(count)
    results = [None] * count

    def runner(index):
        try:
            barrier.wait(timeout=10)
            results[index] = ("ok", work(index))
        except Exception as exc:  # recorded and asserted by the caller
            results[index] = (type(exc).__name__, None)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=runner, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return [r[0] for r in results]


@unittest.skipUnless(connection.vendor == "postgresql", "row-lock concurrency requires PostgreSQL")
@override_settings(**ON)
class PostgresConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="racer", password="synthetic-only")
        services.set_consent(self.user, grant=True)

    def test_concurrent_duplicate_creates_exactly_one(self):
        outcomes = run_parallel(8, lambda i: services.create_memory(self.user, content="same content"))
        self.assertEqual(outcomes.count("ok"), 1, outcomes)
        self.assertEqual(outcomes.count("DuplicateMemory"), 7, outcomes)
        self.assertEqual(MemoryRecord.objects.filter(owner=self.user).count(), 1)

    def test_concurrent_quota_is_never_exceeded(self):
        with override_settings(VORNEQ_MEMORY_LIMITS={"max_records": 3}):
            outcomes = run_parallel(10, lambda i: services.create_memory(self.user, content=f"item {i}"))
        self.assertEqual(outcomes.count("ok"), 3, outcomes)
        self.assertEqual(outcomes.count("QuotaExceeded"), 7, outcomes)
        self.assertEqual(MemoryRecord.objects.filter(owner=self.user).count(), 3)

    def test_concurrent_create_and_revoke_is_consistent(self):
        def work(i):
            if i == 0:
                return services.set_consent(self.user, grant=False)
            return services.create_memory(self.user, content=f"entry {i}")
        outcomes = run_parallel(6, work)
        self.assertTrue(set(outcomes) <= {"ok", "ConsentRequired"}, outcomes)
        created = MemoryRecord.objects.filter(owner=self.user).count()
        self.assertEqual(created, outcomes[1:].count("ok"))
        self.assertEqual(services.consent_status(self.user)["state"], "revoked")

    def test_concurrent_update_serialized(self):
        record = services.create_memory(self.user, content="base")
        outcomes = run_parallel(6, lambda i: services.update_memory(self.user, record.pk, {"importance": i}))
        self.assertEqual(outcomes.count("ok"), 6, outcomes)
        self.assertIn(MemoryRecord.objects.get(pk=record.pk).importance, range(6))

    def test_concurrent_delete_and_retrieval(self):
        record = services.create_memory(self.user, content="coffee note")

        def work(i):
            if i == 0:
                return services.delete_memory(self.user, record.pk, permanent=True)
            return services.search_memories(self.user, "coffee")
        outcomes = run_parallel(5, work)
        self.assertEqual(outcomes, ["ok"] * 5)
        self.assertFalse(MemoryRecord.objects.filter(pk=record.pk).exists())
