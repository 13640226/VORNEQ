"""R8 LAB: default-off integration of host authority into actual audio responses."""
import hashlib
import io
import os
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.music_studio import audio_library as lib, services as s, stream_budget as sb
from apps.music_studio.tests.test_audio_library_03b import FLAGS, wav
from qualification.music_seek_r3_r7 import host_authority as host
from qualification.music_seek_r3_r7.browser_preflight import check_environment, LAB_URL, LEDGER_URL


class LabAuthorityGateTests(SimpleTestCase):
    @override_settings(VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED=False)
    def test_default_off_uses_existing_process_budget(self):
        budget = sb.SnapshotBudget()
        with patch.object(sb, "_budget", budget), patch.object(
            host, "acquire", side_effect=AssertionError("unexpected host admission")
        ) as admit:
            lease = sb.reserve_snapshot(52)
            try:
                self.assertEqual(budget.usage(), (1, 52))
                admit.assert_not_called()
            finally:
                lease.close()
            self.assertEqual(budget.usage(), (0, 0))

    @override_settings(VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED=True,
                       VORNEQ_ENV="production")
    def test_production_gate_rejects_prototype(self):
        with self.assertRaises(ImproperlyConfigured):
            sb.reserve_snapshot(52)

    @override_settings(VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED="true")
    def test_invalid_flag_fails_closed(self):
        with self.assertRaises(ImproperlyConfigured):
            sb.reserve_snapshot(52)

    def test_browser_preflight_rejects_wrong_db_and_hosted_env(self):
        env = dict(VORNEQ_SEEK_BROWSER_LAB="DISPOSABLE_SYNTHETIC_ONLY",
                   VORNEQ_ENV="development", DATABASE_URL=LAB_URL,
                   VORNEQ_AI_LEDGER_DATABASE_URL=LEDGER_URL,
                   SEEK_LAB_PG_SYSTEM_ID="123", SEEK_BROWSER_ENGINE="chromium",
                   SEEK_BROWSER_SHA256="0"*64)
        check_environment(env)
        for key, value in (("DATABASE_URL", "postgres://other@postgres/live"),
                           ("VORNEQ_AI_LEDGER_DATABASE_URL", ""),
                           ("RENDER", "true"), ("DJANGO_SETTINGS_MODULE", "other.settings")):
            with self.subTest(key=key):
                with self.assertRaises(RuntimeError):
                    check_environment(dict(env, **{key: value}))


@skipUnless(sys.platform == "linux", "Linux same-host LAB only")
@override_settings(**FLAGS, ROOT_URLCONF="apps.music_studio.tests.test_audio_library_03b",
                   VORNEQ_ENV="development",
                   VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED=True,
                   VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOTS=4)
class HostResponseIntegrationTests(TransactionTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        os.chmod(self.root, 0o700)
        raw = host.canonical_manifest(1, 64)
        self.digest = hashlib.sha256(raw).hexdigest()
        manifest = self.root / "authority.conf"
        manifest.write_bytes(raw)
        manifest.chmod(0o400)
        fd = os.open(self.root / "slot-0", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(fd)
        scope = override_settings(VORNEQ_MUSIC_AUDIO_LAB_HOST_ROOT=str(self.root),
                                  VORNEQ_MUSIC_AUDIO_LAB_HOST_SHA256=self.digest)
        scope.enable()
        self.addCleanup(scope.disable)
        self.budget = sb.SnapshotBudget()
        patcher = patch.object(sb, "_budget", self.budget)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.owner = get_user_model().objects.create_user("host-response-owner")
        project = s.create_project(self.owner, "Host slot response LAB")
        raw = wav()
        self.row = lib.import_wav(self.owner, project.pk, io.BytesIO(raw), len(raw))
        self.client.force_login(self.owner)
        self.url = f"/lab-audio/{self.row.pk}/play/"

    def test_host_charge_retained_until_actual_response_close(self):
        response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
        try:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(self.budget.usage(), (1, 52))
            with self.assertRaises(host.HostBusy):
                host.acquire(str(self.root), self.digest, 52)
            self.assertEqual(next(iter(response.streaming_content)), wav()[:4])
        finally:
            response.close()
        self.assertEqual(self.budget.usage(), (0, 0))
        with host.acquire(str(self.root), self.digest, 52):
            pass

    def test_host_saturation_rejected_before_reconstruction(self):
        with host.acquire(str(self.root), self.digest, 52):
            with patch.object(lib, "verified_audio", side_effect=AssertionError("rebuilt")) as rebuild:
                response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.content, b"")
                rebuild.assert_not_called()
            self.assertEqual(self.budget.usage(), (0, 0))

    def test_reconstruction_failure_releases_both_charges(self):
        with patch.object(lib, "verified_audio", side_effect=s.Busy("synthetic busy")):
            response = self.client.get(self.url, secure=True, HTTP_RANGE="bytes=0-3")
            self.assertEqual(response.status_code, 429)
        self.assertEqual(self.budget.usage(), (0, 0))
        with host.acquire(str(self.root), self.digest, 52):
            pass
