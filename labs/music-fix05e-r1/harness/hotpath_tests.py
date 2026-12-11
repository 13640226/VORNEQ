"""FIX05E-R1 exact canonical envelope, depth, resource and actual service tests."""
import hashlib
import io
from unittest import mock
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from apps.ai_core.music_core import serialize, new_version, MusicEvent
from apps.ai_core.music_core.errors import CoreError
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact
from r2tests.fixture import make_score

def checked(score, parent=None):
    raw=serialize.dumps(score)
    rebuilt,depth=serialize.loads_text(raw.decode("utf-8"),expected_digest=hashlib.sha256(raw).hexdigest(),_with_depth=True)
    assert rebuilt==score
    version=new_version(rebuilt,parent)
    return version,raw.decode("utf-8"),depth

class CanonicalHotPathTests(SimpleTestCase):
    def test_exact_unicode_and_parent_envelope(self):
        a,txt,depth=checked(make_score(1,notes=73))
        b,txt2,depth2=checked(make_score(1,notes=90),a)
        for version,text,d in ((a,txt,depth),(b,txt2,depth2)):
            sink=io.BytesIO()
            parts=s._verified_version_parts(version,text,d)
            self.assertIsNotNone(parts)
            n=s._write_verified_version(parts,sink)
            expected=serialize.dumps(version)
            self.assertEqual(sink.getvalue(),expected)
            self.assertEqual(n,len(expected))
            h=hashlib.sha256()
            s._write_verified_version(parts,s._DigestSink(h))
            self.assertEqual(h.hexdigest(),serialize.digest(version))
    def test_depth_witness_matches_original_encoder_boundary(self):
        event=make_score(1).tracks[0].events[0]
        for obj in (event,(event,),((event,),),make_score(1)):
            raw=serialize.dumps(obj)
            out,d=serialize.loads_text(raw.decode("utf-8"),_with_depth=True)
            self.assertEqual(out,obj)
            with mock.patch.object(serialize,"MAX_JSON_DEPTH",d+1):
                self.assertEqual(serialize.dumps(obj),raw)
            with mock.patch.object(serialize,"MAX_JSON_DEPTH",d):
                with self.assertRaises(CoreError):serialize.dumps(obj)
    def test_depth_boundary_falls_back(self):
        v,txt,d=checked(make_score(1))
        self.assertIsNotNone(s._verified_version_parts(v,txt,d))
        self.assertIsNone(s._verified_version_parts(v,txt,serialize.MAX_JSON_DEPTH-1))
    def test_size_limit_unchanged(self):
        v,txt,d=checked(make_score(1))
        parts=s._verified_version_parts(v,txt,d)
        expected=serialize.dumps(v)
        with mock.patch.object(serialize,"MAX_SERIALIZED_BYTES",len(expected)-1):
            with self.assertRaises(CoreError):s._write_verified_version(parts,io.BytesIO())
        with mock.patch.object(serialize,"MAX_SERIALIZED_BYTES",len(expected)):
            self.assertEqual(s._write_verified_version(parts,io.BytesIO()),len(expected))
    def test_short_write_and_bounded_utf8_chunks(self):
        v,txt,d=checked(make_score(1,notes=512))
        parts=s._verified_version_parts(v,txt,d)
        sink=mock.Mock();sink.write.return_value=0
        with self.assertRaises(OSError):s._write_verified_version(parts,sink)
        chunks=[]
        sink.write.side_effect=lambda raw:chunks.append(raw) or len(raw)
        s._write_verified_version(parts,sink)
        self.assertTrue(all(0<len(x)<=65536 for x in chunks))
        self.assertEqual(b"".join(chunks),serialize.dumps(v))
    def test_stream_encoder_preserves_bytes_and_buffer_bound(self):
        v,_,_=checked(make_score(1,notes=512))
        chunks=[]
        sink=mock.Mock();sink.write.side_effect=lambda raw:chunks.append(raw) or len(raw)
        n=serialize.write_canonical(v,sink)
        self.assertEqual(b"".join(chunks),serialize.dumps(v))
        self.assertEqual(n,sum(map(len,chunks)))
        self.assertTrue(all(0<len(x)<=65536 for x in chunks))
    def test_invalid_digest_and_noncanonical_text_refused(self):
        raw=serialize.dumps(make_score(1))
        with self.assertRaises(CoreError):serialize.loads_text(raw.decode("utf-8"),expected_digest="0"*64,_with_depth=True)
        changed=raw.replace(b":",b": ",1)
        with self.assertRaises(CoreError):serialize.loads_text(changed.decode("utf-8"),expected_digest=hashlib.sha256(changed).hexdigest(),_with_depth=True)

@override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True)
class RealHotPathTests(TransactionTestCase):
    def test_actual_export_reuses_only_fully_verified_text(self):
        user=get_user_model().objects.create_user("fix05e-r1-synthetic")
        project=s.create_project(user,"R1 canonical")
        row=s.save_score_version(user,project.pk,make_score(user.pk))
        version=s.read_score_version(user,row.pk)
        expected=serialize.dumps(version)
        with mock.patch.object(s,"_write_verified_version",wraps=s._write_verified_version) as spy:
            s.prepare_export(user,row.pk,"v2json")
            self.assertEqual(spy.call_count,1)
            result=s.open_stored_v2json(user,row.pk)
            try:self.assertEqual(result.file.read(),expected)
            finally:result.close()
            self.assertEqual(spy.call_count,2)
        artifact=MusicArtifact.objects.get(version=row)
        self.assertEqual(artifact.sha256,hashlib.sha256(expected).hexdigest())
        row.digest="0"*64
        with self.assertRaises(s.IntegrityFailure):s._checked_version(row,with_depth=True)
