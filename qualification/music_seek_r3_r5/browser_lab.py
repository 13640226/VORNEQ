"""Explicit-only Django/PostgreSQL + Playwright browser qualification harness.

Run only in a dedicated isolated synthetic environment, never in normal CI
discovery. External browser dependencies are not installed by this module.
"""
import hashlib
import importlib.metadata
import io
import os
import struct
import time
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
from apps.music_studio.wav_intake import READ_BLOCK

from apps.music_studio import audio_library as lib, audio_views, services as s

FLAGS = dict(VORNEQ_MUSIC_STUDIO_ENABLED=True,
             VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True,
             VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED=True)


def wait_media(tab, predicate, label, timeout=30):
    """Poll direct DOM properties, not Playwright's eval-based wait_for_function.

    Keep page CSP and browser sandbox intact; bound every individual read and
    the outer deadline. Fail on media error rather than masking it as timeout.
    """
    deadline = time.monotonic() + timeout
    state = None
    while time.monotonic() < deadline:
        remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
        state = tab.locator("#audio").evaluate(
            """a => ({ready: a.readyState, time: a.currentTime,
                       duration: Number.isFinite(a.duration) ? a.duration : null,
                       seeking: a.seeking, paused: a.paused,
                       network: a.networkState,
                       error: a.error ? a.error.code : null})""",
            timeout=remaining_ms)
        if state["error"] is not None:
            raise AssertionError(f"{label}: media error {state}")
        if predicate(state):
            print(f"SEEK_R12_FIX01_MEDIA {label}: {state}", flush=True)
            return state
        tab.wait_for_timeout(min(100, max(1, (deadline-time.monotonic()) * 1000)))
    raise AssertionError(f"{label}: media state deadline expired; last={state}")


def page_view(request):
    return HttpResponse('<!doctype html><meta charset="utf-8"><audio id="audio" preload="metadata" muted></audio><button id="play">Play</button>')


def lab_audio_view(request, asset_id):
    response = audio_views.audio_play(request, asset_id)
    if (os.environ.get("SEEK_FIX05_R1") == "1"
            and request.GET.get("pace") == "1"
            and response.streaming):
        # Server-side pacing, independent of Chromium CDP. Preserve the
        # original response's registered resource closers.
        original = response.streaming_content
        def paced():
            for block in original:
                for offset in range(0, len(block), READ_BLOCK):
                    time.sleep(0.10)
                    yield block[offset:offset+READ_BLOCK]
        response.streaming_content = paced()
    return response


urlpatterns = [
    path("lab-page/", page_view),
    path("lab-audio/<uuid:asset_id>/play/", lab_audio_view),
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
                    if engine == "chromium":
                        proof = ctx.new_page()
                        try:
                            proof.goto("chrome://sandbox", timeout=15000)
                            proof.get_by_text("You are adequately sandboxed.", exact=True).wait_for(timeout=10000)
                            rows = proof.locator("tr").evaluate_all(
                                "(rs) => rs.map(r => Array.from(r.querySelectorAll('td'), c => c.textContent.trim()))")
                            observed = {}
                            for sandbox_row in rows:
                                if len(sandbox_row) != 2:
                                    continue
                                self.assertNotIn(sandbox_row[0], observed, "duplicate sandbox status row")
                                observed[sandbox_row[0]] = sandbox_row[1]
                            modern = "Layer 1 Sandbox" in observed
                            legacy = "Namespace Sandbox" in observed
                            self.assertNotEqual(modern, legacy, "missing or ambiguous namespace schema")
                            if modern:
                                self.assertEqual(observed["Layer 1 Sandbox"], "Namespace")
                            else:
                                self.assertEqual(observed["Namespace Sandbox"], "Yes")
                            for label in ("PID namespaces", "Network namespaces", "Seccomp-BPF sandbox"):
                                self.assertEqual(observed.get(label), "Yes", f"missing sandbox proof: {label}")
                            print(f"SEEK_FIX06_CHROMIUM_SANDBOX_PASS {observed}", flush=True)
                        finally:
                            proof.close()
                    tab = ctx.new_page()
                    tab.set_default_timeout(30000)
                    tab.on("pageerror", lambda exc: errors.append(str(exc)))
                    tab.on("response", lambda r: responses.append(
                        (r.status, r.headers.get("content-range"), r.headers.get("content-length")))
                        if (urlsplit(r.url).netloc == urlsplit(origin).netloc
                            and urlsplit(r.url).path == urlsplit(media).path) else None)
                    page = tab.goto(origin + "/lab-page/")
                    self.assertIsNotNone(page)
                    self.assertEqual(page.status, 200)
                    print(f"SEEK_R12_FIX01_BROWSER_VERSION={browser.version}", flush=True)
                    self.assertTrue(page.headers.get("content-security-policy"), "CSP header missing")
                    tab.evaluate("""src => {
                        const a = document.querySelector('#audio');
                        a.src = src;
                        document.querySelector('#play').addEventListener('click', () => {
                            a.play().catch(e => { window.labError = String(e); });
                        });
                    }""", media)
                    metadata = wait_media(tab, lambda v: v["ready"] >= 1, "metadata")
                    self.assertIsNotNone(metadata["duration"])
                    self.assertAlmostEqual(metadata["duration"], 180, places=1)
                    tab.click("#play")
                    for target in (145, 15, 175, 60):
                        tab.locator("#audio").evaluate("(a,t) => { a.currentTime=t; }", target)
                        wait_media(tab, lambda v: not v["seeking"] and not v["paused"]
                                   and target + 0.1 < v["time"] < target + 5,
                                   f"seek-{target}")
                    if os.environ.get("SEEK_FIX05_R1") == "1":
                        audio = tab.locator("#audio")
                        audio.evaluate("a => a.pause()")
                        wait_media(tab, lambda v: v["paused"], "r1-pause")
                        audio.evaluate("a => { a.currentTime=90; }")
                        wait_media(tab, lambda v: v["paused"] and not v["seeking"]
                                   and abs(v["time"]-90) < 0.2, "r1-paused-seek")
                        tab.click("#play")
                        wait_media(tab, lambda v: not v["paused"] and not v["seeking"]
                                   and 90.1 < v["time"] < 95, "r1-resume")
                        media += "?pace=1"
                        audio.evaluate("(a,src) => { a.pause(); a.src=src; a.load(); }", media)
                        wait_media(tab, lambda v: v["ready"] >= 1, "r1-paced-metadata")
                        tab.click("#play")
                        for target in (175, 0, 130, 10):
                            audio.evaluate("(a,t) => { a.currentTime=t; }", target)
                            wait_media(tab, lambda v: not v["seeking"] and not v["paused"]
                                       and target+0.1 < v["time"] < target+5,
                                       f"r1-paced-seek-{target}", timeout=45)
                        print("SEEK_FIX05_R1_PACED_PLAYBACK_PASS", flush=True)
                    self.assertFalse(tab.evaluate("Boolean(window.labError)"))
                    self.assertEqual(errors, [])
                    tab.locator("#audio").evaluate("a => { a.pause(); a.removeAttribute('src'); a.load(); }")
                finally:
                    print(f"SEEK_R12_FIX01_HTTP responses={responses} page_errors={errors}", flush=True)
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
