"""FIX-05 negative control against the pre-fix _UserJobSlot (source SHA ffcd090).
A acquires (lease 1 s), outlives its lease; B acquires; A exits and deletes B's key;
C then acquires while B is still running -> two jobs run concurrently with limit 1."""
import json, time, types
import django, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.core.cache import cache
from apps.music_studio import services as s
user = types.SimpleNamespace(pk=424242)
cache.clear()
log = []
a = s._UserJobSlot(user, timeout=1); a.__enter__(); log.append("A acquired")
time.sleep(1.2)                                   # A's lease expires while A still works
b = s._UserJobSlot(user, timeout=60); b.__enter__(); log.append("B acquired (A still running)")
a.__exit__(None, None, None); log.append("A released (deletes key it no longer owns)")
try:
    c = s._UserJobSlot(user, timeout=60); c.__enter__(); log.append("C acquired while B still running")
    violated = True
except s.Busy:
    log.append("C refused"); violated = False
print(json.dumps({"source_sha": os.popen("git rev-parse HEAD").read().strip(), "cache": cache.__class__.__name__,
                  "steps": log, "concurrency_limit": 1, "limit_violated": violated}, indent=1))
