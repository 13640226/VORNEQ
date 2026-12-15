"""R3-R4 LAB: process-local temporary snapshot count and byte authority.

Not a fleet/global limit: every worker process has its own budget. No DB
transaction or DB connection is held for streaming. A lease is charged before
reconstruction and retained until the underlying snapshot actually closes.
"""
import os
from threading import Lock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .jobs import Busy
from .wav_intake import MAX_BYTES


def _integer(name, default, low, high):
    value = getattr(settings, name, default)
    if type(value) is not int or not low <= value <= high:
        raise ImproperlyConfigured(f"{name} invalid")
    return value


class SnapshotBudget:
    def __init__(self):
        self._lock = Lock()
        self._count = 0
        self._bytes = 0

    def usage(self):
        with self._lock:
            return self._count, self._bytes

    def reserve(self, size, count_limit, byte_limit):
        if type(size) is not int or not 45 <= size <= MAX_BYTES:
            raise ValueError("invalid snapshot size")
        with self._lock:
            if self._count >= count_limit or self._bytes + size > byte_limit:
                raise Busy("temporary snapshot budget exhausted")
            self._count += 1
            self._bytes += size
        return _Lease(self, size)


class _Lease:
    def __init__(self, budget, size):
        self._budget, self._size = budget, size
        self._closed = False

    def close(self):
        with self._budget._lock:
            if not self._closed:
                self._closed = True
                self._budget._count -= 1
                self._budget._bytes -= self._size


_budget = SnapshotBudget()


def reserve_snapshot(size):
    count = _integer("VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOTS", 4, 1, 64)
    capacity = _integer("VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOT_BYTES",
                        128 * 1024 * 1024, 45, 4 * 1024 * 1024 * 1024)
    enabled = getattr(settings, "VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED", False)
    if type(enabled) is not bool:
        raise ImproperlyConfigured("invalid lab host authority flag")
    if not enabled:
        return _budget.reserve(size, count, capacity)
    if (getattr(settings, "VORNEQ_ENV", None) != "development"
            or os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID")):
        raise ImproperlyConfigured("host authority prototype is LAB-only")
    from qualification.music_seek_r3_r7 import host_authority
    local = _budget.reserve(size, count, capacity)
    try:
        try:
            host = host_authority.acquire(
                getattr(settings, "VORNEQ_MUSIC_AUDIO_LAB_HOST_ROOT", ""),
                getattr(settings, "VORNEQ_MUSIC_AUDIO_LAB_HOST_SHA256", ""), size)
        except host_authority.HostBusy:
            raise Busy("shared host snapshot slots exhausted") from None
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            raise ImproperlyConfigured("invalid LAB host authority") from None
    except BaseException:
        local.close()
        raise
    try:
        return _CombinedLease(host, local)
    except BaseException:
        host.close()
        local.close()
        raise


class _CombinedLease:
    """Hold both charges until the existing BudgetedSnapshot closes its file."""
    def __init__(self, host, local):
        self._host, self._local = host, local
        self._lock = Lock()

    def close(self):
        with self._lock:
            self._host.close()
            self._local.close()


class BudgetedSnapshot:
    """File-compatible wrapper: Django FileResponse owns close, not the DB."""
    def __init__(self, stream, lease):
        self._stream, self._lease = stream, lease
        self._lock = Lock()

    def __getattr__(self, name):
        return getattr(self._stream, name)

    def close(self):
        with self._lock:
            try:
                self._stream.close()
            finally:
                # A failed close must not silently release a live snapshot charge.
                if self._stream.closed:
                    self._lease.close()
