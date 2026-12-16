"""Worker command for a separately provisioned Render Background Worker.

The durable PostgreSQL queue is source of truth; Redis is only an optional
wake signal. Claim once; RUNNING/UNCERTAIN jobs must be reconciled manually.

WP-01A exit contract (no ``|| sleep infinity`` needed in the start command):
* closed gate / release hold in ``--loop`` mode -> stay alive, IDLE, heartbeat;
* failed startup preflight, DB failure limit, unexpected error -> non-zero exit,
  so Render shows the failure and restarts the process.
"""
import os
import signal
import threading
import time
from contextlib import contextmanager

from django.core.management.base import BaseCommand, CommandError
from django.db import InterfaceError, OperationalError, close_old_connections, connections

from apps.ai_core.image_generation.policy import enabled, paid_worker_enabled, worker_enabled
from apps.ai_core.image_generation import worker_heartbeat
from apps.ai_core.image_generation.service import process_next_image_job
from apps.ai_core.image_generation.worker_preflight import (
    cutover_barrier_clear, dedicated_service, hosted_loop, preflight, release_hold_active,
    require_live_release,
)


POLL_HEALTH_SECONDS = 30


@contextmanager
def drain_signal(enabled_loop):
    """Stop admitting new polls on SIGTERM/SIGINT; let current poll return."""
    stopping = threading.Event()
    previous = {}
    if enabled_loop and threading.current_thread() is threading.main_thread():
        try:
            for sig in (signal.SIGTERM, signal.SIGINT):
                previous[sig] = signal.signal(sig, lambda *_: stopping.set())
            yield stopping
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    else:
        yield stopping


class Command(BaseCommand):
    help = "Process image jobs. Default: one job, no recurring background work."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--poll-seconds", type=float, default=3.0)
        parser.add_argument("--max-consecutive-db-errors", type=int, default=3)
        parser.add_argument("--max-backoff-seconds", type=float, default=60.0)

    def handle(self, *args, **options):
        delay = options["poll_seconds"]
        max_errors = options["max_consecutive_db_errors"]
        max_backoff = options["max_backoff_seconds"]
        if not 1.0 <= delay <= 60.0:
            raise CommandError("invalid polling interval")
        if not 1 <= max_errors <= 10:
            raise CommandError("invalid database failure limit")
        if not delay <= max_backoff <= 300.0:
            raise CommandError("invalid database backoff limit")

        dedicated = dedicated_service() or bool(options["loop"] and hosted_loop())
        if dedicated:
            preflight(os.getenv("VORNEQ_IMAGE_WORKER_RELEASE_SHA", ""))
            self.stdout.write("IMAGE_WORKER_STARTUP_PREFLIGHT_PASS")
            if not options["loop"]:
                # One-shot commands never idle: a closed hold is still a refusal.
                require_live_release()
        worker_heartbeat.beat("starting")
        with drain_signal(options["loop"]) as stopping:
            self.run_polls(options, delay, max_errors, max_backoff, dedicated, stopping)

    @staticmethod
    def idle_reason(dedicated):
        """Why this poll must not claim a job, or None when claiming is allowed."""
        if dedicated and release_hold_active():
            return "RELEASE_HOLD"
        if dedicated and not cutover_barrier_clear():
            return "CUTOVER_BARRIER"
        allowed = (worker_enabled() or paid_worker_enabled()) if dedicated else (
            enabled() or worker_enabled() or paid_worker_enabled())
        if not allowed:
            return "GATE_CLOSED"
        if dedicated and paid_worker_enabled():
            from apps.ai_core.image_generation.qualification_scope import COMMENT_KEY
            if not os.getenv(COMMENT_KEY):
                return "QUALIFICATION_SCOPE_REQUIRED"
        return None

    def wait(self, dedicated, stopping, seconds):
        if dedicated:
            stopping.wait(seconds)
        else:
            time.sleep(seconds)

    def run_polls(self, options, delay, max_errors, max_backoff, dedicated, stopping):
        failures = 0
        last_health = None
        last_state = None
        last_job = None
        while not stopping.is_set():
            try:
                # A long-lived worker does not have Django's HTTP request lifecycle.
                close_old_connections()
                reason = self.idle_reason(dedicated)
                if reason and not options["loop"]:
                    raise CommandError("image generation gate is closed"
                                       if reason == "GATE_CLOSED" else
                                       "IMAGE_WORKER_RELEASE_GOVERNANCE_HOLD")
                if stopping.is_set():
                    break
                job_id = None if reason else process_next_image_job()
            except (OperationalError, InterfaceError):
                failures += 1
                # This is outside the job's transaction. Discard broken sessions.
                # Never requeue a claimed job or retry a provider call here.
                try:
                    connections.close_all()
                except Exception:
                    raise CommandError("IMAGE_WORKER_DB_CLOSE_FAILED") from None
                if not options["loop"] or failures >= max_errors:
                    raise CommandError("IMAGE_WORKER_DB_FAILURE_LIMIT") from None
                backoff = min(max_backoff, delay * 2 ** (failures - 1))
                self.stderr.write(
                    "IMAGE_WORKER_DB_RETRY consecutive={} backoff_seconds={:g}".format(
                        failures, backoff
                    )
                )
                if stopping.is_set():
                    break
                self.wait(dedicated, stopping, backoff)
                continue
            except CommandError:
                raise
            except Exception:
                # Unexpected errors are not recoverable by the polling loop.
                # Do not log exception text or arguments (may contain credentials).
                raise CommandError("IMAGE_WORKER_UNEXPECTED_FAILURE") from None

            if failures:
                self.stdout.write("IMAGE_WORKER_DB_RECOVERED")
                failures = 0
            if job_id:
                last_job = job_id
                self.stdout.write("IMAGE_JOB_PROCESSED id={}".format(job_id))
            if not options["loop"]:
                break
            state = "idle" if reason else "polling"
            now = time.monotonic()
            if (state, reason) != last_state or last_health is None or now - last_health >= POLL_HEALTH_SECONDS:
                self.stdout.write("IMAGE_WORKER_IDLE reason={}".format(reason) if reason
                                  else "IMAGE_WORKER_POLL_RETURNED")
                self.stdout.flush()
                worker_heartbeat.beat(state, reason=reason or "", last_job_id=last_job)
                last_health, last_state = now, (state, reason)
            if stopping.is_set():
                break
            self.wait(dedicated, stopping, delay)
        if stopping.is_set():
            worker_heartbeat.beat("stopping", last_job_id=last_job)
            # This is process-loop evidence, NOT proof all jobs/ledger are settled.
            self.stdout.write("IMAGE_WORKER_POLL_LOOP_STOPPED")

