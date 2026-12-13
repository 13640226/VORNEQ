"""MUSIC-STUDIO-02B first slice: bounded exact read-only note preview."""
from dataclasses import replace
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import translation

from apps.ai_core.music_core import MusicTime, SoundingPitch
from apps.ai_core.music_core.events import NoteEvent, MusicEvent, MarkerEvent
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicScoreVersion
from apps.music_studio.note_preview import note_preview, PREVIEW_LIMIT
from apps.music_studio.tests.test_music_studio_02a import SPEC, URLS, url


class ProjectionTests(SimpleTestCase):
    def test_exact_microtonal_time_and_cap_in_track_order(self):
        note = MusicEvent(MusicTime.of(1, 3), NoteEvent(
            SoundingPitch.from_semitones(Fraction(241, 4)), MusicTime.of(1, 6), 91))
        marker = MusicEvent(MusicTime.of(0), MarkerEvent("marker"))
        version = SimpleNamespace(score=SimpleNamespace(tracks=(
            SimpleNamespace(name="First", events=(marker,) + (note,) * 100),
            SimpleNamespace(name="Second", events=(note,)),
        )))
        result = note_preview(version)
        self.assertEqual(len(result), PREVIEW_LIMIT)
        self.assertEqual((result[0].track, result[0].start, result[0].duration,
                          result[0].pitch, result[0].velocity),
                         ("First", "1/3", "1/6", "241/4", 91))
        self.assertTrue(all(n.track == "First" for n in result))

    def test_empty_note_projection(self):
        version = SimpleNamespace(score=SimpleNamespace(tracks=(
            SimpleNamespace(name="Empty", events=()),)))
        self.assertEqual(note_preview(version), ())


@override_settings(ROOT_URLCONF=URLS, VORNEQ_MUSIC_STUDIO_ENABLED=True,
                   VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True)
class NativePreviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("ms02b-alice")
        cls.bob = User.objects.create_user("ms02b-bob")
        project = s.create_project(cls.alice, "Preview")
        cls.version = s.compose_version(cls.alice, project.pk, SPEC)

    def setUp(self):
        self.client.force_login(self.alice)
        self.target = url("version", version_id=self.version.pk)

    def test_default_and_duplicate_query_do_not_compute_preview(self):
        with patch("apps.music_studio.views.note_preview", side_effect=AssertionError("unexpected projection")):
            for suffix in ("", "?notes=0", "?notes=1&notes=1"):
                response = self.client.get(self.target + suffix)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "data-ms-preview-note")

    def test_native_preview_three_locales_and_no_mutation(self):
        original = MusicScoreVersion.objects.get(pk=self.version.pk)
        for lang in ("en", "de", "fa"):
            with self.subTest(lang=lang), translation.override(lang):
                target = reverse("music_studio:version", kwargs={"version_id": self.version.pk})
                response = self.client.get(target, {"notes": "1"}, HTTP_ACCEPT_LANGUAGE=lang)
                self.assertEqual(response.status_code, 200)
                count = len(response.context["note_preview"])
                self.assertGreater(count, 0)
                self.assertLessEqual(count, PREVIEW_LIMIT)
                self.assertContains(response, "data-ms-preview-note", count=count)
                self.assertIn("no-store", response["Cache-Control"])
        current = MusicScoreVersion.objects.get(pk=self.version.pk)
        self.assertEqual((current.digest, current.score_json), (original.digest, original.score_json))
        self.assertEqual(MusicScoreVersion.objects.count(), 1)
        self.assertFalse(MusicArtifact.objects.exists())

    def test_other_user_and_disabled_flag_do_not_project(self):
        with patch("apps.music_studio.views.note_preview", side_effect=AssertionError("unexpected projection")):
            self.client.force_login(self.bob)
            self.assertEqual(self.client.get(self.target, {"notes": "1"}).status_code, 404)
            self.client.force_login(self.alice)
            with override_settings(VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=False):
                self.assertEqual(self.client.get(self.target, {"notes": "1"}).status_code, 404)

    def test_memory_admission_remains_before_projection(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_JOB_MEMORY_BYTES=1), \
                patch("apps.music_studio.views.note_preview", side_effect=AssertionError("unexpected projection")):
            self.assertEqual(self.client.get(self.target, {"notes": "1"}).status_code, 413)
