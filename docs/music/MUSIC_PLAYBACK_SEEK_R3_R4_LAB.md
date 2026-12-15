# SEEK-01B-A-R3-R4 — streaming snapshot budget / browser harness contract

LAB only. Parent 281b140aa66a79215bfe40e6f4e9e0e587bd8337.
LIVE_RELEASE_HOLD = PRESERVED. No merge/deploy or workflow changes.

Prototype: independent per-process snapshot count (4) and bytes (128 MiB).
Reserve full owner-bound asset size before rebuild; transfer ownership to the
file wrapper until close; fail closed if close fails. Range invalidation remains
before rebuild; no database transaction held through HTTP response. Limits are
per-process, not per-user, fleet-wide, physical RSS or disk guarantees. Worker
count, real disconnects, ASGI/WSGI server behavior, process death, filesystem
headroom, temporary-file accounting and rolling deployment remain unqualified.
Snapshot size mismatch is rejected prior to emission; concurrent asset metadata
mutation and reservation-before-read must be reviewed separately. No production
resource limits or flags changed.

Secure browser harness gates (NOT RUN): existing CI has no pinned browser
runtime. Use a disposable PostgreSQL 18.7 and Django server, synthetic users and
180s PCM WAV only, internal network/loopback, no credentials or production
routes, browser package and browser binary hash pinned, no security sandbox
bypass, no public exposure. Record exact candidate SHA/tree, runtime versions,
all 200/206/416/429 statuses and exact ranges, seeks at 145/15/175/60 seconds
with playback progress, stale error, retry behavior, normal close and real
client disconnect, server side snapshot counters and I/O; compare Chromium and
Firefox separately. Android/Edge device verification remains independent.
Browser run must be explicitly authorized if existing workflow cannot provide
a verified runtime. Source/unit tests do not establish browser qualification.

Existing CI test/** push trigger is reused. All results pending.
