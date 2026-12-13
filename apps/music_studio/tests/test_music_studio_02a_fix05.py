"""MUSIC-STUDIO-02A FIX-05: job admission with owned, atomically released, time-bounded slots.

PostgreSQL tests use real separate sessions (threads with their own connections) and real
separate OS processes (psycopg2 subprocesses) against the test database.
"""
import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings

from apps.ai_core.music_composer import models as cm
from apps.music_studio import jobs
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion
from apps.music_studio.tests.test_music_studio_02a import COMPOSE, SPEC, URLS, url

ON = {"ROOT_URLCONF": URLS, "VORNEQ_MUSIC_STUDIO_ENABLED": True,
      "VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED": True}
PG = connection.vendor == "postgresql"
SQLITE = connection.vendor == "sqlite"


class ConfigurationTests(TestCase):
    def test_defaults(self):
        self.assertEqual((jobs.per_user_slots(), jobs.global_slots(), jobs.timeout_seconds()), (2, 4, 120))

    def test_invalid_configuration_rejected(self):
        for name, bad in (("VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS", 0), ("VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS", 17),
                          ("VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS", "2"), ("VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS", 0),
                          ("VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS", True), ("VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS", 0),
                          ("VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS", 1.5)):
            with self.subTest(name=name, bad=bad), override_settings(**{name: bad}):
                with self.assertRaises(ImproperlyConfigured):
                    with jobs.job_slot(mock.Mock(pk=1)):
                        self.fail("must not run")

    def test_keys_are_stable_namespaced_and_distinct(self):
        self.assertEqual(jobs.lock_key("user", 7, 0), jobs.lock_key("user", 7, 0))
        keys = {jobs.lock_key("user", u, i) for u in range(50) for i in range(4)} | {jobs.lock_key("global", i) for i in range(8)}
        self.assertEqual(len(keys), 50 * 4 + 8)
        self.assertTrue(all(-2**63 <= k < 2**63 for k in keys))

    def test_unsupported_database_fails_closed(self):
        with mock.patch.object(jobs, "connection", mock.Mock(vendor="oracle")):
            with self.assertRaises(ImproperlyConfigured):
                with jobs.job_slot(mock.Mock(pk=1)):
                    self.fail("must not run")


@override_settings(**ON)
class MemoryPreflightTests(TestCase):
    """FIX-05E: oversized scores are refused before their payload is loaded."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user("f05m-alice")

    def setUp(self):
        self.client.force_login(self.alice)
        self.project = s.create_project(self.alice, "Mem")
        self.v = s.compose_version(self.alice, self.project.pk, SPEC)
        s.export_version(self.alice, self.v.pk, "midi")
        self.size = len(MusicScoreVersion.objects.get(pk=self.v.pk).score_json.encode())

    def test_budget_refuses_unloaded_with_413(self):
        budget = self.size * s.JOB_MEMORY_FACTOR - 1
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_JOB_MEMORY_BYTES=budget), \
                mock.patch.object(s, "_checked_version", side_effect=AssertionError("payload must not load")):
            for method, target in (("get", url("version", version_id=self.v.pk)),
                                   ("get", url("download", version_id=self.v.pk, kind="midi")),
                                   ("post", url("export", version_id=self.v.pk, kind="v2json"))):
                with self.subTest(target=target):
                    self.assertEqual(getattr(self.client, method)(target).status_code, 413)
            with self.assertRaises(s.ResourceLimitExceeded):
                s.compose_version(self.alice, self.project.pk, cm.ComposeSpec("C major", "pop", 100, 8, seed=3))
        self.assertEqual(self.project.versions.count(), 1)
        self.assertFalse(MusicArtifact.objects.filter(kind="v2json").exists())

    def test_budget_exactly_sufficient_is_allowed(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_JOB_MEMORY_BYTES=self.size * s.JOB_MEMORY_FACTOR):
            self.assertEqual(self.client.get(url("version", version_id=self.v.pk)).status_code, 200)

    def test_default_budget_admits_the_100k_fixture_size(self):
        self.assertLessEqual(16_682_090 * s.JOB_MEMORY_FACTOR, s.max_job_memory_bytes())


@skipUnless(SQLITE, "process-local slot table (SQLite development backend)")
@override_settings(**ON)
class LocalSlotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice, cls.bob = User.objects.create_user("f05-alice"), User.objects.create_user("f05-bob")

    def test_duplicate_acquisition_rejected_and_released_on_exit(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=1):
            with jobs.job_slot(self.alice):
                with self.assertRaises(jobs.Busy):
                    with jobs.job_slot(self.alice):
                        pass
            with jobs.job_slot(self.alice):          # released
                pass

    def test_multiple_slots_and_global_limit(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2, VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=3):
            with jobs.job_slot(self.alice), jobs.job_slot(self.alice):
                with self.assertRaises(jobs.Busy):                  # per-user limit 2
                    with jobs.job_slot(self.alice):
                        pass
                with jobs.job_slot(self.bob):                       # isolation: bob has his own slots
                    with self.assertRaises(jobs.Busy):              # global limit 3
                        with jobs.job_slot(self.bob):
                            pass

    def test_exception_safe_release_and_rollback(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=1):
            with self.assertRaises(RuntimeError):
                with jobs.job_slot(self.alice):
                    MusicProject.objects.create(owner=self.alice, title="rolled back")
                    raise RuntimeError("boom")
            self.assertFalse(MusicProject.objects.filter(title="rolled back").exists())
            with jobs.job_slot(self.alice):
                pass

    def test_http_429_consistency_for_all_heavy_routes(self):
        project = s.create_project(self.alice, "Busy")
        v = s.compose_version(self.alice, project.pk, SPEC)
        s.export_version(self.alice, v.pk, "midi")
        self.client.force_login(self.alice)
        routes = [("post", url("compose", project_id=project.pk), COMPOSE),
                  ("post", url("export", version_id=v.pk, kind="musicxml"), {}),
                  ("get", url("download", version_id=v.pk, kind="midi"), {}),
                  ("head", url("download", version_id=v.pk, kind="midi"), {}),
                  ("get", url("version", version_id=v.pk), {})]
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=1), jobs.job_slot(self.alice):
            for method, target, data in routes:
                with self.subTest(target=target, method=method):
                    r = getattr(self.client, method)(target, data)
                    self.assertEqual(r.status_code, 429)
        self.assertEqual(project.versions.count(), 1)
        self.assertFalse(MusicArtifact.objects.filter(kind="musicxml").exists())
        self.assertEqual(self.client.get(url("version", version_id=v.pk)).status_code, 200)

    def test_admission_does_not_depend_on_cache(self):
        from django.core.cache import cache
        project = s.create_project(self.alice, "No cache")
        with mock.patch.object(cache, "add", side_effect=ConnectionError("redis down")), \
                mock.patch.object(cache, "delete", side_effect=ConnectionError("redis down")):
            v = s.compose_version(self.alice, project.pk, SPEC)
            self.assertEqual(s.export_version(self.alice, v.pk, "midi").kind, "midi")


# ------------------------------------------------------------------ PostgreSQL, real sessions
def _child(script, *args):
    """Run ``script`` in a separate OS process with its own PostgreSQL session."""
    import json
    params = {k: v for k, v in connection.get_connection_params().items()
              if k in ("database", "dbname", "user", "password", "host", "port", "sslmode")}
    env = dict(os.environ, VQ_PG=json.dumps(params, default=str))
    code = textwrap.dedent("""
        import json, os, sys, time, psycopg2
        conn = psycopg2.connect(**json.loads(os.environ["VQ_PG"]))
        cur = conn.cursor()
    """) + textwrap.dedent(script)
    return subprocess.Popen([sys.executable, "-c", code, *map(str, args)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def _wait_line(proc, expected, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = proc.stdout.readline().strip()
        if line == expected:
            return
        if line:
            raise AssertionError(f"child said {line!r}")
    raise AssertionError(f"child did not report {expected!r}")


HOLD = """
key = int(sys.argv[1])
cur.execute("BEGIN")
cur.execute("SELECT set_config('idle_in_transaction_session_timeout', %s, true)", [sys.argv[2]])
cur.execute("SELECT pg_try_advisory_xact_lock(%s)", [key])
print("HELD" if cur.fetchone()[0] else "NOT_HELD", flush=True)
time.sleep(float(sys.argv[3]))
try:
    cur.execute("SELECT 1")
    conn.commit()
    print("COMMITTED", flush=True)
except Exception as exc:
    print("COMMIT_FAILED", flush=True)
"""


@skipUnless(PG, "advisory locks need PostgreSQL")
@override_settings(**ON, VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=1, VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=4)
class DistributedSlotTests(TransactionTestCase):
    def setUp(self):
        User = get_user_model()
        self.alice, self.bob = User.objects.create_user("f05pg-alice"), User.objects.create_user("f05pg-bob")
        self.key = jobs.candidate_keys(self.alice.pk)[0][0]

    def _try(self, user):
        try:
            with jobs.job_slot(user):
                return "acquired"
        except jobs.Busy:
            return "busy"

    def _hold_in_thread(self, user, release):
        ready = threading.Event()

        def run():
            try:
                with jobs.job_slot(user):
                    ready.set()
                    release.wait(20)
            finally:
                connections.close_all()
        t = threading.Thread(target=run)
        t.start()
        self.assertTrue(ready.wait(10))
        return t

    def test_cross_session_exclusion_and_release_by_commit(self):
        release = threading.Event()
        t = self._hold_in_thread(self.alice, release)
        self.assertEqual(self._try(self.alice), "busy")
        self.assertEqual(self._try(self.bob), "acquired")          # multi-user isolation
        release.set()
        t.join(10)
        self.assertEqual(self._try(self.alice), "acquired")

    def test_global_limit_across_users(self):
        release = threading.Event()
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=1):
            t = self._hold_in_thread(self.alice, release)
            self.assertEqual(self._try(self.bob), "busy")
            release.set()
            t.join(10)
            self.assertEqual(self._try(self.bob), "acquired")

    def test_foreign_session_cannot_release(self):
        """The previous bug: a non-owner deleting the lease. Not possible with xact locks."""
        proc = _child(HOLD, self.key, "60s", 3)
        _wait_line(proc, "HELD")
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_unlock(%s)", [self.key])   # foreign "release" attempt
            self.assertFalse(cur.fetchone()[0])
        self.assertEqual(self._try(self.alice), "busy")
        _wait_line(proc, "COMMITTED")
        proc.wait(10)
        self.assertEqual(self._try(self.alice), "acquired")

    def test_crash_sigkill_and_sigterm_release_the_slot(self):
        for sig in (signal.SIGKILL, signal.SIGTERM):
            with self.subTest(signal=sig):
                proc = _child(HOLD, self.key, "60s", 60)
                _wait_line(proc, "HELD")
                self.assertEqual(self._try(self.alice), "busy")
                proc.send_signal(sig)
                proc.wait(10)
                deadline = time.monotonic() + 10
                while self._try(self.alice) != "acquired":
                    self.assertLess(time.monotonic(), deadline, "slot not recovered after crash")
                    time.sleep(0.1)

    def test_paused_stale_owner_loses_slot_and_cannot_commit(self):
        proc = _child(HOLD, self.key, "1s", 3)            # time limit 1 s, works 3 s
        _wait_line(proc, "HELD")
        proc.send_signal(signal.SIGSTOP)                   # process pause
        time.sleep(2.5)
        self.assertEqual(self._try(self.alice), "acquired")   # recovered while the old owner is frozen
        proc.send_signal(signal.SIGCONT)
        _wait_line(proc, "COMMIT_FAILED")                 # fencing: stale job cannot commit
        proc.wait(10)

    def test_time_limit_aborts_job_and_rolls_back_its_writes(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS=1):
            with self.assertRaises(jobs.JobAborted):
                with jobs.job_slot(self.alice):
                    MusicProject.objects.create(owner=self.alice, title="stale write")
                    time.sleep(2.5)                        # exceeds the limit while "computing"
                    MusicProject.objects.count()
        self.assertFalse(MusicProject.objects.filter(title="stale write").exists())
        self.assertEqual(self._try(self.alice), "acquired")

    def test_stale_compose_result_is_not_stored(self):
        project = s.create_project(self.alice, "Slow")
        real = s.compose

        def slow(spec):
            time.sleep(2.5)
            return real(spec)
        with override_settings(VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS=1), mock.patch.object(s, "compose", slow):
            with self.assertRaises(s.JobAborted):
                s.compose_version(self.alice, project.pk, SPEC)
        self.assertEqual(MusicScoreVersion.objects.filter(project=project).count(), 0)

    def test_cross_process_parallel_jobs_respect_limit(self):
        script = """
        key = int(sys.argv[1]); cur.execute("BEGIN")
        cur.execute("SELECT pg_try_advisory_xact_lock(%s)", [key]); ok = cur.fetchone()[0]
        print("WIN" if ok else "BUSY", flush=True); time.sleep(1.5); conn.commit()
        """
        procs = [_child(script, self.key) for _ in range(6)]
        out = [p.communicate(timeout=30)[0].strip() for p in procs]
        self.assertEqual(sorted(out).count("WIN"), 1, out)

    def test_concurrent_delete_and_export(self):
        project = s.create_project(self.alice, "Race")
        v = s.compose_version(self.alice, project.pk, SPEC)
        real = s._render
        started, result = threading.Event(), {}

        def slow_render(*a):
            started.set()
            time.sleep(1.0)
            return real(*a)

        def export():
            try:
                s.export_version(self.alice, v.pk, "midi")
                result["export"] = "ok"
            except s.NotFound:
                result["export"] = "notfound"
            finally:
                connections.close_all()
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2), mock.patch.object(s, "_render", slow_render):
            t = threading.Thread(target=export)
            t.start()
            self.assertTrue(started.wait(10))
            s.delete_project(self.alice, project.pk)
            t.join(20)
        self.assertEqual(result["export"], "notfound")
        self.assertFalse(MusicProject.objects.filter(pk=project.pk).exists())
        self.assertEqual(MusicArtifact.objects.count(), 0)

    def test_concurrent_delete_and_compose(self):
        project = s.create_project(self.alice, "Race2")
        real, started, result = s.compose, threading.Event(), {}

        def slow(spec):
            started.set()
            time.sleep(1.0)
            return real(spec)

        def run():
            try:
                s.compose_version(self.alice, project.pk, SPEC)
                result["compose"] = "ok"
            except s.NotFound:
                result["compose"] = "notfound"
            finally:
                connections.close_all()
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2), mock.patch.object(s, "compose", slow):
            t = threading.Thread(target=run)
            t.start()
            self.assertTrue(started.wait(10))
            s.delete_project(self.alice, project.pk)
            t.join(20)
        self.assertEqual(result["compose"], "notfound")
        self.assertEqual(MusicScoreVersion.objects.count(), 0)
