# MUSIC-PLAYBACK-SEEK-01B-A-R3-R2 — hosted LAB candidate

Parent: d1c75831f842298dc6f072954ae93ea047bb683c (PR #866).
Isolated test branch only; no merge or deployment. LIVE_RELEASE_HOLD = PRESERVED.

Prototype: preserve the old class/user keys and add one shared transaction-scoped
aggregate key per admitted reconstruction/job. Default aggregate capacity equals
the configured historical global job limit (4 by default); override is bounded
and validated. The separate class limits remain. SQLite uses the same group
acquisition and cleanup structure. This is a count budget, not evidence of
physical memory capacity, fairness, rolling-version compatibility, or stream
lifetime admission. A saturated shared pool may reject either class.

Native tests use independent Django connections, distinct pg_backend_pid values,
synthetic users, bounded worker waits, and release/join cleanup. They exercise
mixed-pool saturation/recovery, global class caps across owners, per-owner caps,
and durability settings. Reuse existing CI test/** push trigger and pinned
PostgreSQL 18.7 containers; no CI workflow/dependency changes. All results pending.

Out of scope / HOLD: actual browser runtime, repeated seek I/O, RSS/temp disk,
slow client/disconnect lifecycle, crash fencing verification, rolling deployment,
and final physical resource budget. The existing read slot ends before HTTP
response consumption and each valid range still reconstructs the whole asset.
Do not claim these resolved by a successful regression.
