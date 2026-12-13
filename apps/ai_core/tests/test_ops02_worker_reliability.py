"""OPS-02 FIX-A regression: loop policy, bounded recovery and fail-closed exit."""
from contextlib import ExitStack
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import InterfaceError, OperationalError
from django.test import SimpleTestCase

COMMAND = "apps.ai_core.management.commands.run_image_jobs"


class WorkerReliabilityTests(SimpleTestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.enabled = stack.enter_context(patch(COMMAND + ".enabled", return_value=True))
        self.mock_gate = stack.enter_context(patch(COMMAND + ".worker_enabled", return_value=False))
        self.paid_gate = stack.enter_context(patch(COMMAND + ".paid_worker_enabled", return_value=False))
        self.process = stack.enter_context(patch(COMMAND + ".process_next_image_job", return_value=None))
        self.close_old = stack.enter_context(patch(COMMAND + ".close_old_connections"))
        self.close_all = stack.enter_context(patch(COMMAND + ".connections.close_all"))
        self.sleep = stack.enter_context(patch(COMMAND + ".time.sleep"))
        self.out, self.err = StringIO(), StringIO()

    def run_worker(self, *args):
        return call_command("run_image_jobs", *args, stdout=self.out, stderr=self.err)

    def test_one_shot_unchanged(self):
        self.process.return_value = "lab-job"
        self.run_worker()
        self.process.assert_called_once_with()
        self.close_old.assert_called_once_with()
        self.sleep.assert_not_called()
        self.assertIn("IMAGE_JOB_PROCESSED id=lab-job", self.out.getvalue())

    def test_one_shot_db_error_is_not_retried(self):
        self.process.side_effect = OperationalError("private diagnostic")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_DB_FAILURE_LIMIT"):
            self.run_worker()
        self.process.assert_called_once_with()
        self.close_all.assert_called_once_with()
        self.sleep.assert_not_called()
        self.assertNotIn("private diagnostic", self.err.getvalue())

    def test_consecutive_errors_bounded_and_backoff_capped(self):
        self.process.side_effect = InterfaceError("private diagnostic")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_DB_FAILURE_LIMIT"):
            self.run_worker("--loop", "--poll-seconds", "5",
                            "--max-consecutive-db-errors", "4", "--max-backoff-seconds", "8")
        self.assertEqual(self.process.call_count, 4)
        self.assertEqual(self.close_all.call_count, 4)
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list], [5, 8, 8])
        self.assertNotIn("private diagnostic", self.err.getvalue())

    def test_success_resets_failure_budget(self):
        self.process.side_effect = [OperationalError(), None, OperationalError(), OperationalError()]
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_DB_FAILURE_LIMIT"):
            self.run_worker("--loop", "--max-consecutive-db-errors", "2")
        self.assertEqual(self.process.call_count, 4)
        self.assertEqual([x.args[0] for x in self.sleep.call_args_list], [3, 3, 3])
        self.assertIn("IMAGE_WORKER_DB_RECOVERED", self.out.getvalue())

    def _stop_on_sleep(self, after=1):
        """Deliver SIGTERM on the n-th sleep so an idling loop drains (WP-01A)."""
        import signal
        calls = []

        def fake_sleep(seconds):
            calls.append(seconds)
            if len(calls) >= after:
                signal.raise_signal(signal.SIGTERM)
        self.sleep.side_effect = fake_sleep

    def test_gate_closed_in_loop_idles_instead_of_exiting(self):
        # WP-01A: a closed gate no longer kills the process (which previously
        # required "|| sleep infinity"); the loop stays alive, claims nothing
        # and reports IDLE.
        self.enabled.return_value = False
        self._stop_on_sleep()
        self.run_worker("--loop")
        self.process.assert_not_called()
        self.assertIn("IMAGE_WORKER_IDLE reason=GATE_CLOSED", self.out.getvalue())
        self.assertIn("IMAGE_WORKER_POLL_LOOP_STOPPED", self.out.getvalue())

    def test_gate_closed_one_shot_is_still_fatal(self):
        self.enabled.return_value = False
        with self.assertRaisesMessage(CommandError, "image generation gate is closed"):
            self.run_worker()
        self.process.assert_not_called()

    def test_gate_rechecked_after_db_error(self):
        self.enabled.side_effect = [True, False]
        self.process.side_effect = OperationalError()
        self._stop_on_sleep(after=2)
        self.run_worker("--loop")
        self.process.assert_called_once_with()
        self.close_all.assert_called_once_with()
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [3, 3])
        self.assertIn("IMAGE_WORKER_IDLE reason=GATE_CLOSED", self.out.getvalue())

    def test_unexpected_error_is_fatal_without_detail(self):
        self.process.side_effect = RuntimeError("private diagnostic")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_UNEXPECTED_FAILURE") as caught:
            self.run_worker("--loop")
        self.assertNotIn("private diagnostic", str(caught.exception))
        self.process.assert_called_once_with()
        self.sleep.assert_not_called()

    def test_failed_connection_cleanup_is_fatal(self):
        self.process.side_effect = OperationalError()
        self.close_all.side_effect = RuntimeError("private diagnostic")
        with self.assertRaisesMessage(CommandError, "IMAGE_WORKER_DB_CLOSE_FAILED"):
            self.run_worker("--loop")
        self.process.assert_called_once_with()
        self.sleep.assert_not_called()

    def test_invalid_options_fail_before_processing(self):
        for args in (("--poll-seconds", "nan"), ("--max-consecutive-db-errors", "0"),
                     ("--max-consecutive-db-errors", "11"),
                     ("--max-backoff-seconds", "nan"), ("--max-backoff-seconds", "301"),
                     ("--poll-seconds", "5", "--max-backoff-seconds", "4")):
            with self.subTest(args=args), self.assertRaises(CommandError):
                self.run_worker(*args)
        self.process.assert_not_called()
        self.close_old.assert_not_called()


class WorkerExitContractTests(SimpleTestCase):
    def test_shell_supervisor_observes_nonzero_exit(self):
        import os
        import shlex
        import shutil
        import subprocess
        import sys

        shell = shutil.which("bash")
        if os.name == "nt" or not shell:
            self.skipTest("POSIX shell exit contract is covered by Linux CI")
        # No Django setup, DB, network or provider call in the child:
        # execute the real command's argument parser and handle method with
        # only the external queue and policy boundaries mocked.
        code = """
from unittest.mock import patch
from django.db import OperationalError
from apps.ai_core.management.commands.run_image_jobs import Command
with patch('apps.ai_core.management.commands.run_image_jobs.enabled', return_value=True), patch('apps.ai_core.management.commands.run_image_jobs.close_old_connections'), patch('apps.ai_core.management.commands.run_image_jobs.connections.close_all'), patch('apps.ai_core.management.commands.run_image_jobs.process_next_image_job', side_effect=OperationalError('private diagnostic')):
    Command().run_from_argv(['manage.py', 'run_image_jobs', '--loop', '--max-consecutive-db-errors', '1', '--skip-checks'])
"""
        # Django must initialize its model registry before importing the command.
        code = "import django; django.setup()\n" + code
        command = shlex.join([sys.executable, "-c", code])
        child = subprocess.run([shell, "-c", "exec " + command], capture_output=True,
                               text=True, timeout=30, check=False)
        self.assertEqual(child.returncode, 1, child.stderr)
        self.assertIn("IMAGE_WORKER_DB_FAILURE_LIMIT", child.stderr)
        self.assertNotIn("private diagnostic", child.stderr)
        # Finite stand-in for the old infinite sleep proves that the shell
        # fallback suppresses the nonzero exit; never launch a real infinite sleep.
        masked = subprocess.run([shell, "-c", command + " || sleep 0"],
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(masked.returncode, 0)
