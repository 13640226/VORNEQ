"""FIX05C-R2 Phase C/D: actual Music Studio read path, synthetic data only.
Runs unchanged against FIX05B (parent) and FIX05C (candidate), on SQLite and PostgreSQL 18.7,
so identical outcomes demonstrate contract equivalence. Uses only public/service entry points that
exist in both trees (no FIX05C-only API) except where marked."""
import hashlib
import re
from dataclasses import replace
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.ai_core.music_core import (ZERO, InstrumentAssignment, KeyMap, KeyPoint, MeterMap, MeterPoint,
                                     MusicEvent, MusicTime, NoteEvent, Score, SoundingPitch, TempoMap,
                                     TempoPoint, Track, serialize)
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.score import ScoreVersion, new_version
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion

_UNSET = object()

WRITE_SQL = re.compile(r"^\s*(INSERT|UPDATE|DELETE|ALTER|CREATE|DROP|TRUNCATE)\b", re.I)


def make_score(owner_pk, *, tracks=2, notes=64, title="R2 synthetic"):
    trs = tuple(Track("t%02d" % k, "Track %d — فارسی 音楽 🎵" % k, "vorneq:role:generic", "AUTHORED",
                      InstrumentAssignment(k % 16, k),
                      tuple(MusicEvent(MusicTime.of(i, 4),
                                       NoteEvent(SoundingPitch.from_midi(40 + k * 5, (i % 7) - 3),
                                                 MusicTime.of(1, 8), 1 + (i % 127)))
                            for i in range(notes)))
                for k in range(tracks))
    return Score(title, Provenance("USER_AUTHORED", OwnerRef("user", f"user-{owner_pk}")),
                 MusicTime.of(notes // 4 + 4), TempoMap((TempoPoint(ZERO, 120000),)),
                 MeterMap((MeterPoint(ZERO, 4, 4),)), KeyMap((KeyPoint(ZERO, "C major"),)), trs)


@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class ReadPathTests(TestCase):
    def setUp(self):
        U = get_user_model()
        self.u1 = U.objects.create_user("r2-owner")
        self.u2 = U.objects.create_user("r2-other")
        self.p = s.create_project(self.u1, "R2 project")
        self.v1 = s.save_score_version(self.u1, self.p.pk, make_score(self.u1.pk))
        self.v2 = s.save_score_version(self.u1, self.p.pk, make_score(self.u1.pk, notes=65))

    # -- helpers -------------------------------------------------------------------------------
    def _row(self, text, *, number=3, parent=None, digest=_UNSET, core_id=None):
        """Unsaved row bound to the owner's project (pure verification, no DB write)."""
        return MusicScoreVersion(project=self.p, number=number, generator="r2", spec={}, score_json=text,
                                 digest=hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
                                 if digest is _UNSET else digest,
                                 core_version_id=core_id or "0" * 64, parent_version_id=parent,
                                 export_title="x")

    def _snapshot(self):
        return (list(MusicScoreVersion.objects.order_by("number").values_list("id", "digest", "score_json")),
                list(MusicProject.objects.values_list("id", "updated_at")), MusicArtifact.objects.count())

    # -- valid path ----------------------------------------------------------------------------
    def test_valid_read_exact_bytes_and_digest(self):
        for row in (self.v1, self.v2):
            ver = s.read_score_version(self.u1, row.pk)
            self.assertIs(type(ver), ScoreVersion)
            raw = serialize.dumps(ver.score)
            self.assertEqual(raw.decode("utf-8"), row.score_json)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row.digest)
            self.assertEqual(ver.version_id, row.core_version_id)
            self.assertEqual(ver.parent_id, row.parent_version_id)

    def test_unicode_roundtrip(self):
        ver = s.read_score_version(self.u1, self.v1.pk)
        self.assertEqual(ver.score, make_score(self.u1.pk))          # multilingual names survive exactly
        self.assertIn("فارسی 音楽 🎵", repr(ver.score.tracks[0]))

    def test_read_is_side_effect_free(self):
        before = self._snapshot()
        with CaptureQueriesContext(connection) as q:
            s.read_score_version(self.u1, self.v2.pk)
        writes = [x["sql"][:80] for x in q.captured_queries if WRITE_SQL.match(x["sql"])]
        self.assertEqual(writes, [])
        self.assertEqual(self._snapshot(), before)

    # -- integrity -----------------------------------------------------------------------------
    def test_invalid_digest_rejected(self):
        for bad in ("0" * 64, "A" * 64, self.v1.digest.upper(), "", "0" * 63, None):
            with self.subTest(bad=bad):
                row = self._row(self.v1.score_json, number=1, digest=bad, core_id=self.v1.core_version_id)
                with self.assertRaises(s.IntegrityFailure):
                    s._checked_version(row)

    def test_tampered_payload_rejected_even_with_matching_digest_of_tamper(self):
        t = self.v1.score_json
        cases = {
            "content_change": t.replace("R2 synthetic", "R2 synthetiC", 1),
            "non_canonical_space": t.replace(":", ": ", 1),
            "trailing_space": t + " ",
            "invalid_json": t[:-1],
            "unsupported_format_version": re.sub(r',"version":\d+}$', ',"version":999}', t),
            "unsupported_format_name": t.replace('{"format":"', '{"format":"x', 1),
            "nfc_violation": t.replace("R2 synthetic", "R2 synthétic", 1),
            "empty": "",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(text, t, "negative fixture must differ")
                row = self._row(text, number=1, core_id=self.v1.core_version_id)   # digest matches tampered text
                with self.assertRaises(s.IntegrityFailure):
                    s._checked_version(row)

    def test_invalid_unicode_rejected(self):
        bad = self.v1.score_json.replace("R2 synthetic", "R2 \ud800", 1)        # lone surrogate
        row = self._row(bad, number=1, core_id=self.v1.core_version_id)
        with self.assertRaises(s.IntegrityFailure):
            s._checked_version(row)
        with self.assertRaises(ValueError):
            s.score_from_json(bad)

    def test_non_text_inputs_rejected(self):
        for bad in (self.v1.score_json.encode(), None, 1):
            with self.subTest(bad=type(bad).__name__):
                with self.assertRaises(ValueError):
                    s.score_from_json(bad)
                row = self._row("x", number=1); row.score_json = bad; row.digest = self.v1.digest
                with self.assertRaises(s.IntegrityFailure):
                    s._checked_version(row)

    def test_size_and_decode_limits(self):
        row = self._row(self.v1.score_json, number=1, digest=self.v1.digest, core_id=self.v1.core_version_id)
        n = len(self.v1.score_json.encode())
        for key, value in (("MAX_SERIALIZED_BYTES", n - 1), ("MAX_DECODE_CHARGE", 100)):
            with self.subTest(limit=key), mock.patch.object(serialize, key, value):
                with self.assertRaises(s.IntegrityFailure):
                    s._checked_version(row)

    # -- ownership -----------------------------------------------------------------------------
    def test_ownership_isolation(self):
        with self.assertRaises(s.NotFound):
            s.read_score_version(self.u2, self.v1.pk)

    def test_owner_mismatch_in_stored_score(self):
        foreign = make_score(self.u2.pk, title="foreign")
        text = serialize.dumps(foreign).decode()
        ver = new_version(foreign, None)
        row = self._row(text, number=1, core_id=ver.version_id)
        with self.assertRaisesRegex(s.IntegrityFailure, "owner"):
            s._checked_version(row)

    # -- version chain -------------------------------------------------------------------------
    def test_wrong_core_version_id_rejected(self):
        row = self._row(self.v1.score_json, number=1, digest=self.v1.digest, core_id="f" * 64)
        with self.assertRaises(s.IntegrityFailure):
            s._checked_version(row)

    def _chain_row(self, number, parent_core):
        sc = make_score(self.u1.pk, notes=70 + number)
        text = serialize.dumps(sc).decode()
        parent_ver = s._checked_version(self.v2) if parent_core == "v2" else None
        ver = new_version(sc, parent_ver)
        return text, ver

    def test_parent_chain_valid_third_version(self):
        text, ver = self._chain_row(3, "v2")
        row = MusicScoreVersion.objects.create(project=self.p, number=3, generator="r2", spec={}, score_json=text,
                                               digest=hashlib.sha256(text.encode()).hexdigest(),
                                               core_version_id=ver.version_id, parent_version_id=ver.parent_id,
                                               export_title="x")
        self.assertEqual(s.read_score_version(self.u1, row.pk).parent_id, self.v2.core_version_id)

    def test_broken_or_missing_parent_rejected(self):
        text, ver = self._chain_row(3, "v2")
        # (a) gap: number 4 claims v2 as parent although number 3 does not exist
        gap = MusicScoreVersion.objects.create(project=self.p, number=4, generator="r2", spec={}, score_json=text,
                                               digest=hashlib.sha256(text.encode()).hexdigest(),
                                               core_version_id=ver.version_id, parent_version_id=ver.parent_id,
                                               export_title="x")
        with self.assertRaises(s.IntegrityFailure):
            s.read_score_version(self.u1, gap.pk)
        # (b) initial version must not have a parent; (c) later version must have the right parent
        for number, parent in ((1, self.v2.core_version_id), (3, None), (3, "e" * 64)):
            with self.subTest(number=number, parent=parent):
                row = self._row(text, number=number, core_id=ver.version_id, parent=parent)
                with self.assertRaises(s.IntegrityFailure):
                    s._checked_version(row)

    # -- transaction / no partial publication ----------------------------------------------------
    def test_failed_save_publishes_nothing(self):
        before = self._snapshot()
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_VERSIONS=2):
            with self.assertRaises(s.LimitReached):
                s.save_score_version(self.u1, self.p.pk, make_score(self.u1.pk, notes=90))
        self.assertEqual(self._snapshot(), before)

    def test_integrity_failure_is_consistent_and_generic(self):
        row = self._row(self.v1.score_json, number=1, digest="0" * 64, core_id=self.v1.core_version_id)
        msgs = set()
        for _ in range(3):
            try:
                s._checked_version(row)
            except s.IntegrityFailure as exc:
                msgs.add(str(exc))
        self.assertEqual(msgs, {"stored score integrity check failed"})

    def test_disabled_studio_refuses_read(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=False):
            with self.assertRaises(s.StudioDisabled):
                s.read_score_version(self.u1, self.v1.pk)
