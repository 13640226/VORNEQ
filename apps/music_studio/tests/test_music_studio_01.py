"""MUSIC-STUDIO-01: project, immutable versions, artifact registry, export contract."""
import hashlib

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import validate_musicxml
from apps.ai_core.music_core import serialize
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicScoreVersion

SPEC = cm.ComposeSpec("D minor", "ambient", 90, 8, seed=11)


class FlagTests(TestCase):
    def test_default_is_off(self):
        from django.conf import settings
        self.assertFalse(settings.VORNEQ_MUSIC_STUDIO_ENABLED)
        user = get_user_model().objects.create_user("flag-off")
        with self.assertRaises(s.StudioDisabled):
            s.create_project(user, "x")


@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class StudioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user("alice-music")
        cls.bob = get_user_model().objects.create_user("bob-music")

    def setUp(self):
        self.project = s.create_project(self.alice, "  Night Song ")

    def test_canonical_score_json_round_trip(self):
        score = compose(SPEC)
        text = s.score_to_json(score)
        self.assertEqual(s.score_from_json(text), score)
        with self.assertRaises(ValueError):
            s.score_from_json(text.replace(":", ": ", 1))

    def test_versions_are_numbered_and_idempotent_by_content(self):
        v1 = s.compose_version(self.alice, self.project.pk, SPEC)
        again = s.compose_version(self.alice, self.project.pk, SPEC)
        v2 = s.compose_version(self.alice, self.project.pk, cm.ComposeSpec("D minor", "ambient", 90, 8, seed=12))
        self.assertEqual((v1.number, again.pk, v2.number), (1, v1.pk, 2))
        self.assertEqual(v1.digest, hashlib.sha256(v1.score_json.encode()).hexdigest())
        self.assertEqual(MusicScoreVersion.objects.count(), 2)

    def test_owner_isolation(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        with self.assertRaises(s.NotFound):
            s.compose_version(self.bob, self.project.pk, SPEC)
        with self.assertRaises(s.NotFound):
            s.export_version(self.bob, v.pk, "midi")

    def test_midi_export_matches_composer_and_is_stored_once(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        first = s.export_version(self.alice, v.pk, "midi")
        second = s.export_version(self.alice, v.pk, "midi")
        self.assertEqual(first.content, export_midi(compose(SPEC)))
        self.assertEqual(first, second)
        self.assertEqual(MusicArtifact.objects.filter(version=v).count(), 1)
        self.assertEqual((first.contract, first.content_type, first.filename),
                         ("music-export-v1", "audio/midi", "night-song-v1.mid"))
        self.assertEqual(first.sha256, hashlib.sha256(first.content).hexdigest())

    def test_musicxml_export_validates_and_carries_title(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        out = s.export_version(self.alice, v.pk, "musicxml")
        self.assertTrue(validate_musicxml(out.content, compose(SPEC)))
        self.assertIn(b"<work-title>Night Song</work-title>", out.content)
        self.assertEqual(out.filename, "night-song-v1.musicxml")

    def test_provenance_and_license_are_canonical_core_records(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        out = s.export_version(self.alice, v.pk, "musicxml")
        prov, lic = serialize.loads(out.provenance), serialize.loads(out.license)
        self.assertEqual((prov.source_kind, prov.owner.owner_id, prov.source_ref),
                         ("C01_COMPOSER", f"user-{self.alice.pk}", f"sha256:{v.digest}"))
        self.assertEqual((lic.license_kind, lic.holder), ("USER_OWNED", f"user-{self.alice.pk}"))

    def test_stored_artifact_tampering_is_detected(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        s.export_version(self.alice, v.pk, "midi")
        MusicArtifact.objects.filter(version=v).update(content=b"MThd-tampered")
        with self.assertRaisesMessage(ValueError, "integrity"):
            s.export_version(self.alice, v.pk, "midi")

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            s.create_project(self.alice, "   ")
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        with self.assertRaises(ValueError):
            s.export_version(self.alice, v.pk, "wav")

    def test_user_deletion_removes_projects(self):
        s.compose_version(self.alice, self.project.pk, SPEC)
        self.alice.delete()
        self.assertFalse(MusicScoreVersion.objects.exists())
