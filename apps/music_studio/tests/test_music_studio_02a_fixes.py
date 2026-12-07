"""MUSIC-STUDIO-02A review fixes: atomic quota (FIX-01), safe HTTP semantics (FIX-02),
storage/resource quota (FIX-03), controlled error handling (FIX-04)."""
import threading
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings

from apps.ai_core.music_composer import models as cm
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion
from apps.music_studio.tests.test_music_studio_02a import COMPOSE, SPEC, URLS, fetch, url

ON = {"ROOT_URLCONF": URLS, "VORNEQ_MUSIC_STUDIO_ENABLED": True}


@override_settings(**ON)
class SafeHttpSemanticsTests(TestCase):
    """FIX-02: GET never creates artifacts; creation is a CSRF-protected POST."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user("ms02f-alice")

    def setUp(self):
        self.client.force_login(self.alice)
        self.project = s.create_project(self.alice, "Safe")
        self.v = s.compose_version(self.alice, self.project.pk, SPEC)

    def test_get_download_of_unprepared_export_is_404_and_creates_nothing(self):
        for kind in ("midi", "musicxml", "v2json"):
            with self.subTest(kind=kind):
                self.assertEqual(self.client.get(url("download", version_id=self.v.pk, kind=kind)).status_code, 404)
                self.assertEqual(self.client.head(url("download", version_id=self.v.pk, kind=kind)).status_code, 404)
        self.assertFalse(MusicArtifact.objects.exists())
        with self.assertRaises(s.NotFound):
            s.stored_export(self.alice, self.v.pk, "midi")
        self.assertFalse(MusicArtifact.objects.exists())

    def test_version_page_uses_post_forms_until_prepared(self):
        page = self.client.get(url("version", version_id=self.v.pk)).content.decode()
        for kind in ("midi", "musicxml", "v2json"):
            self.assertIn(f'action="{url("export", version_id=self.v.pk, kind=kind)}"', page)
            self.assertNotIn(f'href="{url("download", version_id=self.v.pk, kind=kind)}"', page)
        fetch(self.client, self.v.pk, "midi")
        page = self.client.get(url("version", version_id=self.v.pk)).content.decode()
        self.assertIn(f'href="{url("download", version_id=self.v.pk, kind="midi")}"', page)

    def test_repeated_post_export_is_idempotent(self):
        first = fetch(self.client, self.v.pk, "musicxml").content
        second = fetch(self.client, self.v.pk, "musicxml").content
        self.assertEqual(first, second)
        self.assertEqual(MusicArtifact.objects.filter(version=self.v, kind="musicxml").count(), 1)


@override_settings(**ON)
class StorageQuotaTests(TestCase):
    """FIX-03: aggregate stored-bytes accounting per user and project, artifact cap, release on delete."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("ms02q-alice")
        cls.bob = User.objects.create_user("ms02q-bob")

    def setUp(self):
        self.client.force_login(self.alice)

    def test_stored_bytes_counts_scores_and_artifacts_in_bytes(self):
        project = s.create_project(self.alice, "Bytes")
        v = s.compose_version(self.alice, project.pk, SPEC)
        score = len(MusicScoreVersion.objects.get(pk=v.pk).score_json.encode("utf-8"))
        self.assertEqual(s.stored_bytes(self.alice), score)
        out = s.export_version(self.alice, v.pk, "midi")
        self.assertEqual(s.stored_bytes(self.alice), score + out.size)
        self.assertEqual(s.stored_bytes(self.alice, project.pk), score + out.size)
        self.assertEqual(s.stored_bytes(self.bob), 0)

    def test_non_ascii_payload_counted_as_bytes_not_characters(self):
        project = s.create_project(self.alice, "آهنگ شب")
        v = s.compose_version(self.alice, project.pk, SPEC)
        raw = MusicScoreVersion.objects.get(pk=v.pk).score_json
        self.assertEqual(s.stored_bytes(self.alice), len(raw.encode("utf-8")))

    def test_user_quota_blocks_compose_and_export_and_is_released_on_delete(self):
        project = s.create_project(self.alice, "Quota")
        v = s.compose_version(self.alice, project.pk, SPEC)
        used = s.stored_bytes(self.alice)
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES=used + 10):
            r = self.client.post(url("compose", project_id=project.pk), {**COMPOSE, "seed": "99"})
            self.assertEqual(r.status_code, 409)
            self.assertEqual(project.versions.count(), 1)
            r = self.client.post(url("export", version_id=v.pk, kind="v2json"))
            self.assertRedirects(r, url("version", version_id=v.pk), fetch_redirect_response=False)
            self.assertFalse(MusicArtifact.objects.filter(version=v).exists())
            # other users are unaffected by Alice's usage
            other = s.create_project(self.bob, "Bob")
            s.compose_version(self.bob, other.pk, SPEC)
            # deleting frees the quota
            s.delete_project(self.alice, project.pk)
            self.assertEqual(s.stored_bytes(self.alice), 0)
            fresh = s.create_project(self.alice, "Fresh")
            self.assertEqual(self.client.post(url("compose", project_id=fresh.pk), COMPOSE).status_code, 302)

    def test_project_quota(self):
        project = s.create_project(self.alice, "P")
        s.compose_version(self.alice, project.pk, SPEC)
        used = s.stored_bytes(self.alice, project.pk)
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_PROJECT_BYTES=used + 10):
            with self.assertRaises(s.StorageQuotaExceeded):
                s.compose_version(self.alice, project.pk, cm.ComposeSpec("D minor", "ambient", 90, 8, seed=12))
            second = s.create_project(self.alice, "Second project")
            s.compose_version(self.alice, second.pk, SPEC)   # other project has its own budget

    def test_artifact_size_cap(self):
        project = s.create_project(self.alice, "Cap")
        v = s.compose_version(self.alice, project.pk, SPEC)
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_ARTIFACT_BYTES=10):
            with self.assertRaises(s.StorageQuotaExceeded):
                s.export_version(self.alice, v.pk, "musicxml")
        self.assertFalse(MusicArtifact.objects.exists())

    def test_concurrent_job_slot_returns_429_and_is_released(self):
        project = s.create_project(self.alice, "Busy")
        cache.add(f"vorneq:music_studio:job:{self.alice.pk}:0", 1, 60)
        try:
            r = self.client.post(url("compose", project_id=project.pk), COMPOSE)
            self.assertEqual(r.status_code, 429)
            self.assertEqual(project.versions.count(), 0)
        finally:
            cache.delete(f"vorneq:music_studio:job:{self.alice.pk}:0")
        self.assertEqual(self.client.post(url("compose", project_id=project.pk), COMPOSE).status_code, 302)
        # slot released after success and after failure
        self.assertTrue(cache.add(f"vorneq:music_studio:job:{self.alice.pk}:0", 1, 1))
        cache.delete(f"vorneq:music_studio:job:{self.alice.pk}:0")
        with mock.patch("apps.music_studio.services.compose", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                s.compose_version(self.alice, project.pk, cm.ComposeSpec("C major", "pop", 100, 4, seed=5))
        self.assertTrue(cache.add(f"vorneq:music_studio:job:{self.alice.pk}:0", 1, 1))
        cache.delete(f"vorneq:music_studio:job:{self.alice.pk}:0")


@override_settings(**ON)
class ControlledErrorTests(TestCase):
    """FIX-04: corruption is a logged server incident with a generic page; user errors stay user errors."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user("ms02e-alice")

    def setUp(self):
        self.client.force_login(self.alice)
        self.project = s.create_project(self.alice, "Errors")
        self.v = s.compose_version(self.alice, self.project.pk, SPEC)

    def test_integrity_failure_is_generic_500_and_logged(self):
        boom = s.IntegrityFailure("stored score integrity check failed")
        with mock.patch("apps.music_studio.services._checked_version", side_effect=boom), \
                self.assertLogs("vorneq.music_studio", "ERROR") as logs:
            for target in (url("version", version_id=self.v.pk), url("download", version_id=self.v.pk, kind="midi")):
                r = self.client.get(target)
                self.assertEqual(r.status_code, 500)
                body = r.content.decode()
                self.assertIn("integrity", body)
                self.assertNotIn("Traceback", body)
                self.assertNotIn(self.v.digest, body)
            r = self.client.post(url("export", version_id=self.v.pk, kind="midi"))
            self.assertEqual(r.status_code, 500)
        self.assertTrue(any("integrity failure" in line and str(self.v.pk) in line for line in logs.output))
        self.assertFalse(MusicArtifact.objects.exists())

    def test_integrity_failure_is_not_a_user_error_class(self):
        self.assertTrue(issubclass(s.IntegrityFailure, ValueError))      # backward compatible
        self.assertFalse(issubclass(s.IntegrityFailure, s.ExportUnrepresentable))
        self.assertFalse(issubclass(s.ExportUnrepresentable, s.IntegrityFailure))

    def test_corrupt_stored_score_detected_as_integrity_failure(self):
        row = MusicScoreVersion.objects.select_related("project").get(pk=self.v.pk)
        row.score_json = row.score_json.replace('"', "'", 1)
        with self.assertRaises(s.IntegrityFailure):
            s._checked_version(row)
        row.digest = __import__("hashlib").sha256(row.score_json.encode()).hexdigest()
        with self.assertRaises(s.IntegrityFailure):                       # digest fine, payload invalid
            s._checked_version(row)

    def test_tampered_artifact_detected(self):
        s.export_version(self.alice, self.v.pk, "midi")
        art = MusicArtifact.objects.get(version=self.v)
        row = MusicScoreVersion.objects.select_related("project").get(pk=self.v.pk)
        core = s._checked_version(row)
        art.sha256 = "0" * 64                                             # in memory only (DB rows are immutable)
        with self.assertRaises(s.IntegrityFailure):
            s._verified_result(row, core, art, "midi")
        art = MusicArtifact.objects.get(version=self.v)
        art.license = b"forged"
        with self.assertRaises(s.IntegrityFailure):
            s._verified_result(row, core, art, "midi")

    def test_unrepresentable_is_controlled_message(self):
        with mock.patch("apps.music_studio.services.to_c01", side_effect=s.CoreError("X")):
            r = self.client.post(url("export", version_id=self.v.pk, kind="midi"), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "V2 JSON")
        self.assertFalse(MusicArtifact.objects.exists())


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
@override_settings(**ON, VORNEQ_MUSIC_STUDIO_MAX_PROJECTS=3)
class ConcurrentQuotaTests(TransactionTestCase):
    """FIX-01: parallel creates cannot exceed the project quota."""

    def test_parallel_project_creation_respects_quota(self):
        user = get_user_model().objects.create_user("ms02c-alice")
        barrier, results = threading.Barrier(8), []

        def worker(i):
            try:
                barrier.wait()
                s.create_project(user, f"P{i}")
                results.append("ok")
            except s.LimitReached:
                results.append("limit")
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(MusicProject.objects.filter(owner=user).count(), 3)
        self.assertEqual(sorted(results), ["limit"] * 5 + ["ok"] * 3)

    def test_parallel_version_storage_respects_user_quota(self):
        user = get_user_model().objects.create_user("ms02c-bob")
        probe = s.create_project(user, "probe")
        s.compose_version(user, probe.pk, SPEC)
        one = s.stored_bytes(user)
        s.delete_project(user, probe.pk)
        projects = [s.create_project(user, f"Q{i}") for i in range(3)]
        barrier, results = threading.Barrier(3), []

        def worker(p, seed):
            try:
                barrier.wait()
                s.compose_version(user, p.pk, cm.ComposeSpec("D minor", "ambient", 90, 8, seed=seed))
                results.append("ok")
            except s.StorageQuotaExceeded:
                results.append("quota")
            finally:
                connections.close_all()

        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES=int(one * 1.5),
                               VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=3):
            threads = [threading.Thread(target=worker, args=(p, 20 + i)) for i, p in enumerate(projects)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(60)
        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(MusicScoreVersion.objects.filter(project__owner=user).count(), 1)
