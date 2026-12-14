"""Read-only, owner-bound, opt-in browser MIDI endpoint."""
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicScoreVersion
from apps.music_studio.tests.test_music_studio_02a import SPEC, URLS, url
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi


@override_settings(ROOT_URLCONF=URLS, VORNEQ_MUSIC_STUDIO_ENABLED=True,
                   VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True,
                   VORNEQ_MUSIC_PLAYBACK_ENABLED=True)
class PlaybackTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("playback-alice")
        cls.bob = User.objects.create_user("playback-bob")
        project = s.create_project(cls.alice, "Playback")
        cls.version = s.compose_version(cls.alice, project.pk, SPEC)

    def setUp(self):
        self.target = url("playback", version_id=self.version.pk)
        self.page = url("version", version_id=self.version.pk)
        self.client.force_login(self.alice)

    def test_exact_midi_no_write(self):
        r = self.client.get(self.target)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, export_midi(compose(SPEC)))
        self.assertEqual(r["Content-Type"], "audio/midi")
        self.assertEqual(int(r["Content-Length"]), len(r.content))
        self.assertIn("private", r["Cache-Control"])
        self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertFalse(MusicArtifact.objects.exists())
        self.assertEqual(MusicScoreVersion.objects.get(pk=self.version.pk).digest, self.version.digest)

    def test_gate_off(self):
        with override_settings(VORNEQ_MUSIC_PLAYBACK_ENABLED=False):
            self.assertEqual(self.client.get(self.target).status_code, 404)
            self.assertNotContains(self.client.get(self.page), "data-ms-player")
            with self.assertRaises(s.StudioDisabled):
                s.playback_midi(self.alice, self.version.pk)
            self.client.logout()
            self.assertEqual(self.client.get(self.target).status_code, 404)

    def test_owner_and_anonymous(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(self.target).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.target).status_code, 302)

    def test_get_only(self):
        self.assertEqual(self.client.post(self.target).status_code, 405)

    def test_page_and_no_implicit_midi(self):
        with patch("apps.music_studio.services.export_midi", side_effect=AssertionError):
            self.assertContains(self.client.get(self.page), "data-ms-player")
        self.assertFalse(MusicArtifact.objects.exists())

    def test_bounded_and_unrepresentable(self):
        with patch("apps.music_studio.services.PLAYBACK_MAX_NOTES", 0):
            self.assertEqual(self.client.get(self.target).status_code, 413)
        with patch("apps.music_studio.services.PLAYBACK_MAX_SECONDS", 0):
            self.assertEqual(self.client.get(self.target).status_code, 413)
        with patch("apps.music_studio.services.PLAYBACK_MAX_BYTES", 1):
            self.assertEqual(self.client.get(self.target).status_code, 413)
        with patch("apps.music_studio.services.playback_midi", side_effect=s.ExportUnrepresentable):
            self.assertEqual(self.client.get(self.target).status_code, 422)
        self.assertFalse(MusicArtifact.objects.exists())
