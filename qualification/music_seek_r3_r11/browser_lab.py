"""R11 explicit browser qualification, both host authority configurations."""
import hashlib
import io
import socket
import struct
from urllib.parse import urlsplit
from django.conf import settings
from django.contrib.auth import get_user_model
from apps.music_studio import audio_library as lib, services as s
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


    def test_tcp_disconnect_releases_actual_snapshot(self):
        if os.environ.get("SEEK_FIX05_R1") != "1":
            self.skipTest("R1 explicit browser LAB only")
        owner = get_user_model().objects.create_user("fix05-r1-tcp-owner")
        project = s.create_project(owner, "Synthetic TCP disconnect")
        n = 4 * 1024 * 1024
        raw = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", n+36, b"WAVE",
                          b"fmt ", 16, 1, 2, 44100, 176400, 4, 16, b"data", n) + bytes(n)
        row = lib.import_wav(owner, project.pk, io.BytesIO(raw), len(raw))
        self.client.force_login(owner)
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME]
        origin = urlsplit(self.live_server_url)
        self.assertEqual(origin.hostname, "127.0.0.1")
        with socket.create_connection((origin.hostname, origin.port), timeout=10) as conn:
            conn.settimeout(10)
            request = (f"GET /lab-audio/{row.pk}/play/?pace=1 HTTP/1.1\r\n"
                       f"Host: {origin.netloc}\r\nCookie: {cookie.key}={cookie.value}\r\n"
                       "Range: bytes=0-2097151\r\nConnection: close\r\n\r\n")
            conn.sendall(request.encode("ascii"))
            received = bytearray()
            while b"\r\n\r\n" not in received or not received.split(b"\r\n\r\n", 1)[1]:
                part = conn.recv(4096)
                self.assertTrue(part, "connection closed before response body")
                received.extend(part)
                self.assertLess(len(received), 65536)
            self.assertIn(b" 206 ", received.split(b"\r\n", 1)[0])
            self.assertEqual(self.budget.usage(), (1, len(raw)))
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        deadline = time.monotonic() + 10
        while self.budget.usage() != (0, 0) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.budget.usage(), (0, 0))
        with host.acquire(str(self.root), self.digest, 52), host.acquire(str(self.root), self.digest, 52):
            pass
        print("SEEK_FIX05_R1_REAL_TCP_ABORT_CLEANUP_PASS", flush=True)
