"""R3-R2 isolated hosted candidate: independent PostgreSQL admission sessions."""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.music_studio import jobs


class AggregateConfigurationTests(SimpleTestCase):
    @override_settings(VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=3)
    def test_default_preserves_configured_job_budget(self):
        self.assertEqual(jobs.aggregate_global_slots(), 3)

    def test_invalid_budget_fails_closed(self):
        for value in (0, 257, True, "4"):
            with self.subTest(value=value), override_settings(
                VORNEQ_MUSIC_STUDIO_MAX_AGGREGATE_JOBS=value
            ):
                with self.assertRaises(ImproperlyConfigured):
                    jobs.aggregate_keys()


@skipUnless(connection.vendor == "postgresql", "native PostgreSQL only")
@override_settings(
    VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2,
    VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=4,
    VORNEQ_MUSIC_AUDIO_MAX_CONCURRENT_READS=2,
    VORNEQ_MUSIC_AUDIO_MAX_GLOBAL_READS=4,
    VORNEQ_MUSIC_STUDIO_MAX_AGGREGATE_JOBS=4,
)
class AggregateNativeTests(TransactionTestCase):
    def setUp(self):
        self.users = [get_user_model().objects.create_user(
            username=f"seek-aggregate-{i}"
        ) for i in range(6)]
        with connection.cursor() as cur:
            cur.execute("SELECT pg_backend_pid(), current_setting('server_version_num'), "
                        "current_setting('fsync'), current_setting('synchronous_commit')")
            self.main_pid, version, fsync, commit = cur.fetchone()
        self.assertEqual(fsync, "on")
        self.assertEqual(commit, "on")
        print(f"SEEK_R3_R2_NATIVE_PG_VERSION={version}", flush=True)

    def hold_and_check(self, pairs, check):
        """Hold actual locks across independent sessions; always release/join."""
        ready, release = Queue(), Event()

        def worker(slot, pk):
            try:
                owner = get_user_model().objects.get(pk=pk)
                with slot(owner):
                    with connection.cursor() as cur:
                        cur.execute("SELECT pg_backend_pid()")
                        pid = cur.fetchone()[0]
                    ready.put(pid)
                    if not release.wait(timeout=45):
                        raise AssertionError("lab release deadline exceeded")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(pairs)) as pool:
            futures = [pool.submit(worker, slot, owner.pk) for slot, owner in pairs]
            try:
                pids = [ready.get(timeout=15) for _ in pairs]
                self.assertEqual(len(set(pids + [self.main_pid])), len(pairs) + 1)
                check()
            finally:
                release.set()
                for future in futures:
                    future.result(timeout=15)

    def test_mixed_aggregate_saturation_and_release(self):
        pairs = [(jobs.job_slot, self.users[0]), (jobs.job_slot, self.users[1]),
                 (jobs.read_slot, self.users[2]), (jobs.read_slot, self.users[3])]

        def check():
            for slot in (jobs.job_slot, jobs.read_slot):
                with self.subTest(slot=slot.__name__):
                    with self.assertRaises(jobs.Busy):
                        with slot(self.users[4]):
                            self.fail("fifth independent operation admitted")

        self.hold_and_check(pairs, check)
        for slot in (jobs.job_slot, jobs.read_slot):
            with slot(self.users[4]):
                pass

    @override_settings(VORNEQ_MUSIC_STUDIO_MAX_AGGREGATE_JOBS=6)
    def test_read_global_limit_across_owners(self):
        pairs = [(jobs.read_slot, owner) for owner in self.users[:4]]

        def check():
            with self.assertRaises(jobs.Busy):
                with jobs.read_slot(self.users[4]):
                    self.fail("fifth read admitted")
            with jobs.job_slot(self.users[4]):
                pass

        self.hold_and_check(pairs, check)
        with jobs.read_slot(self.users[4]):
            pass

    @override_settings(VORNEQ_MUSIC_STUDIO_MAX_AGGREGATE_JOBS=6)
    def test_job_global_limit_across_owners(self):
        pairs = [(jobs.job_slot, owner) for owner in self.users[:4]]

        def check():
            with self.assertRaises(jobs.Busy):
                with jobs.job_slot(self.users[4]):
                    self.fail("fifth compose admitted")
            with jobs.read_slot(self.users[4]):
                pass

        self.hold_and_check(pairs, check)
        with jobs.job_slot(self.users[4]):
            pass

    def test_user_limit_does_not_consume_other_owners_capacity(self):
        for slot in (jobs.read_slot, jobs.job_slot):
            with self.subTest(slot=slot.__name__):
                def check():
                    with self.assertRaises(jobs.Busy):
                        with slot(self.users[0]):
                            self.fail("third same-owner operation admitted")
                    with slot(self.users[1]):
                        pass
                self.hold_and_check([(slot, self.users[0])] * 2, check)
