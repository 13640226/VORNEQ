"""Explicit-only Django/PostgreSQL + Playwright browser qualification harness.

Run only in a dedicated isolated synthetic environment, never in normal CI
discovery. External browser dependencies are not installed by this module.
"""
import hashlib
import importlib.metadata
import io
import os
import struct
from pathlib import Path
from urllib.parse import urlsplit

if os.environ.get("VORNEQ_SEEK_BROWSER_LAB") != "DISPOSABLE_SYNTHETIC_ONLY":
    raise RuntimeError("explicit isolated browser LAB opt-in required")
if urlsplit(os.environ.get("DATABASE_URL", "")).hostname != "postgres":
    raise RuntimeError("only disposable postgres service alias allowed")

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.http import HttpResponse
from django.test import LiveServerTestCase, override_settings
from django.urls import path

from apps.music_studio import audio_library as lib, audio_views, services as s

FLAGS = dict(VORNEQ_MUSIC_STUDIO_ENABLED=True,
             VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True,
             VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=True)


def page_view(request):
    return HttpResponse('<!doctype html><meta charset="utf-8"><audio id="audio" preload="metadata" muted></audio><button id="play">Play</button>')


urlpatterns = [
    path("lab-page/", page_view),
    path("lab-audio/<uuid:asset_id>/play/", audio_views.audio_play),
]


@override_settings(**FLAGS, ROOT_URLCONF=__name__, SECURE_SSL_REDIRECT=False,
                   SESSION_COOKIE_SECURE=False, ALLOWED_HOSTS=["localhost", "127.0.0.1", "testserver"])
class NativeBrowserLab(LiveServerTestCase):
    host = "127.0.0.1"

    def test_actual_media_seeking(self):
        from playwright.sync_api import sync_playwright
        with connection.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('server_version_num'), "
                        "current_setting('fsync'), current_setting('synchronous_commit')")
            db, version, fsync, commit = cur.fetchone()
        self.assertTrue(db.startswith("test_"))
        self.assertEqual((version, fsync, commit), ("180007", "on", "on"))
        self.assertEqual(importlib.metadata.version("playwright"), os.environ["SEEK_PLAYWRIGHT_VERSION"])
        engine = os.environ["SEEK_BROWSER_ENGINE"]
        self.assertIn(engine, ("chromium", "firefox"))
        binary = Path(os.environ["SEEK_BROWSER_BINARY"]).resolve(strict=True)
        with binary.open("rb") as file:
            self.assertEqual(hashlib.file_digest(file, "sha256").hexdigest(),
                             os.environ["SEEK_BROWSER_SHA256"].lower())
        owner = get_user_model().objects.create_user("seek-browser-owner")
        project = s.create_project(owner, "Synthetic browser qualification")
        n = 180 * 44100 * 4
        header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", n+36, b"WAVE", b"fmt ",
                             16, 1, 2, 44100, 176400, 4, 16, b"data", n)
        raw = header + bytes(n)
        row = lib.import_wav(owner, project.pk, io.BytesIO(raw), len(raw))
        del raw
        self.client.force_login(owner)
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME]
        origin = self.live_server_url
        self.assertEqual(urlsplit(origin).hostname, "127.0.0.1")
        media = origin + f"/lab-audio/{row.pk}/play/"
        responses, errors = [], []
        with sync_playwright() as pw:
            opts = {"executable_path": str(binary), "headless": True}
            if engine == "chromium":
                opts["chromium_sandbox"] = True
            browser = getattr(pw, engine).launch(**opts)
            try:
                ctx = browser.new_context()
                try:
                    ctx.add_cookies([{"name": cookie.key, "value": cookie.value,
                                      "url": origin}])
                    tab = ctx.new_page()
                    tab.set_default_timeout(30000)
                    tab.on("pageerror", lambda exc: errors.append(str(exc)))
                    tab.on("response", lambda r: responses.append(
                        (r.status, r.headers.get("content-range"), r.headers.get("content-length")))
                        if r.url == media else None)
                    tab.goto(origin + "/lab-page/")
                    tab.evaluate("""src => {
                        const a = document.querySelector('#audio');
                        a.src = src;
                        document.querySelector('#play').addEventListener('click', () => {
                            a.play().catch(e => { window.labError = String(e); });
                        });
                    }""", media)
                    tab.wait_for_function("document.querySelector('#audio').readyState >= 1")
                    self.assertAlmostEqual(tab.locator("#audio").evaluate("a => a.duration"), 180, places=1)
                    tab.click("#play")
                    for target in (145, 15, 175, 60):
                        tab.locator("#audio").evaluate("(a,t) => { a.currentTime=t; }", target)
                        tab.wait_for_function("""t => {
                            const a = document.querySelector('#audio');
                            return !a.seeking && !a.paused && a.currentTime > t + 0.1
                                && a.currentTime < t + 5 && !a.error;
                        }""", arg=target)
                    self.assertFalse(tab.evaluate("Boolean(window.labError)"))
                    self.assertEqual(errors, [])
                    tab.locator("#audio").evaluate("a => { a.pause(); a.removeAttribute('src'); a.load(); }")
                finally:
                    ctx.close()
            finally:
                browser.close()
        partial = [r for r in responses if r[0] == 206]
        self.assertTrue(partial, "no actual 206 response")
        for _, content_range, length in partial:
            unit, interval = content_range.split(" ")
            ends, total = interval.split("/")
            start, end = map(int, ends.split("-"))
            self.assertEqual(unit, "bytes")
            self.assertEqual(int(total), row.size)
            self.assertTrue(0 <= start <= end < row.size)
            self.assertEqual(int(length), end-start+1)
            self.assertLessEqual(int(length), audio_views.max_range_bytes())
        self.assertTrue(all(status in (200, 206) for status, _, _ in responses))
        print(f"SEEK_BROWSER_LAB engine={engine} responses={responses}", flush=True)
