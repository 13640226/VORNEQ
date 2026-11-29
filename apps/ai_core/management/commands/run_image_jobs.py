"""Worker command for a separately provisioned Render Background Worker.

The durable PostgreSQL queue is source of truth; Redis is only an optional
wake signal. Claim once; RUNNING/UNCERTAIN jobs must be reconciled manually.
"""
import os
import signal
import threading
import time
from contextlib import contextmanager

from django.core.management.base import BaseCommand, CommandError
from django.db import InterfaceError, OperationalError, close_old_connections, connections

from apps.ai_core.image_generation.policy import enabled, paid_worker_enabled, worker_enabled
from apps.ai_core.image_generation.service import process_next_image_job
from apps.ai_core.image_generation.worker_preflight import (
    dedicated_service, hosted_loop, preflight, require_live_release,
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
            require_live_release()
        with drain_signal(options["loop"]) as stopping:
            self.run_polls(options, delay, max_errors, max_backoff, dedicated, stopping)

    def run_polls(self, options, delay, max_errors, max_backoff, dedicated, stopping):
        failures = 0
        last_health = None
        while not stopping.is_set():
            try:
                # A long-lived worker does not have Django's HTTP request lifecycle.
                close_old_connections()
                allowed = (worker_enabled() or paid_worker_enabled()) if dedicated else (
                    enabled() or worker_enabled() or paid_worker_enabled())
                if not allowed:
                    raise CommandError("image generation gate is closed")
                if stopping.is_set():
                    break
                job_id = process_next_image_job()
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
                if dedicated:
                    stopping.wait(backoff)
                else:
                    time.sleep(backoff)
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
                self.stdout.write("IMAGE_JOB_PROCESSED id={}".format(job_id))
            if not options["loop"]:
                break
            now = time.monotonic()
            if last_health is None or now - last_health >= POLL_HEALTH_SECONDS:
                self.stdout.write("IMAGE_WORKER_POLL_RETURNED")
                self.stdout.flush()
                last_health = now
            if stopping.is_set():
                break
            if dedicated:
                stopping.wait(delay)
            else:
                time.sleep(delay)
        if stopping.is_set():
            # This is process-loop evidence, NOT proof all jobs/ledger are settled.
            self.stdout.write("IMAGE_WORKER_POLL_LOOP_STOPPED")
