"""FIX05D synthetic private staging and actual HTTP V2JSON integration."""
import hashlib
import os
from unittest import mock
from contextlib import contextmanager
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from apps.ai_core.music_core import serialize
from apps.music_studio import services as s, streaming
from apps.music_studio.models import MusicArtifact
from apps.music_studio.tests.test_music_studio_02a import URLS, SPEC, url

class PrivateStageTests(SimpleTestCase):
    def test_exact_and_detached_handle(self):
        raw=b"a"*(streaming.CHUNK_BYTES+7)
        with streaming.PrivateStage(len(raw)) as stage:
            self.assertEqual(stage.write(raw[:7]),7)
            stage.write(raw[7:])
            self.assertEqual(stage.seal(),(len(raw),hashlib.sha256(raw).hexdigest()))
            with self.assertRaises(OSError):stage.write(b"x")
            f=stage.detach()
        try:self.assertEqual(f.read(),raw)
        finally:f.close()
    def test_limit_no_partial_acceptance(self):
        with streaming.PrivateStage(4) as stage:
            stage.write(b"abcd")
            with self.assertRaises(streaming.StageLimit):stage.write(b"e")
            with self.assertRaises(OSError):stage.detach()
    def test_readback_corruption_refused(self):
        with streaming.PrivateStage(4) as stage:
            stage.write(b"abcd")
            stage._file.seek(0)
            stage._file.write(b"x")
            with self.assertRaises(OSError):stage.seal()
            with self.assertRaises(OSError):stage.detach()
    def test_short_write_refused_and_closed(self):
        f=mock.Mock()
        f.write.return_value=1
        with mock.patch.object(streaming.tempfile,"TemporaryFile",return_value=f):
            with self.assertRaises(OSError):
                with streaming.PrivateStage(10) as stage:stage.write(b"abc")
        f.close.assert_called_once()

    def test_detached_handles_retain_capacity_until_close(self):
        with streaming.PrivateStage(8) as a:
            a.write(b"one")
            a.seal()
            first=a.detach()
        with streaming.PrivateStage(8) as b:
            b.write(b"two")
            b.seal()
            second=b.detach()
        try:
            with self.assertRaises(streaming.StageBusy):
                streaming.PrivateStage(8)
            first.close()
            first.close()
            with streaming.PrivateStage(8) as c:
                c.write(b"three")
                c.seal()
        finally:
            first.close()
            second.close()

@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True,ROOT_URLCONF=URLS)
class StreamingIntegrationTests(TransactionTestCase):
    # Actual commit/rollback boundaries; do not suppress request_finished or
    # close_old_connections. A TestCase would wrap each request in an outer transaction.
    def setUp(self):
        self.user=get_user_model().objects.create_user("fix05d-owner")
        self.other=get_user_model().objects.create_user("fix05d-other")
        self.project=s.create_project(self.user,"Streaming synthetic")
        self.version=s.compose_version(self.user,self.project.pk,SPEC)
        self.client.force_login(self.user)
        self.get_url=url("download",version_id=self.version.pk,kind="v2json")
        self.post_url=url("export",version_id=self.version.pk,kind="v2json")
    def count(self):return MusicArtifact.objects.filter(version=self.version).count()
    def assert_db_usable(self):
        self.assertFalse(connection.in_atomic_block)
        self.assertTrue(connection.get_autocommit())
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            self.assertEqual(cur.fetchone()[0],1)
        self.assertEqual(self.count(),1)

    @contextmanager
    def capture_download(self, *, head=False):
        # Capture the actual service-owned handle before Django's test handler
        # replaces streaming_content. No fake file, no fake response.
        real=s.open_stored_v2json
        opened=[]
        def observe(*args,**kwargs):
            result=real(*args,**kwargs)
            opened.append(result.file)
            return result
        response=None
        try:
            with mock.patch.object(s,"open_stored_v2json",side_effect=observe):
                response=(self.client.head if head else self.client.get)(self.get_url)
            self.assertEqual(len(opened),1)
            self.assertFalse(opened[0].closed)
            yield response,opened[0]
        finally:
            if response is not None and not response.closed:
                response.close()
            # A failure before response construction must not leak a real file.
            for f in opened:
                if not f.closed:
                    f.close()
        self.assertTrue(opened[0].closed)
        self.assert_db_usable()
    def expected(self):return serialize.dumps(s.read_score_version(self.user,self.version.pk))
    def create(self):
        r=self.client.post(self.post_url)
        self.assertEqual(r.status_code,302)
        self.assertEqual(r["Location"],self.get_url)
        self.assertEqual(self.count(),1)
    def test_actual_post_get_exact_bytes_and_idempotency(self):
        expected=self.expected()
        self.create()
        a=MusicArtifact.objects.get(version=self.version)
        self.create()
        self.assertEqual(MusicArtifact.objects.get(version=self.version).pk,a.pk)
        with self.capture_download() as (r,f):
            self.assertTrue(r.streaming)
            self.assertEqual(r.status_code,200)
            self.assertEqual(int(r["Content-Length"]),len(expected))
            self.assertEqual(r["X-VORNEQ-Export-SHA256"],hashlib.sha256(expected).hexdigest())
            self.assertIn("no-store",r["Cache-Control"])
            with CaptureQueriesContext(connection) as q:
                chunks=list(r.streaming_content)
            self.assertEqual(len(q),0)
            self.assertTrue(all(0<len(c)<=65536 for c in chunks))
            self.assertEqual(b"".join(chunks),expected)
            self.assertTrue(r.closed)
            self.assertTrue(f.closed)
    def test_unprepared_get_and_head_never_create(self):
        self.assertEqual(self.client.get(self.get_url).status_code,404)
        self.assertEqual(self.client.head(self.get_url).status_code,404)
        self.assertEqual(self.count(),0)
    def test_owner_bound_after_publication(self):
        self.create()
        self.client.force_login(self.other)
        for response in (self.client.get(self.get_url),self.client.head(self.get_url),self.client.post(self.post_url)):
            self.assertEqual(response.status_code,404)
        self.assertEqual(self.count(),1)
    def test_head_verified_and_closed(self):
        self.create()
        with self.capture_download(head=True) as (r,f):
            self.assertEqual(r.status_code,200)
            self.assertGreater(int(r["Content-Length"]),0)
            self.assertEqual(b"".join(r.streaming_content),b"")
            self.assertTrue(r.closed)
            self.assertTrue(f.closed)
    def test_early_close_releases_private_handle(self):
        self.create()
        with self.capture_download() as (r,f):
            self.assertEqual(r.status_code,200)
            r.close()
            self.assertTrue(r.closed)
            self.assertTrue(f.closed)
    def test_midstream_disconnect_releases_handle_and_preserves_artifact(self):
        from r2tests.fixture import make_score
        self.version=s.save_score_version(self.user,self.project.pk,make_score(self.user.pk,notes=512))
        self.get_url=url("download",version_id=self.version.pk,kind="v2json")
        self.post_url=url("export",version_id=self.version.pk,kind="v2json")
        self.create()
        original=MusicArtifact.objects.get(version=self.version)
        with self.capture_download() as (r,f):
            self.assertGreater(int(r["Content-Length"]),65536)
            it=iter(r.streaming_content)
            chunk=next(it)
            self.assertEqual(len(chunk),65536)
            self.assertFalse(f.closed)
            r.close()
            self.assertTrue(r.closed)
            self.assertTrue(f.closed)
        self.assertEqual(MusicArtifact.objects.get(version=self.version).pk,original.pk)
        with self.capture_download() as (r,f):
            raw=b"".join(r.streaming_content)
            self.assertEqual(hashlib.sha256(raw).hexdigest(),original.sha256)
            self.assertEqual(len(raw),original.size)
            self.assertTrue(f.closed)
    def test_partial_encoder_error_rolls_back_and_releases_stage(self):
        real=streaming.tempfile.TemporaryFile
        opened=[]
        def create_file(*a,**kw):
            f=real(*a,**kw);opened.append(f);return f
        def fail(core,sink):
            sink.write(b"partial")
            raise OSError("synthetic write failure")
        target,name=(s,"_write_verified_version") if os.environ["TREE"]=="fix05e-r1" else (serialize,"write_canonical")
        with mock.patch.object(streaming.tempfile,"TemporaryFile",side_effect=create_file), mock.patch.object(target,name,side_effect=fail):
            with self.assertRaises(s.JobAborted):s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertEqual(self.count(),0)
        self.assertTrue(opened and all(f.closed for f in opened))
        self.create()
    def test_artifact_limit_no_publication(self):
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_ARTIFACT_BYTES=16):
            with self.assertRaises(s.StorageQuotaExceeded):s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertEqual(self.count(),0)
    def test_post_insert_verification_failure_rolls_back(self):
        with mock.patch.object(s,"_stage_stored_v2json",side_effect=s.IntegrityFailure("synthetic verification failure")):
            with self.assertRaises(s.IntegrityFailure):s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertEqual(self.count(),0)
        self.create()
    def test_tampered_content_refused_before_stream(self):
        core=s.read_score_version(self.user,self.version.pk)
        version=s.get_version_row(self.user,self.version.pk)
        expected=serialize.dumps(core)
        corrupt=bytes([expected[0]^1])+expected[1:]
        MusicArtifact.objects.create(version=version,kind="v2json",content=corrupt,
            sha256=hashlib.sha256(expected).hexdigest(),size=len(expected),
            filename=s._filename(version.export_title,version.number,"vorneq.json"),
            content_type="application/json",provenance=s.provenance_for(version,core=core),
            license=s.license_for(version))
        r=self.client.get(self.get_url)
        self.assertEqual(r.status_code,500)
        self.assertFalse(r.streaming)
        self.assertNotIn("X-VORNEQ-Export-SHA256",r)
    def test_valid_digest_for_wrong_content_refused(self):
        core=s.read_score_version(self.user,self.version.pk)
        version=s.get_version_row(self.user,self.version.pk)
        wrong=b'{}'
        MusicArtifact.objects.create(version=version,kind="v2json",content=wrong,
            sha256=hashlib.sha256(wrong).hexdigest(),size=len(wrong),
            filename=s._filename(version.export_title,version.number,"vorneq.json"),
            content_type="application/json",provenance=s.provenance_for(version,core=core),
            license=s.license_for(version))
        with self.assertRaises(s.IntegrityFailure):s.open_stored_v2json(self.user,self.version.pk)
    def test_legacy_bytes_api_unchanged(self):
        expected=self.expected()
        a=s.export_version(self.user,self.version.pk,"v2json")
        b=s.stored_export(self.user,self.version.pk,"v2json")
        self.assertEqual(a,b)
        self.assertEqual(a.content,expected)

    def test_job_abort_after_staging_rolls_back_and_closes(self):
        real_slot=s.job_slot
        real_file=streaming.tempfile.TemporaryFile
        opened=[]
        def file_factory(*a,**kw):
            f=real_file(*a,**kw)
            opened.append(f)
            return f
        @contextmanager
        def abort_at_exit(user):
            with real_slot(user):
                yield
                raise s.JobAborted("synthetic transaction exit failure")
        with mock.patch.object(s,"job_slot",abort_at_exit), mock.patch.object(streaming.tempfile,"TemporaryFile",side_effect=file_factory):
            with self.assertRaises(s.JobAborted):
                s.prepare_export(self.user,self.version.pk,"v2json")
        self.assertEqual(self.count(),0)
        self.assertTrue(opened and all(f.closed for f in opened))
        self.create()
