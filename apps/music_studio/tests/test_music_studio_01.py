"""MUSIC-STUDIO-01: project, immutable versions, artifact registry, export contract."""
import hashlib
from dataclasses import replace
from django.db import IntegrityError, transaction

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import validate_musicxml
from apps.ai_core.music_core import (serialize, MusicTime, SoundingPitch, Score, Track,
                                     MusicEvent, NoteEvent, InstrumentAssignment, TempoMap,
                                     TempoPoint, MeterMap, MeterPoint, KeyMap, KeyPoint, ZERO,
                                     SYNTHETIC_OWNER)
from apps.ai_core.music_core.compat import from_c01
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.automation import AutomationLane, AutomationPoint, AutomationTarget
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
        score = from_c01(compose(SPEC))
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
                         ("music-export-v2", "audio/midi", "night-song-v1.mid"))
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
        self.assertEqual((lic.license_kind, lic.verification), ("UNKNOWN", "PENDING"))

    def test_database_blocks_ordinary_updates(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        s.export_version(self.alice, v.pk, "midi")
        with self.assertRaises(IntegrityError), transaction.atomic():
            MusicArtifact.objects.filter(version=v).update(content=b"MThd-tampered")
        with self.assertRaises(IntegrityError), transaction.atomic():
            MusicScoreVersion.objects.filter(pk=v.pk).update(score_json="tampered")
        self.assertEqual(s.export_version(self.alice, v.pk, "midi").content,
                         export_midi(compose(SPEC)))

    def test_score_integrity_on_read_even_without_database_guard(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        v.score_json = "tampered"
        with self.assertRaisesMessage(ValueError, "integrity"):
            s._checked_version(v)

    def test_native_version_parent_and_export(self):
        v1 = s.compose_version(self.alice, self.project.pk, SPEC)
        v2 = s.compose_version(self.alice, self.project.pk, replace(SPEC, seed=12))
        core = s.read_score_version(self.alice, v2.pk)
        self.assertEqual(core.parent_id, v1.core_version_id)
        self.assertEqual(core.version_id, v2.core_version_id)
        self.assertEqual(serialize.loads(s.export_version(self.alice, v2.pk, "v2json").content), core)
        with self.assertRaises(s.NotFound):
            s.read_score_version(self.bob, v2.pk)

    def test_v2_only_data_preserved_and_narrow_export_refused(self):
        original = from_c01(compose(SPEC), Provenance("USER_AUTHORED", OwnerRef("user", f"user-{self.alice.pk}")))
        tr = original.tracks[0]
        ev = tr.events[0]
        note = replace(ev.payload, sounding=SoundingPitch.from_midi(60, 25))
        changed = replace(tr, events=(replace(ev, payload=note),) + tr.events[1:],
                          automation=(AutomationLane("cc1", AutomationTarget("CC", 1),
                                       (AutomationPoint(MusicTime.of(0), 64),)),))
        score = replace(original, tracks=(changed,) + original.tracks[1:])
        v = s.save_score_version(self.alice, self.project.pk, score)
        self.assertEqual(s.read_score_version(self.alice, v.pk).score, score)
        self.assertEqual(serialize.loads(s.export_version(self.alice, v.pk, "v2json").content).score, score)
        for kind in ("midi", "musicxml"):
            with self.assertRaisesMessage(ValueError, "EXPORT_UNREPRESENTABLE_V2"):
                s.export_version(self.alice, v.pk, kind)
        self.assertEqual(MusicArtifact.objects.filter(version=v).count(), 1)

    def test_device_catalog_retains_all_models_without_send_authority(self):
        registry = s.music_catalog(self.alice)
        for rid in ("device.yamaha.genos:device:genos", "device.korg.pa5x:device:pa5x",
                    "device.roland.e-a7:device:e-a7", "device.ketron.event:device:event",
                    "device.casio.ct-x:device:ct-x", "vorneq:device:generic-midi"):
            dev = registry.get(rid)
            self.assertEqual(dev.qualification_state, "UNVERIFIED")
            self.assertFalse(dev.may_send("NOTE"))
        with self.assertRaises(s.StudioDisabled), override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=False):
            s.music_catalog(self.alice)

    def test_native_100k_score_matches_historical_fixture_and_round_trips(self):
        # FIX-08E historical synthetic fixture. No wall-clock gate in portable CI.
        tracks = tuple(
            Track("t%02d" % k, "Track %d" % k, "vorneq:role:generic", "AUTHORED",
                  InstrumentAssignment(k % 16, k),
                  tuple(MusicEvent(MusicTime.of(i, 4),
                                   NoteEvent(SoundingPitch.from_midi(24 + k * 5, (i % 7) - 3),
                                             MusicTime.of(1, 8), 1 + (i % 127)))
                        for i in range(6250)))
            for k in range(16))
        original = Score("Benchmark 100k", Provenance("SYNTHETIC_TEST", SYNTHETIC_OWNER,
                                                      "core-v2-benchmark"),
                         MusicTime.of(6250 // 4 + 4), TempoMap((TempoPoint(ZERO, 140000),)),
                         MeterMap((MeterPoint(ZERO, 4, 4),)),
                         KeyMap((KeyPoint(ZERO, "C major"),)), tracks)
        self.assertEqual(serialize.digest(original),
                         "4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d")
        score = replace(original, provenance=Provenance(
            "USER_AUTHORED", OwnerRef("user", f"user-{self.alice.pk}")))
        v = s.save_score_version(self.alice, self.project.pk, score)
        recovered = s.read_score_version(self.alice, v.pk)
        self.assertEqual(sum(len(t.events) for t in recovered.score.tracks), 100000)
        self.assertEqual(serialize.digest(recovered.score), v.digest)
        self.assertEqual(recovered.version_id, v.core_version_id)

    def test_cross_owner_native_score_refused(self):
        score = from_c01(compose(SPEC), Provenance("USER_AUTHORED", OwnerRef("user", f"user-{self.bob.pk}")))
        with self.assertRaisesMessage(ValueError, "owner mismatch"):
            s.save_score_version(self.alice, self.project.pk, score)

    def test_export_title_snapshot_is_stable(self):
        v = s.compose_version(self.alice, self.project.pk, SPEC)
        self.project.title = "Renamed"
        self.project.save(update_fields=["title"])
        out = s.export_version(self.alice, v.pk, "musicxml")
        self.assertEqual(out.filename, "night-song-v1.musicxml")
        self.assertIn(b"<work-title>Night Song</work-title>", out.content)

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
