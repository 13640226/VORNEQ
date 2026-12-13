"""Offline FIX-C tests. No hosted database, network or provider requests."""
import os
import signal
from contextlib import ExitStack
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from apps.ai_core.image_generation import worker_preflight as w

SHA = "a" * 40
CMD = "apps.ai_core.management.commands.run_image_jobs"


@override_settings(VORNEQ_ENV="staging", DEBUG=False,
                   VORNEQ_AI_IMAGE_WORKER_SERVICE_ID=w.SERVICE,
                   VORNEQ_AI_IMAGE_PROVIDER="mock",
                   VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=False)
class PreflightTests(SimpleTestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"RENDER_SERVICE_ID": w.SERVICE,
                                                    "RENDER_GIT_COMMIT": SHA}))
        self.dep = stack.enter_context(patch.object(w, "check_dependencies"))
        self.app = stack.enter_context(patch.object(w, "check_application"))
        self.ledger = stack.enter_context(patch.object(w, "check_ledger"))
        self.storage = stack.enter_context(patch.object(w, "durable_storage_ready", return_value=True))

    def test_identity_refused_before_any_database_check(self):
        for env in ({"RENDER_SERVICE_ID": "srv-dbm7dvc9v7es7393g70g"},
                    {"RENDER_SERVICE_ID": "srv-dadn07eq1p3s73eccau0"},
                    {"RENDER_GIT_COMMIT": "b"*40}):
            with self.subTest(env=env), patch.dict(os.environ, env):
                with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_IDENTITY_REFUSED"):
                    w.preflight(SHA)
        with self.assertRaises(CommandError):
            w.preflight("")
        self.dep.assert_not_called()
        self.app.assert_not_called()
        self.ledger.assert_not_called()

    @override_settings(VORNEQ_ENV="production")
    def test_production_worker_refused(self):
        with self.assertRaises(CommandError):
            w.preflight(SHA)
        self.app.assert_not_called()

    def test_schema_failure_blocks_start(self):
        self.app.side_effect = CommandError("IMAGE_WORKER_SCHEMA_PENDING")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_SCHEMA_PENDING"):
            w.preflight(SHA)
        self.storage.assert_not_called()
        self.ledger.assert_not_called()

    def test_mock_report_does_not_claim_actual_health_or_storage_access(self):
        result = w.preflight(SHA)
        self.assertEqual(result["schema"], "PASS")
        self.assertEqual(result["storage"], "CONFIG_ONLY")
        self.assertEqual(result["ledger"], "NOT_REQUIRED_MOCK")
        self.assertEqual(result["process_health"], "NOT_VERIFIED")
        self.assertEqual(result["old_process_quiescence"], "NOT_VERIFIED")
        self.ledger.assert_not_called()

    @override_settings(VORNEQ_AI_IMAGE_PROVIDER="openai")
    def test_paid_requires_independent_ledger(self):
        self.ledger.side_effect = CommandError("IMAGE_WORKER_LEDGER_ACCOUNT_HOLD")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_LEDGER_ACCOUNT_HOLD"):
            w.preflight(SHA)
        self.ledger.assert_called_once()

    def test_unexpected_error_is_redacted(self):
        self.dep.side_effect = RuntimeError("private connection details")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_PREFLIGHT_UNVERIFIED") as error:
            w.preflight(SHA)
        self.assertNotIn("private connection details", str(error.exception))

    def test_storage_config_failure(self):
        self.storage.return_value = False
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_STORAGE_CONFIG_REFUSED"):
            w.preflight(SHA)


class WorkerLoopTests(SimpleTestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.hosted = stack.enter_context(patch(CMD + ".hosted_loop", return_value=True))
        self.pre = stack.enter_context(patch(CMD + ".preflight"))
        self.release = stack.enter_context(patch(CMD + ".require_live_release"))
        self.hold = stack.enter_context(patch(CMD + ".release_hold_active", return_value=False))
        self.barrier = stack.enter_context(patch(CMD + ".cutover_barrier_clear", return_value=True))
        self.web = stack.enter_context(patch(CMD + ".enabled", return_value=True))
        self.mock = stack.enter_context(patch(CMD + ".worker_enabled", return_value=True))
        self.paid = stack.enter_context(patch(CMD + ".paid_worker_enabled", return_value=False))
        self.process = stack.enter_context(patch(CMD + ".process_next_image_job"))
        stack.enter_context(patch(CMD + ".close_old_connections"))
        stack.enter_context(patch.dict(os.environ, {"VORNEQ_IMAGE_WORKER_RELEASE_SHA": SHA}))
        self.out = StringIO()

    def run_loop(self):
        call_command("run_image_jobs", "--loop", stdout=self.out)

    def test_failed_preflight_never_claims(self):
        self.pre.side_effect = CommandError("IMAGE_WORKER_SCHEMA_PENDING")
        with self.assertRaises(CommandError):
            self.run_loop()
        self.pre.assert_called_once_with(SHA)
        self.process.assert_not_called()

    def _stop_on_wait(self):
        def stop(command, dedicated, stopping, seconds):
            signal.raise_signal(signal.SIGTERM)
        return patch(CMD + ".Command.wait", autospec=True, side_effect=stop)

    def test_release_hold_idles_loop_and_blocks_dedicated_one_shot(self):
        # WP-01A: the hosted loop stays alive and IDLE under the hold instead of exiting.
        self.hold.return_value = True
        with self._stop_on_wait():
            self.run_loop()
        self.assertIn("IMAGE_WORKER_IDLE reason=RELEASE_HOLD", self.out.getvalue())
        self.release.side_effect = w.require_live_release
        with patch.object(w.settings, "VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED", False, create=True), \
                patch(CMD + ".dedicated_service", return_value=True):
            with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_RELEASE_GOVERNANCE_HOLD"):
                call_command("run_image_jobs", stdout=self.out)
        self.process.assert_not_called()
        self.web.assert_not_called()

    def test_owner_switch_does_not_bypass_cutover_barrier(self):
        # Switch on, but a legacy RUNNING job exists: liveness yes, claiming no.
        self.barrier.return_value = False
        with self._stop_on_wait():
            self.run_loop()
        self.assertIn("IMAGE_WORKER_IDLE reason=CUTOVER_BARRIER", self.out.getvalue())
        self.process.assert_not_called()

    def test_owner_switch_does_not_bypass_preflight(self):
        self.pre.side_effect = CommandError("IMAGE_WORKER_IDENTITY_REFUSED")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_IDENTITY_REFUSED"):
            self.run_loop()
        self.process.assert_not_called()

    def test_owner_switch_lifts_release_hold(self):
        with patch.object(w.settings, "VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED", True, create=True):
            self.assertFalse(w.release_hold_active())
            w.require_live_release()
        with patch.object(w.settings, "VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED", "true", create=True):
            self.assertTrue(w.release_hold_active())  # only a real boolean True lifts it

    def test_web_gate_cannot_enable_hosted_loop(self):
        self.mock.return_value = False
        with self._stop_on_wait():
            self.run_loop()
        self.assertIn("IMAGE_WORKER_IDLE reason=GATE_CLOSED", self.out.getvalue())
        self.process.assert_not_called()
        self.web.assert_not_called()

    def test_signal_during_poll_stops_without_another_claim(self):
        def work():
            signal.raise_signal(signal.SIGTERM)
            return None
        self.process.side_effect = work
        original = signal.getsignal(signal.SIGTERM)
        self.run_loop()
        self.process.assert_called_once()
        self.assertEqual(signal.getsignal(signal.SIGTERM), original)
        self.assertIn("IMAGE_WORKER_POLL_RETURNED", self.out.getvalue())
        self.assertIn("IMAGE_WORKER_POLL_LOOP_STOPPED", self.out.getvalue())

    def test_empty_poll_is_observable(self):
        def work():
            signal.raise_signal(signal.SIGINT)
            return None
        self.process.side_effect = work
        self.run_loop()
        self.assertIn("IMAGE_WORKER_POLL_RETURNED", self.out.getvalue())
        self.assertNotIn("IMAGE_JOB_PROCESSED", self.out.getvalue())


    def test_dedicated_one_shot_cannot_bypass_preflight(self):
        with patch(CMD + ".dedicated_service", return_value=True):
            self.pre.side_effect = CommandError("IMAGE_WORKER_SCHEMA_PENDING")
            with self.assertRaises(CommandError):
                call_command("run_image_jobs", stdout=self.out)
        self.process.assert_not_called()


class WorkerDependencyTests(SimpleTestCase):
    def test_worker_lock_rejects_unpinned_unhashed_duplicate_and_direct_urls(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        good = "openai==3.49.0 --hash=sha256:" + "a" * 64
        with TemporaryDirectory() as temp:
            path = Path(temp, "worker.lock")
            path.write_text(good + "\n", encoding="utf-8")
            self.assertEqual(w.read_worker_lock(path)["openai"], ("3.49.0", "a" * 64))
            for bad in ("", "openai>=3.49.0", "openai==3.49.0",
                        "openai==3.49.0 --hash=sha256:bad",
                        "openai @ https://example.invalid/openai.whl",
                        good + "\n" + good, good + "\n--extra-index-url https://example.invalid"):
                with self.subTest(bad=bad):
                    path.write_text(bad + "\n", encoding="utf-8")
                    with self.assertRaises(ValueError):
                        w.read_worker_lock(path)

    def test_runtime_and_dependency_drift_are_rejected(self):
        from pathlib import Path
        from django.conf import settings
        pins = {name: pin[0] for name, pin in w.read_worker_lock(
            Path(settings.BASE_DIR, "requirements-worker.lock")).items()}
        self.assertIn("django", pins)
        self.assertIn("boto3", pins)
        self.assertIn("httpx2", pins)
        self.assertIn("openai", pins)
        with (patch.object(w.sys, "version_info", (3, 14, 3)),
              patch.object(w.django, "get_version", return_value="5.2.20"),
              patch.object(w, "version", side_effect=pins.__getitem__)):
            w.check_dependencies()
            pins["httpx2"] = "0.0.0"
            # Installed version differs from the repository's immutable pin.
            with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_DEPENDENCY_DRIFT"):
                w.check_dependencies()
        with patch.object(w.sys, "version_info", (3, 12, 10)):
            with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_RUNTIME_VERSION_MISMATCH"):
                w.check_dependencies()


    def test_old_django_runtime_is_rejected(self):
        # A vulnerable runtime must remain refused even if the Python version matches.
        with (patch.object(w.sys, "version_info", (3, 14, 3)),
              patch.object(w.django, "get_version", return_value="5.2.19")):
            with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_RUNTIME_VERSION_MISMATCH"):
                w.check_dependencies()


class WorkerProcessSignalTests(SimpleTestCase):
    def test_actual_posix_term_and_kill_contract(self):
        import subprocess
        import sys
        import tempfile
        import time
        from pathlib import Path

        if os.name != "posix":
            self.skipTest("POSIX process signals require Linux CI")
        # Child uses the actual command, with the queue/DB boundaries mocked.
        # Neither the child nor parent uses any operational provider.
        code = """
import sys, time, django
from pathlib import Path
from unittest.mock import patch
django.setup()
from apps.ai_core.management.commands.run_image_jobs import Command
def poll():
    print('SYNTHETIC_POLL_ENTERED', flush=True)
    Path(sys.argv[1]).write_text('entered')
    time.sleep(1.0)
    return None
m = 'apps.ai_core.management.commands.run_image_jobs.'
with patch(m+'hosted_loop', return_value=False), patch(m+'dedicated_service', return_value=False), patch(m+'enabled', return_value=True), patch(m+'close_old_connections'), patch(m+'process_next_image_job', side_effect=poll):
    Command().run_from_argv(['manage.py','run_image_jobs','--loop','--skip-checks'])
"""
        for sig, expected in ((signal.SIGTERM, 0), (signal.SIGKILL, -signal.SIGKILL)):
            with self.subTest(sig=sig), tempfile.TemporaryDirectory() as temp:
                ready = Path(temp, "ready")
                child = subprocess.Popen([sys.executable, "-u", "-c", code, str(ready)],
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 15
                    while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.02)
                    self.assertTrue(ready.exists(), "synthetic child did not enter poll")
                    child.send_signal(sig)
                    out, err = child.communicate(timeout=10)
                    self.assertEqual(child.returncode, expected, err)
                    self.assertEqual(out.count("SYNTHETIC_POLL_ENTERED"), 1)
                    if sig == signal.SIGTERM:
                        self.assertIn("IMAGE_WORKER_POLL_LOOP_STOPPED", out)
                    else:
                        self.assertNotIn("IMAGE_WORKER_POLL_LOOP_STOPPED", out)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.communicate(timeout=10)


from django.test import TransactionTestCase


class WorkerSchemaPostgresTests(TransactionTestCase):
    def test_real_readonly_schema_and_legacy_running_hold(self):
        from django.db import connection
        from django.contrib.auth import get_user_model
        from apps.ai_core.models import AIImageJob as J
        from apps.core.management.commands.audit_runtime import readonly

        if connection.vendor != "postgresql":
            self.skipTest("real PostgreSQL schema verification")
        with connection.cursor() as cur:
            cur.execute("SELECT current_setting('server_version_num')::integer / 10000")
            major = cur.fetchone()[0]
        # Use the existing disposable test-only read-only guard, never a hosted DB.
        with patch.object(w, "readonly", side_effect=lambda *a: readonly("default", None, True)):
            if major != 18:
                with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_POSTGRES_VERSION_MISMATCH"):
                    w.check_application()
                return
            w.check_application()
            owner = get_user_model().objects.create_user(username="ops02-legacy-worker")
            row = J.objects.create(owner=owner, prompt="synthetic", prompt_digest="0"*64,
                                   model_id="mock", provider="mock", status=J.STATUS_RUNNING)
            with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_LEGACY_RUNNING_HOLD"):
                w.check_application()
            row.refresh_from_db()
            self.assertEqual(row.status, J.STATUS_RUNNING)
            self.assertEqual(row.fencing_token, 0)
