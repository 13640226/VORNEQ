import hashlib
import io
import struct
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, connections, IntegrityError, transaction
from django.test import Client, TransactionTestCase, override_settings, RequestFactory
from django.urls import path
from django.middleware.csrf import get_token
from django.contrib.auth.models import AnonymousUser

from apps.music_studio import audio_library as lib, audio_views as views, services as s
from apps.music_studio.models import MusicAudioAsset, MusicAudioChunk
from apps.music_studio.wav_intake import InvalidWav, READ_BLOCK


def wav(n=8, byte=0):
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", n+36, b"WAVE", b"fmt ", 16,
                       1, 2, 44100, 176400, 4, 16, b"data", n) + bytes([byte])*n


# Explicit test-only routes: startup registry remains default-off.
urlpatterns = [
    path("lab-audio/<uuid:project_id>/upload/", views.audio_upload),
    path("lab-audio/<uuid:asset_id>/download/", views.audio_download),
    path("lab-audio/<uuid:asset_id>/play/", views.audio_play),
]


FLAGS = dict(VORNEQ_MUSIC_STUDIO_ENABLED=True, VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True,
             VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=True)


@override_settings(**FLAGS)
class AudioLibraryTests(TransactionTestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("audio-owner")
        self.other = get_user_model().objects.create_user("audio-other")
        self.project = s.create_project(self.owner, "Synthetic audio")
        self.factory = RequestFactory()

    def save(self, data=None):
        data = wav() if data is None else data
        return lib.import_wav(self.owner, self.project.pk, io.BytesIO(data), len(data))

    def test_roundtrip_chunk_boundary_and_quota(self):
        data = wav(READ_BLOCK+4)
        row = self.save(data)
        self.assertEqual(row.chunks.count(), 2)
        self.assertEqual(s.stored_bytes(self.owner), len(data))
        self.assertEqual(s.stored_bytes(self.owner, self.project.pk), len(data))
        meta, stream = lib.verified_audio(self.owner, row.pk)
        with stream:
            self.assertEqual(stream.read(), data)
        self.assertEqual(meta.sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(lib.list_audio(self.owner, self.project.pk)[0].pk, row.pk)

    def test_three_minute_synthetic_storage_roundtrip(self):
        from apps.music_studio.tests.test_wav_intake_03a import ZeroStream, header
        from apps.music_studio.wav_intake import inspect_wav
        n = 180 * 44100 * 4
        expected = inspect_wav(ZeroStream(header(n), n))
        row = lib.import_wav(self.owner, self.project.pk, ZeroStream(header(n), n), expected.size)
        self.assertEqual(row.sha256, expected.sha256)
        self.assertEqual(row.chunks.count(), (expected.size + READ_BLOCK - 1) // READ_BLOCK)
        self.assertEqual(s.stored_bytes(self.owner), expected.size)
        meta, stream = lib.verified_audio(self.owner, row.pk)
        with stream:
            self.assertEqual(inspect_wav(stream), expected)
        self.assertEqual(meta.frames, 7938000)

    def test_invalid_is_atomic(self):
        with self.assertRaises(InvalidWav):
            self.save(wav()[:-1])
        self.assertFalse(MusicAudioAsset.objects.exists())
        self.assertFalse(MusicAudioChunk.objects.exists())

    def test_wrong_owner_never_reads_stream(self):
        class Unreadable:
            def read(self, n):
                raise AssertionError("read before authorization")
        with self.assertRaises(s.NotFound):
            lib.import_wav(self.other, self.project.pk, Unreadable(), 52)

    def test_owner_isolation(self):
        row = self.save()
        for call, pk in ((lib.verified_audio, row.pk), (lib.delete_audio, row.pk),
                         (lib.list_audio, self.project.pk)):
            with self.assertRaises(s.NotFound):
                call(self.other, pk)

    def test_quota_and_duplicate(self):
        row = self.save()
        with self.assertRaises(lib.DuplicateAudio):
            self.save()
        with override_settings(VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES=row.size):
            with self.assertRaises(s.StorageQuotaExceeded):
                self.save(wav(byte=1))
        self.assertEqual(MusicAudioAsset.objects.count(), 1)

    def test_delete_releases_quota_and_project_cascade(self):
        row = self.save()
        lib.delete_audio(self.owner, row.pk)
        self.assertEqual(s.stored_bytes(self.owner), 0)
        row = self.save()
        s.delete_project(self.owner, self.project.pk)
        self.assertFalse(MusicAudioChunk.objects.filter(asset_id=row.pk).exists())

    def test_missing_chunk_fails_closed(self):
        row = self.save()
        row.chunks.all().delete()
        with self.assertRaises(s.IntegrityFailure):
            lib.verified_audio(self.owner, row.pk)

    def test_immutable_database_rows(self):
        row = self.save()
        for qs, change in ((MusicAudioAsset.objects.filter(pk=row.pk), {"title":"tampered"}),
                           (row.chunks.all(), {"content":bytes(row.size)})):
            with self.assertRaises(IntegrityError), transaction.atomic():
                qs.update(**change)

    def test_db_exact_chunk_length(self):
        row = self.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            MusicAudioChunk.objects.create(asset=row, number=1, size=9, content=b"x")

    def test_rollback_after_metadata(self):
        with patch.object(MusicAudioChunk.objects, "bulk_create", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.save()
        self.assertEqual(s.stored_bytes(self.owner), 0)
        self.assertFalse(MusicAudioChunk.objects.exists())

    def test_disabled_gate(self):
        with override_settings(VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=False):
            with self.assertRaises(s.StudioDisabled):
                self.save()

    def upload_request(self, data, token=True, **extra):
        request = self.factory.post("/audio/", data=data, content_type="application/octet-stream", **extra)
        request.user = self.owner
        if token:
            csrf = get_token(request)
            request.COOKIES[settings.CSRF_COOKIE_NAME] = request.META["CSRF_COOKIE"]
            request.META["HTTP_X_CSRFTOKEN"] = csrf
        return request

    def test_http_csrf_required(self):
        r = views.audio_upload(self.upload_request(wav(), token=False), self.project.pk)
        self.assertEqual(r.status_code, 403)
        self.assertFalse(MusicAudioAsset.objects.exists())

    def test_http_raw_upload_and_download(self):
        raw = wav()
        request = self.upload_request(raw)
        response = views.audio_upload(request, self.project.pk)
        self.assertEqual(response.status_code, 201)
        row = MusicAudioAsset.objects.get()
        request = self.factory.get("/download/")
        request.user = self.owner
        response = views.audio_download(request, row.pk)
        try:
            self.assertEqual(b"".join(response.streaming_content), raw)
            self.assertEqual(response["Content-Type"], "audio/wav")
            self.assertIn(".wav", response["Content-Disposition"])
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        finally:
            response.close()

    def test_http_reject_missing_length(self):
        request = self.upload_request(wav())
        request.META.pop("CONTENT_LENGTH", None)
        self.assertEqual(views.audio_upload(request, self.project.pk).status_code, 411)

    def test_http_reject_content_encoding(self):
        request = self.upload_request(wav(), HTTP_CONTENT_ENCODING="gzip")
        self.assertEqual(views.audio_upload(request, self.project.pk).status_code, 415)

    @override_settings(ROOT_URLCONF=__name__)
    def test_full_middleware_rejects_multipart_before_parser(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        with patch("django.http.multipartparser.MultiPartParser.parse",
                   side_effect=AssertionError("multipart parsed before rejection")):
            response = client.post(f"/lab-audio/{self.project.pk}/upload/", {"file":"bad"}, secure=True)
        self.assertEqual(response.status_code, 415)
        self.assertFalse(MusicAudioAsset.objects.exists())

    @override_settings(ROOT_URLCONF=__name__)
    def test_full_middleware_csrf_and_authenticated_download(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        url = f"/lab-audio/{self.project.pk}/upload/"
        self.assertEqual(client.post(url, wav(), content_type="application/octet-stream", secure=True, HTTP_REFERER="https://testserver/").status_code, 403)
        request = self.factory.get("/")
        token = get_token(request)
        client.cookies[settings.CSRF_COOKIE_NAME] = request.META["CSRF_COOKIE"]
        result = client.post(url, wav(), content_type="application/octet-stream", secure=True,
                             HTTP_REFERER="https://testserver/", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 201)
        pk = result.json()["id"]
        response = client.get(f"/lab-audio/{pk}/download/", secure=True)
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), wav())
        finally:
            response.close()
        client.force_login(self.other)
        self.assertEqual(client.get(f"/lab-audio/{pk}/download/", secure=True).status_code, 404)

    @override_settings(ROOT_URLCONF=__name__)
    def test_saved_audio_inline_and_owner_boundary(self):
        row = self.save(wav(44100*4))
        client = Client()
        client.force_login(self.owner)
        url = f"/lab-audio/{row.pk}/play/"
        response = client.get(url, secure=True)
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "audio/wav")
            self.assertTrue(response["Content-Disposition"].startswith("inline;"))
            self.assertEqual(b"".join(response.streaming_content), wav(44100*4))
            self.assertIn("no-store", response["Cache-Control"])
        finally:
            response.close()
        other = Client()
        other.force_login(self.other)
        self.assertEqual(other.get(url, secure=True).status_code, 404)
        with override_settings(VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=False):
            self.assertEqual(client.get(url, secure=True).status_code, 404)

    @override_settings(ROOT_URLCONF="apps.music_studio.tests.urls",
                       STORAGES={**settings.STORAGES, "staticfiles": {
                           "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
    def test_project_library_template_and_flag(self):
        from django.urls import reverse
        from django.utils import translation
        row = self.save()
        client = Client()
        client.force_login(self.owner)
        with translation.override("en"):
            url = reverse("music_studio:project", kwargs={"project_id": self.project.pk})
        response = client.get(url, secure=True)
        self.assertContains(response, "data-audio-library")
        self.assertContains(response, "data-audio-play")
        self.assertContains(response, str(row.pk))
        self.assertContains(response, "audio_library.js")
        with override_settings(VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=False):
            self.assertNotContains(client.get(url, secure=True), "data-audio-library")

    @override_settings(ROOT_URLCONF=__name__)
    def test_seek_single_ranges_and_headers(self):
        raw = wav(READ_BLOCK*2+4, byte=19)
        row = self.save(raw)
        client = Client()
        client.force_login(self.owner)
        url = f"/lab-audio/{row.pk}/play/"
        for header, start, end in (
            ("bytes=0-43", 0, 43),
            ("bytes=65530-65550", 65530, 65550),
            ("bytes=65536-", 65536, len(raw)-1),
            ("bytes=-16", len(raw)-16, len(raw)-1),
            ("bytes=0-9999999", 0, len(raw)-1),
            ("bytes=-9999999", 0, len(raw)-1),
        ):
            with self.subTest(header=header):
                response = client.get(url, secure=True, HTTP_RANGE=header)
                try:
                    self.assertEqual(response.status_code, 206)
                    self.assertEqual(response["Accept-Ranges"], "bytes")
                    self.assertEqual(response["Content-Range"], f"bytes {start}-{end}/{len(raw)}")
                    self.assertEqual(int(response["Content-Length"]), end-start+1)
                    self.assertEqual(response["ETag"], '"'+row.sha256+'"')
                    self.assertEqual(response["Content-Type"], "audio/wav")
                    self.assertIn("no-store", response["Cache-Control"])
                    self.assertEqual(b"".join(response.streaming_content), raw[start:end+1])
                finally:
                    response.close()

    @override_settings(ROOT_URLCONF=__name__)
    def test_seek_invalid_ranges_and_conditional_fallback(self):
        raw = wav()
        row = self.save(raw)
        client = Client()
        client.force_login(self.owner)
        url = f"/lab-audio/{row.pk}/play/"
        for header in ("bytes=52-", "bytes=12-4", "bytes=-0", "bytes=-",
                       "bytes=0-1,4-5", "items=0-3", "bytes="+"9"*100+"-", "bytes=+1-3"):
            with self.subTest(header=header):
                response = client.get(url, secure=True, HTTP_RANGE=header)
                self.assertEqual(response.status_code, 416)
                self.assertEqual(response["Content-Range"], "bytes */52")
                self.assertEqual(response.content, b"")
                self.assertIn("no-store", response["Cache-Control"])
        for condition, expected, body in (('"wrong"', 200, raw), ('"'+row.sha256+'"', 206, raw[4:8])):
            response = client.get(url, secure=True, HTTP_RANGE="bytes=4-7", HTTP_IF_RANGE=condition)
            try:
                self.assertEqual(response.status_code, expected)
                self.assertEqual(b"".join(response.streaming_content), body)
            finally:
                response.close()
        response = client.get(f"/lab-audio/{row.pk}/download/", secure=True, HTTP_RANGE="bytes=0-3")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), raw)
        finally:
            response.close()

    @override_settings(ROOT_URLCONF="apps.music_studio.tests.urls", LOGIN_URL="/lab-login/",
                       STORAGES={**settings.STORAGES, "staticfiles": {
                           "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
    def test_seek_authentication_and_integrity_before_emission(self):
        row = self.save()
        from django.urls import reverse
        url = reverse("music_studio:audio_play", kwargs={"asset_id": row.pk})
        client = Client()
        self.assertEqual(client.get(url, secure=True, HTTP_RANGE="bytes=0-3").status_code, 302)
        client.force_login(self.other)
        response = client.get(url, secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("Content-Range", response)
        client.force_login(self.owner)
        with override_settings(VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=False):
            self.assertEqual(client.get(url, secure=True, HTTP_RANGE="bytes=0-3").status_code, 404)
        row.chunks.all().delete()
        response = client.get(url, secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.streaming)

    def test_seek_iterator_closes_on_response_close_and_limits_reads(self):
        raw = wav(READ_BLOCK*2)
        row = self.save(raw)
        stream = io.BytesIO(raw)
        request = self.factory.get("/play/", HTTP_RANGE="bytes=44-65580")
        request.user = self.owner
        with patch.object(lib, "verified_audio", return_value=(row, stream)):
            response = views.audio_play(request, row.pk)
            self.assertEqual(response.status_code, 206)
            iterator = iter(response.streaming_content)
            self.assertEqual(len(next(iterator)), READ_BLOCK)
            response.close()
            self.assertTrue(stream.closed)

    # ---------------------------------------------------------- SEEK-01B-A controls
    @override_settings(ROOT_URLCONF=__name__)
    def test_seek_01b_a_invalid_range_rebuilds_nothing(self):
        raw = wav()
        row = self.save(raw)
        client = Client()
        url = f"/lab-audio/{row.pk}/play/"
        with patch.object(lib, "verified_audio", side_effect=AssertionError("payload rebuilt")) as rebuild:
            client.force_login(self.owner)
            for header in ("bytes=52-", "bytes=12-4", "bytes=-0", "bytes="+"9"*100+"-"):
                with self.subTest(header=header):
                    response = client.get(url, secure=True, HTTP_RANGE=header)
                    self.assertEqual(response.status_code, 416)
                    self.assertEqual(response["Content-Range"], "bytes */52")
                    self.assertIn("no-store", response["Cache-Control"])
            client.force_login(self.other)
            response = client.get(url, secure=True, HTTP_RANGE="bytes=52-")
            self.assertEqual(response.status_code, 404)          # owner check precedes 416
            self.assertNotIn("Content-Range", response)
            rebuild.assert_not_called()

    @override_settings(ROOT_URLCONF=__name__, VORNEQ_MUSIC_AUDIO_MAX_RANGE_BYTES=READ_BLOCK)
    def test_seek_01b_a_range_response_is_capped(self):
        raw = wav(READ_BLOCK*2+4, byte=7)
        row = self.save(raw)
        client = Client()
        client.force_login(self.owner)
        url = f"/lab-audio/{row.pk}/play/"
        for header, start in (("bytes=10-", 10), ("bytes=0-9999999", 0), ("bytes=-99999999", 0)):
            with self.subTest(header=header):
                response = client.get(url, secure=True, HTTP_RANGE=header)
                try:
                    end = start + READ_BLOCK - 1
                    self.assertEqual(response.status_code, 206)
                    self.assertEqual(response["Content-Range"], f"bytes {start}-{end}/{len(raw)}")
                    self.assertEqual(int(response["Content-Length"]), READ_BLOCK)
                    self.assertEqual(b"".join(response.streaming_content), raw[start:end+1])
                finally:
                    response.close()
        response = client.get(url, secure=True, HTTP_RANGE="bytes=-16")    # small ranges unchanged
        try:
            self.assertEqual(response["Content-Range"], f"bytes {len(raw)-16}-{len(raw)-1}/{len(raw)}")
        finally:
            response.close()

    def test_seek_01b_a_invalid_cap_setting_fails_closed(self):
        from django.core.exceptions import ImproperlyConfigured
        for value in (0, READ_BLOCK-1, 64*1024*1024+1, "2"):
            with self.subTest(value=value), override_settings(VORNEQ_MUSIC_AUDIO_MAX_RANGE_BYTES=value):
                with self.assertRaises(ImproperlyConfigured):
                    views.max_range_bytes()

    def test_seek_01b_a_read_and_job_key_pools_are_disjoint(self):
        from apps.music_studio import jobs
        for pk in (1, 2, 10**12):
            job_keys = set(sum(jobs.candidate_keys(pk), []))
            read_keys = set(sum(jobs.read_candidate_keys(pk), []))
            self.assertEqual(len(read_keys), jobs.read_per_user_slots() + jobs.read_global_slots())
            self.assertFalse(job_keys & read_keys)

    @override_settings(ROOT_URLCONF=__name__)
    def test_seek_01b_a_busy_read_is_empty_429(self):
        row = self.save()
        client = Client()
        client.force_login(self.owner)
        with patch.object(s, "read_slot", side_effect=s.Busy("read pool full")) as admitted:
            for path in ("play", "download"):
                with self.subTest(path=path):
                    response = client.get(f"/lab-audio/{row.pk}/{path}/", secure=True,
                                          HTTP_RANGE="bytes=0-3")
                    self.assertEqual(response.status_code, 429)
                    self.assertEqual(response["Retry-After"], "2")
                    self.assertEqual(response.content, b"")
                    self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(admitted.call_count, 2)

    # PostgreSQL advisory locks are re-entrant within one session, so slot exhaustion
    # from the same connection is only observable on the SQLite slot table; the
    # PostgreSQL equivalent holds the slots from other sessions
    # (AudioReadSlotConcurrencyTests).
    @skipUnless(connection.vendor == "sqlite", "process-local slot table (SQLite)")
    @override_settings(ROOT_URLCONF=__name__)
    def test_seek_01b_a_reads_do_not_consume_job_slots(self):
        raw = wav()
        row = self.save(raw)
        client = Client()
        client.force_login(self.owner)
        url = f"/lab-audio/{row.pk}/play/"
        with s.job_slot(self.owner), s.job_slot(self.owner):          # all compose slots taken
            response = client.get(url, secure=True, HTTP_RANGE="bytes=0-3")
            try:
                self.assertEqual(response.status_code, 206)
                self.assertEqual(b"".join(response.streaming_content), raw[:4])
            finally:
                response.close()
        with s.read_slot(self.owner), s.read_slot(self.owner):        # all read slots taken
            with s.job_slot(self.owner):                              # compose still admitted
                pass
            for path in ("play", "download"):
                with self.subTest(path=path):
                    response = client.get(f"/lab-audio/{row.pk}/{path}/", secure=True,
                                          HTTP_RANGE="bytes=0-3")
                    self.assertEqual(response.status_code, 429)
                    self.assertEqual(response["Retry-After"], "2")
                    self.assertEqual(response.content, b"")
                    self.assertIn("no-store", response["Cache-Control"])

    def test_http_anonymous_redirect(self):
        request = self.factory.get("/audio/")
        request.user = AnonymousUser()
        self.assertEqual(views.audio_list(request, self.project.pk).status_code, 302)


@skipUnless(connection.vendor == "postgresql", "native PostgreSQL concurrency only")
@override_settings(**FLAGS, VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES=52,
                   VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2,
                   VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=4)
class AudioQuotaConcurrencyTests(TransactionTestCase):
    def test_two_uploads_one_quota_winner(self):
        owner = get_user_model().objects.create_user("quota-race")
        project = s.create_project(owner, "Race")
        barrier = Barrier(2)

        def worker(byte):
            try:
                u = get_user_model().objects.get(pk=owner.pk)
                raw = wav(byte=byte)
                barrier.wait(timeout=10)
                try:
                    lib.import_wav(u, project.pk, io.BytesIO(raw), len(raw))
                    return "stored"
                except s.StorageQuotaExceeded:
                    return "quota"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(worker, (1, 2)))
        self.assertCountEqual(result, ["stored", "quota"])
        self.assertEqual(MusicAudioAsset.objects.count(), 1)
        self.assertEqual(s.stored_bytes(owner), 52)


@skipUnless(connection.vendor == "postgresql", "native PostgreSQL advisory locks only")
@override_settings(**FLAGS, ROOT_URLCONF=__name__,
                   VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS=2, VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS=4,
                   VORNEQ_MUSIC_AUDIO_MAX_CONCURRENT_READS=2, VORNEQ_MUSIC_AUDIO_MAX_GLOBAL_READS=4)
class AudioReadSlotConcurrencyTests(TransactionTestCase):
    """SEEK-01B-A on PostgreSQL: slots are held by other database sessions (threads)."""

    def setUp(self):
        self.owner = get_user_model().objects.create_user("read-slot-owner")
        project = s.create_project(self.owner, "Read slots")
        raw = wav()
        self.raw = raw
        self.row = lib.import_wav(self.owner, project.pk, io.BytesIO(raw), len(raw))
        self.client.force_login(self.owner)

    def hold(self, slot, count):
        """Hold `count` slots in separate sessions until the returned release() is called."""
        from threading import Event
        ready, release = Barrier(count + 1), Event()

        def worker(_):
            try:
                user = get_user_model().objects.get(pk=self.owner.pk)
                with slot(user):
                    ready.wait(timeout=10)
                    release.wait(timeout=30)
            finally:
                connections.close_all()

        pool = ThreadPoolExecutor(max_workers=count)
        futures = [pool.submit(worker, i) for i in range(count)]
        ready.wait(timeout=10)

        def done():
            release.set()
            for future in futures:
                future.result(timeout=30)
            pool.shutdown()
        return done

    def test_full_job_pool_does_not_block_playback(self):
        release = self.hold(s.job_slot, 2)
        try:
            response = self.client.get(f"/lab-audio/{self.row.pk}/play/", secure=True,
                                       HTTP_RANGE="bytes=0-3")
            try:
                self.assertEqual(response.status_code, 206)
                self.assertEqual(b"".join(response.streaming_content), self.raw[:4])
            finally:
                response.close()
        finally:
            release()

    def test_full_read_pool_returns_429_and_keeps_jobs_admitted(self):
        release = self.hold(s.read_slot, 2)
        try:
            with s.job_slot(self.owner):                     # compose pool still free
                pass
            for path in ("play", "download"):
                with self.subTest(path=path):
                    response = self.client.get(f"/lab-audio/{self.row.pk}/{path}/", secure=True,
                                               HTTP_RANGE="bytes=0-3")
                    self.assertEqual(response.status_code, 429)
                    self.assertEqual(response["Retry-After"], "2")
                    self.assertEqual(response.content, b"")
        finally:
            release()
        response = self.client.get(f"/lab-audio/{self.row.pk}/play/", secure=True,
                                   HTTP_RANGE="bytes=0-3")           # released: admitted again
        try:
            self.assertEqual(response.status_code, 206)
        finally:
            response.close()
