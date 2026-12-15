"""R12-FIX02: test transient admission retry without weakening hard caps."""
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from django.utils import translation
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.db import transaction
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase

from apps.music_studio import audio_views as av, audio_library as lib, services as s, stream_budget as sb
from apps.music_studio.tests.test_audio_library_03b import FLAGS, wav
import io
from apps.music_studio.range_admission import RangeAdmissionQueue


class RangeRetryTests(SimpleTestCase):
    def request(self, ranged=True):
        req = RequestFactory().get("/lab-audio/", **({"HTTP_RANGE": "bytes=0-3"} if ranged else {}))
        req.user = object()
        return req

    @override_settings(VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED=False)
    def test_default_off_never_retries(self):
        with patch.object(av, "_audio_response", side_effect=s.Busy("full")) as read:
            self.assertEqual(av._play_with_admission(self.request(), "asset").status_code, 429)
            self.assertEqual(read.call_count, 1)

    @override_settings(VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED=True, VORNEQ_ENV="production")
    def test_live_gate(self):
        with self.assertRaises(ImproperlyConfigured):
            av._play_with_admission(self.request(), "asset")


@override_settings(**FLAGS, ROOT_URLCONF="apps.music_studio.tests.test_audio_library_03b",
                   VORNEQ_ENV="development", VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED=True)
class NativeRangeRetryTests(TransactionTestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("range-retry-owner")
        project = s.create_project(self.owner, "Range retry synthetic")
        raw = wav()
        self.row = lib.import_wav(self.owner, project.pk, io.BytesIO(raw), len(raw))
        self.raw = raw
        self.client.force_login(self.owner)
        self.url = f"/lab-audio/{self.row.pk}/play/"
        self.budget = sb.SnapshotBudget()
        p = patch.object(sb, "_budget", self.budget)
        p.start()
        self.addCleanup(p.stop)

    def test_transient_verified_read_releases_reservation_before_retry(self):
        real = lib.verified_audio
        calls = []
        def read(user, asset):
            calls.append(1)
            if len(calls) == 1:
                raise s.Busy("synthetic concurrent read")
            return real(user, asset)
        def sleep(_):
            self.assertEqual(self.budget.usage(), (0, 0))
        with patch.object(lib, "verified_audio", side_effect=read), patch.object(av.time, "sleep", side_effect=sleep):
            response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
            try:
                self.assertEqual(response.status_code, 206)
                self.assertEqual(len(calls), 2)
                self.assertEqual(b"".join(response.streaming_content), self.raw[:4])
            finally:
                response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_permanent_contention_bounded_429(self):
        with patch.object(lib, "verified_audio", side_effect=s.Busy("full")) as read, patch.object(av.time, "sleep") as pause:
            response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.content, b"")
        self.assertEqual(response["Retry-After"], "2")
        self.assertGreaterEqual(read.call_count, 1)
        self.assertLessEqual(read.call_count, 31)
        self.assertLessEqual(pause.call_count, 30)
        self.assertTrue(all(0 < call.args[0] <= 0.20 for call in pause.call_args_list))
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_no_retry_inside_transaction_or_without_range(self):
        with patch.object(lib, "verified_audio", side_effect=s.Busy("full")) as read:
            with transaction.atomic():
                response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
                self.assertEqual(response.status_code, 429)
            self.assertEqual(read.call_count, 1)
            response = self.client.get(self.url, secure=True)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(read.call_count, 2)
        self.assertEqual(self.budget.usage(), (0, 0))

    @override_settings(ROOT_URLCONF="apps.music_studio.tests.urls",
                       STORAGES={**settings.STORAGES, "staticfiles": {
                           "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
    def test_integrity_failure_not_retried(self):
        # The integrity template extends the real application shell and reverses
        # home and studio URLs. Use the existing complete application URLconf.
        with translation.override("en"):
            url = reverse("music_studio:audio_play", kwargs={"asset_id": self.row.pk})
            with patch.object(lib, "verified_audio", side_effect=s.IntegrityFailure("synthetic")) as read, \
                    patch.object(av.time, "sleep") as pause:
                response = self.client.get(url, secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.streaming)
        self.assertNotIn("Content-Range", response)
        self.assertNotIn("X-VORNEQ-Export-SHA256", response)
        self.assertTemplateUsed(response, "music_studio/integrity_error.html")
        self.assertEqual(read.call_count, 1)
        pause.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_range_queue_saturation_does_not_rebuild(self):
        gate = RangeAdmissionQueue(total=1, per_owner=1, wait=0)
        with gate.enter(self.owner.pk), patch.object(av, "range_queue", gate), \
                patch.object(lib, "verified_audio", side_effect=AssertionError("unexpected rebuild")) as read:
            response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.content, b"")
            self.assertEqual(response["Retry-After"], "2")
            read.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_foreign_owner_rejected_before_range_queue(self):
        self.client.force_login(get_user_model().objects.create_user("range-queue-other"))
        with patch.object(av.range_queue, "enter", side_effect=AssertionError("unexpected admission")) as admit:
            response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 404)
        admit.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))


class RangeQueueTests(SimpleTestCase):
    def test_fifo_per_owner_and_independent_owner(self):
        gate = RangeAdmissionQueue(wait=10)
        entered = []
        def read(index):
            with gate.enter(1):
                entered.append(index)
        with ThreadPoolExecutor(max_workers=2) as pool:
            with gate.enter(1):
                first = pool.submit(read, 1)
                with gate._condition:
                    self.assertTrue(gate._condition.wait_for(
                        lambda: len(gate._pending[1]) == 2, timeout=5))
                second = pool.submit(read, 2)
                with gate._condition:
                    self.assertTrue(gate._condition.wait_for(
                        lambda: len(gate._pending[1]) == 3, timeout=5))
                with gate.enter(2):
                    self.assertEqual(entered, [])
            first.result(timeout=5)
            second.result(timeout=5)
        self.assertEqual(entered, [1, 2])
        self.assertEqual(gate._total, 0)
        self.assertEqual(gate._pending, {})

    def test_global_and_per_owner_caps(self):
        gate = RangeAdmissionQueue(total=2, per_owner=1, wait=0)
        with gate.enter(1):
            with self.assertRaises(s.Busy), gate.enter(1):
                self.fail("per-owner limit bypassed")
            with gate.enter(2):
                with self.assertRaises(s.Busy), gate.enter(3):
                    self.fail("global limit bypassed")
        self.assertEqual(gate._total, 0)
        self.assertEqual(gate._pending, {})

    def test_timeout_and_exception_release(self):
        gate = RangeAdmissionQueue(total=2, per_owner=2, wait=0)
        with gate.enter(1):
            with self.assertRaises(s.Busy), gate.enter(1):
                self.fail("queued request did not time out")
            self.assertEqual(gate._total, 1)
        with self.assertRaises(RuntimeError), gate.enter(1):
            raise RuntimeError("synthetic response failure")
        with gate.enter(1):
            pass
        self.assertEqual(gate._total, 0)
        self.assertEqual(gate._pending, {})
