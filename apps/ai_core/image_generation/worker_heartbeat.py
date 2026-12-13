"""Observable liveness for the image Worker (WP-01A).

The heartbeat is written to the shared cache (Redis on Render). It is an
observation, never an authorization: a FRESH heartbeat only means the polling
loop returned recently, not that jobs or ledger entries are settled.
"""
import os
import time

from django.core.cache import cache

KEY = "vorneq:image_worker:heartbeat:v1"
# A beat older than this many seconds is STALE (the loop beats at most every 30 s).
STALE_AFTER_SECONDS = 120
STATES = ("starting", "polling", "idle", "stopping")


def beat(state, *, reason="", last_job_id=None, now=None):
    """Record one heartbeat. Returns False if the cache is unavailable (never raises)."""
    if state not in STATES:
        raise ValueError("invalid heartbeat state")
    payload = {
        "ts": float(now if now is not None else time.time()),
        "state": state,
        "reason": str(reason)[:64],
        "sha": os.environ.get("RENDER_GIT_COMMIT", "")[:40],
        "service": os.environ.get("RENDER_SERVICE_ID", "")[:64],
        "last_job_id": str(last_job_id)[:64] if last_job_id else "",
    }
    try:
        cache.set(KEY, payload, timeout=STALE_AFTER_SECONDS * 10)
        return True
    except Exception:
        return False


def read(now=None):
    """Return the last heartbeat plus a derived status: FRESH, STALE, MISSING or UNAVAILABLE."""
    try:
        payload = cache.get(KEY)
    except Exception:
        return {"status": "UNAVAILABLE"}
    if not isinstance(payload, dict) or not isinstance(payload.get("ts"), (int, float)):
        return {"status": "MISSING"}
    age = (now if now is not None else time.time()) - payload["ts"]
    status = "FRESH" if 0 <= age <= STALE_AFTER_SECONDS else "STALE"
    return dict(payload, status=status, age_seconds=round(age, 1))
