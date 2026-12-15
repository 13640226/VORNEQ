"""R3-R4 LAB tests: actual response ownership and bounded snapshot admission."""
import io
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.test import SimpleTestCase, TransactionTestCase, Client, override_settings
from django.contrib.auth import get_user_model

from apps.music_studio import audio_library as lib, services as s, stream_budget as sb
from apps.music_studio.jobs import Busy
from apps.music_studio.tests.test_audio_library_03b import FLAGS, wav
from apps.music_studio.wav_intake import READ_BLOCK


class SnapshotBudgetUnitTests(SimpleTestCase):
    def test_count_bytes_and_idempotent_release(self):
        budget = sb.SnapshotBudget()
        first = budget.reserve(60, 2, 100)
        with self.assertRaises(Busy):
            budget.reserve(45, 2, 100)
        self.assertEqual(budget.usage(), (1, 60))
        first.close()
        first.close()
        self.assertEqual(budget.usage(), (0, 0))

    def test_atomic_concurrent_count_limit(self):
        budget = sb.SnapshotBudget()
        def reserve(_):
            try:
                return budget.reserve(52, 2, 104)
            except Busy:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            leases = list(pool.map(reserve, range(16)))
        admitted = [lease for lease in leases if lease is not None]
        try:
            self.assertEqual(len(admitted), 2)
            self.assertEqual(budget.usage(), (2, 104))
        finally:
            for lease in admitted:
                lease.close()
        self.assertEqual(budget.usage(), (0, 0))

    def test_file_close_failure_retains_charge(self):
        class Failing(io.BytesIO):
            fail = True
            def close(self):
                if self.fail:
                    raise OSError("synthetic close error")
                super().close()
        budget = sb.SnapshotBudget()
        raw = Failing(b"x" * 52)
        wrapped = sb.BudgetedSnapshot(raw, budget.reserve(52, 1, 52))
        with self.assertRaises(OSError):
            wrapped.close()
        self.assertEqual(budget.usage(), (1, 52))
        raw.fail = False
        wrapped.close()
        self.assertEqual(budget.usage(), (0, 0))


@override_settings(**FLAGS, ROOT_URLCONF="apps.music_studio.tests.test_audio_library_03b",
                   VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOTS=1,
                   VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOT_BYTES=4*READ_BLOCK)
class SnapshotResponseTests(TransactionTestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("snapshot-owner")
        self.other = get_user_model().objects.create_user("snapshot-other")
        project = s.create_project(self.owner, "Synthetic snapshot")
        self.raw = wav(READ_BLOCK*2)
        self.row = lib.import_wav(self.owner, project.pk, io.BytesIO(self.raw), len(self.raw))
        self.client.force_login(self.owner)
        self.url = f"/lab-audio/{self.row.pk}"
        self.budget = sb.SnapshotBudget()
        patcher = patch.object(sb, "_budget", self.budget)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_partial_response_holds_full_snapshot_until_close(self):
        response = self.client.get(self.url+"/play/", secure=True, HTTP_RANGE="bytes=44-65580")
        try:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(self.budget.usage(), (1, len(self.raw)))
            self.assertEqual(len(next(iter(response.streaming_content))), READ_BLOCK)
            blocked = self.client.get(self.url+"/download/", secure=True)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.content, b"")
            self.assertEqual(blocked["Retry-After"], "2")
        finally:
            response.close()
        self.assertEqual(self.budget.usage(), (0, 0))
        again = self.client.get(self.url+"/download/", secure=True)
        try:
            self.assertEqual(again.status_code, 200)
            self.assertEqual(self.budget.usage(), (1, len(self.raw)))
            self.assertEqual(b"".join(again.streaming_content), self.raw)
        finally:
            again.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_unconsumed_response_close_and_owner_boundary(self):
        response = self.client.get(self.url+"/play/", secure=True, HTTP_RANGE="bytes=0-43")
        try:
            self.assertEqual(response.status_code, 206)
            self.client.force_login(self.other)
            denied = self.client.get(self.url+"/play/", secure=True, HTTP_RANGE="bytes=0-43")
            self.assertEqual(denied.status_code, 404)
            self.assertEqual(self.budget.usage(), (1, len(self.raw)))
        finally:
            response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_rebuild_failure_releases_reservation(self):
        with patch.object(lib, "verified_audio", side_effect=Busy("synthetic read busy")):
            response = self.client.get(self.url+"/play/", secure=True, HTTP_RANGE="bytes=0-43")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.budget.usage(), (0, 0))

    @override_settings(VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOT_BYTES=52)
    def test_full_snapshot_byte_budget_denies_before_rebuild(self):
        with patch.object(lib, "verified_audio", side_effect=AssertionError("unexpected rebuild")) as rebuild:
            response = self.client.get(self.url+"/play/", secure=True, HTTP_RANGE="bytes=0-3")
        self.assertEqual(response.status_code, 429)
        rebuild.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))
