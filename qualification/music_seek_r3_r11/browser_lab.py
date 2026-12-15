"""R11 explicit browser qualification, both host authority configurations."""
import hashlib
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from django.test import override_settings
from apps.music_studio import stream_budget as sb
from qualification.music_seek_r3_r5 import browser_lab as base
from qualification.music_seek_r3_r7 import host_authority as host


class IntegratedBrowserLab(base.NativeBrowserLab):
    def setUp(self):
        super().setUp()
        mode = os.environ["SEEK_HOST_MODE"]
        if mode not in ("off", "on"):
            raise RuntimeError("explicit host mode required")
        self.enabled = mode == "on"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        os.chmod(self.root, 0o700)
        raw = host.canonical_manifest(2, 64 * 1024 * 1024)
        self.digest = hashlib.sha256(raw).hexdigest()
        manifest = self.root / "authority.conf"
        manifest.write_bytes(raw)
        manifest.chmod(0o400)
        for i in range(2):
            fd = os.open(self.root / f"slot-{i}", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.close(fd)
        self.enterContext(override_settings(
            VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED=self.enabled,
            VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED=True,
            VORNEQ_MUSIC_AUDIO_LAB_HOST_ROOT=str(self.root),
            VORNEQ_MUSIC_AUDIO_LAB_HOST_SHA256=self.digest,
        ))
        self.budget = sb.SnapshotBudget()
        self.enterContext(patch.object(sb, "_budget", self.budget))

    def test_actual_media_seeking(self):
        with patch.object(host, "acquire", wraps=host.acquire) as admit:
            super().test_actual_media_seeking()
            if self.enabled:
                self.assertGreater(admit.call_count, 0)
            else:
                admit.assert_not_called()
        deadline = time.monotonic() + 10
        while self.budget.usage() != (0, 0) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertEqual(self.budget.usage(), (0, 0))
        with host.acquire(str(self.root), self.digest, 52), host.acquire(str(self.root), self.digest, 52):
            with self.assertRaises(host.HostBusy):
                host.acquire(str(self.root), self.digest, 52)
        print(f"SEEK_R11_BROWSER_MODE={os.environ['SEEK_HOST_MODE']} RESPONSE_CLEANUP_PASS", flush=True)
