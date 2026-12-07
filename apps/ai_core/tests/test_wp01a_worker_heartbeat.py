"""WP-01A: observable image Worker heartbeat and status command."""
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from apps.ai_core.image_generation import worker_heartbeat as hb


class HeartbeatTests(SimpleTestCase):
    def setUp(self):
        cache.delete(hb.KEY)
        self.addCleanup(cache.delete, hb.KEY)

    def test_missing_without_beat(self):
        self.assertEqual(hb.read()["status"], "MISSING")

    def test_fresh_then_stale(self):
        self.assertTrue(hb.beat("polling", now=1000.0))
        self.assertEqual(hb.read(now=1000.0 + hb.STALE_AFTER_SECONDS)["status"], "FRESH")
        self.assertEqual(hb.read(now=1001.0 + hb.STALE_AFTER_SECONDS)["status"], "STALE")

    def test_future_timestamp_is_not_fresh(self):
        hb.beat("polling", now=2000.0)
        self.assertEqual(hb.read(now=1000.0)["status"], "STALE")

    def test_records_state_reason_and_identity(self):
        with patch.dict("os.environ", {"RENDER_GIT_COMMIT": "a" * 40, "RENDER_SERVICE_ID": "srv-x"}):
            hb.beat("idle", reason="GATE_CLOSED", now=5.0)
        data = hb.read(now=6.0)
        self.assertEqual((data["state"], data["reason"], data["sha"], data["service"]),
                         ("idle", "GATE_CLOSED", "a" * 40, "srv-x"))

    def test_invalid_state_rejected(self):
        with self.assertRaises(ValueError):
            hb.beat("healthy")

    def test_cache_failure_never_raises(self):
        with patch.object(hb.cache, "set", side_effect=RuntimeError("down")):
            self.assertFalse(hb.beat("polling"))
        with patch.object(hb.cache, "get", side_effect=RuntimeError("down")):
            self.assertEqual(hb.read()["status"], "UNAVAILABLE")

    def test_status_command_exit_codes(self):
        out = StringIO()
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_HEARTBEAT_MISSING"):
            call_command("image_worker_status", stdout=out)
        hb.beat("polling")
        call_command("image_worker_status", stdout=out)
        self.assertIn('"status": "FRESH"', out.getvalue())
