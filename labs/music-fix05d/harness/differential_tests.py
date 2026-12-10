"""Independent differential observations for synthetic stored scores only.

Parent exceptions are recorded as defects, not as passing product contracts.
The original integration tests remain unchanged and continue to fail on FIX05B.
"""
import hashlib
import json
import os
from pathlib import Path
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from apps.ai_core.music_core import (ZERO, InstrumentAssignment, KeyMap, KeyPoint,
    MeterMap, MeterPoint, MusicEvent, MusicTime, NoteEvent, Score, SoundingPitch,
    TempoMap, TempoPoint, Track, serialize)
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.music_studio import services as service
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion

@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class DifferentialContractObservations(TestCase):
    def setUp(self):
        self.tree = os.environ["TREE"]
        self.backend = os.environ["DB_LABEL"]
        self.assertIn(self.tree, ("fix05b", "fix05c", "fix05d"))
        self.assertEqual(connection.vendor, {"sqlite":"sqlite","pg18":"postgresql"}[self.backend])
        self.user = get_user_model().objects.create_user("r2-differential")
        self.project = service.create_project(self.user, "Differential synthetic")
        self.score = Score("Differential — فارسی 音楽 🎵",
            Provenance("USER_AUTHORED", OwnerRef("user", f"user-{self.user.pk}")),
            MusicTime.of(4), TempoMap((TempoPoint(ZERO,120000),)),
            MeterMap((MeterPoint(ZERO,4,4),)), KeyMap((KeyPoint(ZERO,"C major"),)),
            (Track("t00","Track 0","vorneq:role:generic","AUTHORED",
                InstrumentAssignment(0,0),
                (MusicEvent(ZERO,NoteEvent(SoundingPitch.from_midi(60),MusicTime.of(1,8),64)),)),))
        self.row = service.save_score_version(self.user,self.project.pk,self.score)
        self.text = self.row.score_json
        self.assertEqual(self.text.encode("utf-8"),serialize.dumps(self.score))
    def snapshot(self):
        return (list(MusicScoreVersion.objects.values_list("pk","digest","score_json","core_version_id","parent_version_id")),
                list(MusicProject.objects.values_list("pk","updated_at")),MusicArtifact.objects.count())
    def observe(self, fn):
        with CaptureQueriesContext(connection) as q:
            try:
                result = fn()
            except Exception as exc:
                result = {"exception":type(exc).__name__,"message":str(exc)}
            else:
                result = {"exception":None,"message":None}
        return {**result,"queries":len(q)}
    def emit(self,case,public,stored,unchanged):
        path=Path("/out")/f"{self.backend}-{self.tree}-differential.jsonl"
        with path.open("a",encoding="utf-8") as f:
            f.write(json.dumps({"tree":self.tree,"backend":self.backend,"case":case,
                "public":public,"stored":stored,"unchanged":unchanged},sort_keys=True,ensure_ascii=True)+"\n")
    def negative(self,case,bad):
        before=self.snapshot()
        public=self.observe(lambda:service.score_from_json(bad))
        # Deliberately only change the in-memory synthetic model; no corrupt row is persisted.
        row=MusicScoreVersion.objects.get(pk=self.row.pk)
        row.score_json=bad
        if type(bad) is str:
            row.digest=hashlib.sha256(bad.encode("utf-8","surrogatepass")).hexdigest()
        stored=self.observe(lambda:service._checked_version(row))
        unchanged=self.snapshot()==before
        self.emit(case,public,stored,unchanged)
        self.assertTrue(unchanged)
        self.assertEqual(public["queries"],0)
        self.assertEqual(stored["queries"],0)
        self.assertEqual(public["exception"],"ValueError")
        self.assertEqual(public["message"],"invalid canonical V2 score" if case=="surrogate" else "V2 canonical text required")
        if self.tree in ("fix05c", "fix05d"):
            self.assertEqual(stored["exception"],"IntegrityFailure")
            self.assertEqual(stored["message"],"stored score integrity check failed")
        else:
            self.assertEqual(stored["exception"],"UnicodeEncodeError" if case=="surrogate" else "AttributeError")
            self.assertIn("surrogates not allowed" if case=="surrogate" else "has no attribute 'encode'",stored["message"])
    def test_surrogate(self):
        bad=self.text.replace("Differential","Differential \ud800",1)
        self.assertNotEqual(bad,self.text)
        self.negative("surrogate",bad)
    def test_bytes(self): self.negative("bytes",self.text.encode("utf-8"))
    def test_none(self): self.negative("none",None)
    def test_integer(self): self.negative("integer",1)
    def test_positive_control(self):
        before=self.snapshot()
        parsed=service.score_from_json(self.text)
        stored=service.read_score_version(self.user,self.row.pk)
        self.assertEqual(parsed,self.score)
        self.assertEqual(stored.score,self.score)
        self.assertEqual(stored.version_id,self.row.core_version_id)
        self.assertEqual(stored.parent_id,self.row.parent_version_id)
        digest=hashlib.sha256(serialize.dumps(stored.score)).hexdigest()
        self.assertEqual(digest,self.row.digest)
        unchanged=self.snapshot()==before
        self.assertTrue(unchanged)
        self.emit("positive",{"exception":None,"digest":digest},
                  {"exception":None,"digest":digest,"bytes":len(self.text.encode("utf-8"))},unchanged)
