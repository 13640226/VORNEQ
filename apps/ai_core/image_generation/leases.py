"""Durable image-job lease ownership. No provider or Ledger calls in recovery."""
from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager
from datetime import timedelta

from django.db import connections, transaction
from django.db.models import F
from django.db.models.functions import Least, Now

from apps.ai_core.models import AIImageJob as J

# The provider has synchronous calls; heartbeat is independent of the poll loop.
LEASE_SECONDS = 180
HEARTBEAT_SECONDS = 20
MAX_JOB_SECONDS = 900
RECOVERY_BATCH = 50


class StaleImageLease(RuntimeError):
    """The worker no longer owns this job; never retry the claimed job."""


class ImageLease:
    def __init__(self, job_id, worker_id, token):
        self.job_id = job_id
        self.worker_id = worker_id
        self.token = token
        self._lost = threading.Event()

    @classmethod
    def claim(cls, job):
        """Caller holds the queue row lock inside the claim transaction."""
        lease = cls(job.pk, uuid.uuid4().hex, job.fencing_token + 1)
        updated = J.objects.filter(
            pk=job.pk, status=J.STATUS_QUEUED, attempts=0, fencing_token=0,
            reservation_id__isnull=True, dispatch_intent_at__isnull=True,
            ledger_state=J.LEDGER_NONE,
        ).update(
            status=J.STATUS_RUNNING, worker_id=lease.worker_id,
            fencing_token=lease.token, attempts=F("attempts") + 1,
            claimed_at=Now(), heartbeat_at=Now(), updated_at=Now(),
            lease_until=Now() + timedelta(seconds=LEASE_SECONDS),
        )
        if updated != 1:
            raise StaleImageLease("image claim lost")
        return lease

    def _active(self):
        if self._lost.is_set():
            raise StaleImageLease("image lease lost")
        return J.objects.filter(
            pk=self.job_id, status=J.STATUS_RUNNING, worker_id=self.worker_id,
            fencing_token=self.token, lease_until__gt=Now(),
        )

    def require_current(self):
        if not self._active().exists():
            raise StaleImageLease("image lease expired")

    def write(self, **fields):
        # PostgreSQL Now() is statement time. Recheck after acquiring the
        # row lock so waiting behind a lock cannot renew an expired lease.
        with self.lock_current():
            if self._active().update(updated_at=Now(), **fields) != 1:
                raise StaleImageLease("image lease expired")

    def finish(self, status, **fields):
        if status not in (J.STATUS_COMPLETED, J.STATUS_FAILED, J.STATUS_UNCERTAIN):
            raise ValueError("invalid image terminal state")
        self.write(status=status, lease_until=None, finished_at=Now(), prompt="", **fields)

    def heartbeat(self):
        self.write(
            heartbeat_at=Now(),
            lease_until=Least(Now() + timedelta(seconds=LEASE_SECONDS),
                              F("claimed_at") + timedelta(seconds=MAX_JOB_SECONDS)),
        )

    @contextmanager
    def keepalive(self):
        stop = threading.Event()

        def run():
            try:
                while not stop.wait(HEARTBEAT_SECONDS):
                    try:
                        self.heartbeat()
                    except Exception:
                        # Fail closed; do not renew after any ambiguous DB result.
                        self._lost.set()
                        return
            finally:
                try:
                    connections["default"].close()
                except Exception:
                    self._lost.set()

        thread = threading.Thread(target=run, daemon=True, name="image-lease-heartbeat")
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=1)

    @contextmanager
    def lock_current(self):
        """Serialize short Ledger operations against the application reaper.

        No distributed transaction: if the Ledger commits and app DB fails,
        recovery retains the durable intent and requires reconciliation.
        Never hold this lock across the provider/storage call.
        """
        with transaction.atomic():
            if self._active().select_for_update().first() is None:
                raise StaleImageLease("image lease expired")
            # SELECT FOR UPDATE may have waited; re-evaluate DB time after locking.
            self.require_current()
            yield


def recover_expired(*, provider=None):
    """Bounded, atomic, no retry and no financial writes.

    A legacy RUNNING row (token 0/no lease) is never reaped automatically.
    The old worker does not implement fencing and must be drained before use.
    """
    eligible = J.objects.filter(
        status=J.STATUS_RUNNING, fencing_token__gt=0,
        lease_until__lte=Now(),
    )
    if provider is not None:
        eligible = eligible.filter(provider=provider)
    count = 0
    with transaction.atomic():
        qs = eligible.order_by("lease_until", "pk")
        connection = connections["default"]
        if connection.features.has_select_for_update_skip_locked:
            qs = qs.select_for_update(skip_locked=True)
        elif connection.features.has_select_for_update:
            qs = qs.select_for_update()
        for job in list(qs[:RECOVERY_BATCH]):
            # All paid intents may have committed in the separate Ledger DB.
            # Never release, settle, resend or expose an object from a stale job.
            uncertain = job.provider != "mock" and (
                job.reservation_id is not None or job.dispatch_intent_at is not None
                or job.ledger_state != J.LEDGER_NONE
            )
            state = job.ledger_state
            if uncertain and state not in (J.LEDGER_FINALIZED, J.LEDGER_UNCERTAIN,
                                           J.LEDGER_RELEASED, J.LEDGER_REFUSED):
                state = J.LEDGER_UNACKNOWLEDGED
            count += eligible.filter(pk=job.pk, fencing_token=job.fencing_token).update(
                status=J.STATUS_UNCERTAIN if uncertain else J.STATUS_FAILED,
                ledger_state=state, lease_until=None, fencing_token=F("fencing_token") + 1,
                prompt="", error_code="worker_lease_expired", finished_at=Now(), updated_at=Now(),
            )
    return count
