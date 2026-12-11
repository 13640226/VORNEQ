"""Independent FIX05E regressions: exact value reuse, budget and stored-byte verification."""
import hashlib
from dataclasses import FrozenInstanceError
from concurrent.futures import ThreadPoolExecutor
from unittest import mock
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from apps.ai_core.music_core import MusicTime, SoundingPitch, NoteEvent, MusicEvent, serialize
from apps.ai_core.music_core.errors import CoreError
from apps.music_studio import services as s, streaming
from apps.music_studio.models import MusicArtifact
from apps.music_studio.tests.test_music_studio_02a import SPEC

def fixture():
    return tuple(MusicEvent(MusicTime(i % 4,1),
                  NoteEvent(SoundingPitch(600000),MusicTime(1,8),64))
                 for i in range(32))

class DecoderOptimizationTests(SimpleTestCase):
    def test_exact_canonical_reference_and_digest(self):
        raw=serialize.dumps(fixture())
        actual=serialize.loads_text(raw.decode("ascii"),expected_digest=hashlib.sha256(raw).hexdigest())
        self.assertEqual(actual,serialize._loads_reference(raw))
        self.assertEqual(serialize.dumps(actual),raw)
        self.assertEqual(serialize.digest(actual),hashlib.sha256(raw).hexdigest())
        self.assertIs(actual[0].at,actual[4].at)
        self.assertIs(actual[0].payload.duration,actual[1].payload.duration)
        self.assertIs(actual[0].payload.sounding,actual[1].payload.sounding)
    def test_no_cross_reader_identity(self):
        raw=serialize.dumps(fixture())
        a,b=serialize.loads(raw),serialize.loads(raw)
        self.assertEqual(a,b)
        self.assertIsNot(a[0].at,b[0].at)
        self.assertIsNot(a[0].payload.sounding,b[0].payload.sounding)
    def test_shared_value_immutability(self):
        a=serialize.loads(serialize.dumps(fixture()))
        v=a[0].payload.duration
        with self.assertRaises((FrozenInstanceError,AttributeError)):v.num=99
        with self.assertRaises(CoreError):v.__init__(9,1)
        with self.assertRaises(CoreError):v.__setstate__((9,1))
        self.assertEqual(a[1].payload.duration,MusicTime(1,8))
    def test_cache_hit_cannot_accept_bool_or_float(self):
        r=serialize._Reader("")
        r._time_value(1,1);r._pitch_value(1,1)
        for f in (r._time_value,r._pitch_value):
            for bad in ((True,1),(1,True),(1.0,1),(1,1.0)):
                with self.subTest(bad=bad), self.assertRaises(CoreError):f(*bad)
    def test_invalid_rational_is_not_cached(self):
        r=serialize._Reader("")
        r._time_value(1,2);r._pitch_value(1,2)
        for f in (r._time_value,r._pitch_value):
            with self.assertRaises(CoreError):f(2,4)
        self.assertNotIn((2,4),r._times)
        self.assertNotIn((2,4),r._pitches)
    def test_caps_and_budget_reclamation(self):
        r=serialize._Reader("")
        self.assertEqual((r._TIME_CACHE_LIMIT,r._PITCH_CACHE_LIMIT),(8192,512))
        with mock.patch.object(serialize._Reader,"_TIME_CACHE_LIMIT",4), mock.patch.object(serialize._Reader,"_PITCH_CACHE_LIMIT",3):
            for i in range(10):
                self.assertEqual(r._time_value(i,1),MusicTime(i,1))
                self.assertEqual(r._pitch_value(i,1),SoundingPitch(i,1))
            self.assertEqual((len(r._times),len(r._pitches)),(4,3))
        self.assertEqual(r._cache_charge,7*r._CACHE_ENTRY_CHARGE)
        r.remaining=r._cache_charge
        r.charge(1)
        self.assertEqual((len(r._times),len(r._pitches),r._cache_charge),(0,0,0))
        with self.assertRaises(CoreError):r.charge(r.remaining+1)
    def test_ascii_digest_and_noncanonical_refused(self):
        raw=serialize.dumps(fixture())
        txt=raw.decode("ascii")
        with self.assertRaises(CoreError):serialize.loads_text(txt,expected_digest="0"*64)
        with self.assertRaises(CoreError):serialize.loads_text(txt,expected_digest=0)
        changed=txt.replace(":",": ",1)
        with self.assertRaises(CoreError):serialize.loads_text(changed,expected_digest=hashlib.sha256(changed.encode()).hexdigest())
    def test_unicode_and_surrogate_contract_unchanged(self):
        raw=serialize.dumps(("فارسی 音楽 🎵",))
        self.assertEqual(serialize.loads_text(raw.decode(),expected_digest=hashlib.sha256(raw).hexdigest()),("فارسی 音楽 🎵",))
        with self.assertRaises(CoreError):serialize.loads_text("\ud800")
    def test_parallel_readers_equivalent(self):
        raw=serialize.dumps(fixture())
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.map(serialize.loads,(raw,raw))
        self.assertEqual(a,b)
        self.assertIsNot(a[0].payload.duration,b[0].payload.duration)

@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class PostReadbackOptimizationTests(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user("fix05e-synthetic")
        self.project=s.create_project(self.user,"E synthetic")
        self.version=s.compose_version(self.user,self.project.pk,SPEC)
    def test_post_stages_once_and_existing_post_stages_zero(self):
        original=streaming.PrivateStage
        with mock.patch.object(s,"PrivateStage",wraps=original) as spy:
            s.prepare_export(self.user,self.version.pk,"v2json")
            self.assertEqual(spy.call_count,1)
            s.prepare_export(self.user,self.version.pk,"v2json")
            self.assertEqual(spy.call_count,1)
        row=MusicArtifact.objects.get(version=self.version)
        result=s.open_stored_v2json(self.user,self.version.pk)
        try:
            self.assertEqual(hashlib.sha256(result.file.read()).hexdigest(),row.sha256)
            self.assertEqual(result.size,row.size)
        finally:result.close()
    def test_full_db_readback_mismatch_still_rolls_back(self):
        real=s._artifact_chunks
        def corrupt(qs,size):
            changed=False
            for part in real(qs,size):
                if not changed:
                    changed=True
                    yield bytes([part[0]^1])+part[1:]
                else:yield part
        with mock.patch.object(s,"_artifact_chunks",side_effect=corrupt):
            with self.assertRaises(s.IntegrityFailure):
                s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertFalse(MusicArtifact.objects.filter(version=self.version).exists())
        s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertEqual(MusicArtifact.objects.filter(version=self.version).count(),1)
