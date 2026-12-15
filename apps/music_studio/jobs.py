"""MUSIC-STUDIO-02A FIX-05: bounded, crash-safe job admission for CPU/RAM-heavy work.

Why not a cache lease (the previous ``cache.add``/``cache.delete`` slot): a cache key
has no owner and expires independently of the work. A job that outlives its lease
deletes the successor's key on exit, and the limit is silently exceeded (reproduced
on LocMem and on Redis 7, see docs/music/evidence/FIX05).

Design (PostgreSQL, the hosted database): one transaction per job that holds
transaction-scoped advisory locks (``pg_try_advisory_xact_lock``):

* Ownership: only the session that took a lock holds it; nobody else can release it.
* Atomic release: the lock ends exactly with COMMIT/ROLLBACK of that transaction.
* No expiry, therefore no renewal and no "expired owner" state.
* Time limit + fencing: ``SET LOCAL idle_in_transaction_session_timeout`` and
  ``statement_timeout``. If the job exceeds the limit (or the process is paused),
  PostgreSQL terminates the session: the lock is released *and* the job's writes are
  rolled back in the same step, so a stale job can never commit a result.
* Crash / SIGKILL / connection loss: PostgreSQL releases the lock with the session.
* No dependency on Redis/cache availability (fail-closed: no DB, no job).

Limits: per user (``VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS``) and global per database
(``VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS``). Invalid configuration is rejected.

SQLite (local development and tests only): a process-local, non-blocking slot table.
It is correct within one process and does not enforce the time limit; it is never used
on Render (staging and production run on PostgreSQL).
"""
import hashlib
import threading
from contextlib import contextmanager

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import InterfaceError, OperationalError, connection, transaction


class Busy(Exception):
    """No free job slot (per user or global)."""


class JobAborted(Exception):
    """The job lost its database session (time limit exceeded, connection lost): nothing
    it did was committed."""


def _setting(name, default, *, low, high):
    value = getattr(settings, name, default)
    if type(value) is not int or not low <= value <= high:
        raise ImproperlyConfigured(f"{name} must be an int in [{low}, {high}]")
    return value


def per_user_slots():
    return _setting("VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS", 2, low=1, high=16)


def global_slots():
    return _setting("VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS", 4, low=1, high=256)


def timeout_seconds():
    return _setting("VORNEQ_MUSIC_STUDIO_JOB_TIMEOUT_SECONDS", 120, low=1, high=3600)


def lock_key(*parts):
    """Stable signed 64-bit advisory-lock key, namespaced to the music studio."""
    digest = hashlib.sha256(":".join(("vorneq", "music_studio", *map(str, parts))).encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def candidate_keys(user_pk):
    return ([lock_key("user", user_pk, i) for i in range(per_user_slots())],
            [lock_key("global", i) for i in range(global_slots())])


# SEEK-01B-A: verified audio reads (playback, range, download) use their own slot
# pool, so repeated seeking cannot exhaust the slots of compose/render jobs.
def read_per_user_slots():
    return _setting("VORNEQ_MUSIC_AUDIO_MAX_CONCURRENT_READS", 2, low=1, high=16)


def read_global_slots():
    return _setting("VORNEQ_MUSIC_AUDIO_MAX_GLOBAL_READS", 4, low=1, high=256)


def read_candidate_keys(user_pk):
    return ([lock_key("read-user", user_pk, i) for i in range(read_per_user_slots())],
            [lock_key("read-global", i) for i in range(read_global_slots())])


# R3-R2 LAB candidate: a common database-wide admission budget, in addition
# to independent class/user pools. Default preserves the configured historical
# global job budget. This is a count, not a physical RAM or streaming lease.
def aggregate_global_slots():
    return _setting("VORNEQ_MUSIC_STUDIO_MAX_AGGREGATE_JOBS", global_slots(), low=1, high=256)


def aggregate_keys():
    return [lock_key("aggregate-global", i) for i in range(aggregate_global_slots())]


# ---------------------------------------------------------------- PostgreSQL
def _pg_try(cursor, keys):
    for key in keys:
        cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [key])
        if cursor.fetchone()[0]:
            return key
    return None


@contextmanager
def _pg_slot(keys):
    limit = timeout_seconds()
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("SELECT set_config('idle_in_transaction_session_timeout', %s, true),"
                            " set_config('statement_timeout', %s, true)", [f"{limit}s", f"{limit}s"])
                if not all(_pg_try(cur, group) is not None for group in keys):
                    raise Busy("no free music studio job slot")
            yield
    except (OperationalError, InterfaceError) as exc:
        # Session terminated by PostgreSQL (time limit) or lost: the transaction - and with
        # it every write of this job - is gone. Drop the dead connection, fail closed.
        connection.close()
        raise JobAborted("music studio job aborted") from exc


# ---------------------------------------------------------------- SQLite (dev/test only)
_local_lock = threading.Lock()
_local_held = set()


@contextmanager
def _local_slot(keys):
    taken = []
    with _local_lock:
        for group in keys:
            free = next((k for k in group if k not in _local_held), None)
            if free is None:
                for k in taken:
                    _local_held.discard(k)
                raise Busy("no free music studio job slot")
            _local_held.add(free)
            taken.append(free)
    try:
        with transaction.atomic():
            yield
    finally:
        with _local_lock:
            for k in taken:
                _local_held.discard(k)


@contextmanager
def _slot(keys):
    vendor = connection.vendor
    if vendor == "postgresql":
        with _pg_slot(keys):
            yield
    elif vendor == "sqlite":
        with _local_slot(keys):
            yield
    else:
        raise ImproperlyConfigured(f"music studio job slots unsupported on {vendor}")


@contextmanager
def job_slot(user):
    """Run the block as one admitted job. Raises Busy if no slot is free."""
    per_user_slots(), global_slots(), timeout_seconds()     # invalid configuration fails closed
    with _slot((*candidate_keys(user.pk), aggregate_keys())):
        yield


@contextmanager
def read_slot(user):
    """Admit one verified audio read in the separate read pool. Raises Busy if full."""
    read_per_user_slots(), read_global_slots(), timeout_seconds()
    with _slot((*read_candidate_keys(user.pk), aggregate_keys())):
        yield
