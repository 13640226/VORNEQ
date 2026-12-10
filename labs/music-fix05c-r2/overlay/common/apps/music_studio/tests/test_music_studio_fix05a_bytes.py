"""FIX05A: exact canonical bytes and persistence equivalence."""
import hashlib
from dataclasses import replace
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.compat import from_c01
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.music_studio import services as s
from .test_music_studio_01 import SPEC


class ByteCodecTests(SimpleTestCase):
    def test_unicode_roundtrip_exact_canonical_bytes(self):
        score = replace(from_c01(compose(SPEC)), title="Mélodie")
        raw = serialize.dumps(score)
        self.assertEqual(s.score_to_json(score).encode("utf-8"), raw)
        self.assertEqual(s.score_from_json(raw.decode("utf-8")), score)

    def test_strict_text_and_noncanonical_rejection(self):
        class TextSubclass(str):
            pass
        canonical = s.score_to_json(from_c01(compose(SPEC)))
        for invalid in (canonical.encode("utf-8"), TextSubclass(canonical),
                        canonical.replace(":", ": ", 1), "\ud800"):
            with self.subTest(kind=type(invalid).__name__):
                with self.assertRaises(ValueError):
                    s.score_from_json(invalid)


@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class BytePersistenceTests(TestCase):
    def test_exact_persistence_digest_read_and_export(self):
        user = get_user_model().objects.create_user("fix05a-bytes")
        project = s.create_project(user, "Melody")
        score = replace(from_c01(compose(SPEC), Provenance(
            "USER_AUTHORED", OwnerRef("user", f"user-{user.pk}"))),
            title="Mélodie")
        raw = serialize.dumps(score)
        row = s.save_score_version(user, project.pk, score)
        self.assertEqual(row.score_json.encode("utf-8"), raw)
        self.assertEqual(row.digest, hashlib.sha256(raw).hexdigest())
        self.assertEqual(s.save_score_version(user, project.pk, score).pk, row.pk)
        core = s.read_score_version(user, row.pk)
        self.assertEqual(core.score, score)
        artifact = s.export_version(user, row.pk, "v2json")
        self.assertEqual(artifact.content, serialize.dumps(core))
        self.assertEqual(s.stored_export(user, row.pk, "v2json"), artifact)

    def test_noncanonical_rejected_even_when_digest_matches(self):
        user = get_user_model().objects.create_user("fix05a-canonical")
        project = s.create_project(user, "Test")
        score = from_c01(compose(SPEC), Provenance(
            "USER_AUTHORED", OwnerRef("user", f"user-{user.pk}")))
        row = s.save_score_version(user, project.pk, score)
        row.score_json = row.score_json.replace(":", ": ", 1)
        row.digest = hashlib.sha256(row.score_json.encode("utf-8")).hexdigest()
        with self.assertRaises(s.IntegrityFailure):
            s._checked_version(row)
