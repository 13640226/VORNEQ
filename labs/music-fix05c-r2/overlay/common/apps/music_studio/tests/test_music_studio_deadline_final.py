"""Synthetic deadline qualification for MUSIC-STUDIO-02A-FINAL."""
import time
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TransactionTestCase, override_settings
from apps.music_studio import jobs
from apps.music_studio.models import MusicProject

@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True,
                   VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS=1)
class AbsoluteDeadlineTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("music-deadline-lab")

    def test_expired_active_transaction_cannot_commit(self):
        with self.assertRaises(jobs.JobAborted):
            with jobs.job_slot(self.user):
                MusicProject.objects.create(owner=self.user, title="synthetic-expired")
                deadline = time.monotonic() + 1.4
                while time.monotonic() < deadline:
                    time.sleep(.2)
                    with connection.cursor() as cur:
                        cur.execute("SELECT 1")
                        self.assertEqual(cur.fetchone()[0], 1)
        self.assertFalse(MusicProject.objects.filter(title="synthetic-expired").exists())
        with jobs.job_slot(self.user):
            MusicProject.objects.create(owner=self.user, title="synthetic-recovered")
        self.assertTrue(MusicProject.objects.filter(title="synthetic-recovered").exists())

    def test_no_more_queries_still_rolls_back_after_deadline(self):
        with self.assertRaises(jobs.JobAborted):
            with jobs.job_slot(self.user):
                MusicProject.objects.create(owner=self.user, title="synthetic-expired")
                time.sleep(1.3)
        self.assertFalse(MusicProject.objects.filter(title="synthetic-expired").exists())

    @skipUnless(connection.vendor == "postgresql", "requires PostgreSQL")
    def test_native_transaction_limit_when_supported(self):
        if connection.pg_version < 170000:
            self.skipTest("native transaction_timeout requires PostgreSQL 17+")
        with jobs.job_slot(self.user):
            with connection.cursor() as cur:
                cur.execute("SHOW transaction_timeout")
                self.assertEqual(cur.fetchone()[0], "1s")