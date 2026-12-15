# SEEK-01B-A-R3-R5 — dual CI closure and isolated harness

Parent 714ed0ea1d15df4a5ab0f5eb1cce91350792aedc (R3-R4).
LAB only. No PR #866 change, merge, deployment, migration or workflow change.
LIVE_RELEASE_HOLD = PRESERVED.

R3-R2 CI 49483575029: 11 success, 1 skip. PG18.7/3.12 4096 tests,
25 skips, 674.268s; 2 supplementary tests PASS. Native version markers
180007 appeared four times. R3-R4 PG18.7/3.12 4103 tests, 25 skips,
794.718s; 2 supplementary tests PASS. Full R3-R4 run still pending at
evidence capture. These are source-SHA-bound separate historical runs.

R5 includes a standalone Linux same-host advisory file-lock prototype with
actual subprocess saturation, process-kill recovery and permission/size
tests. Fixed-size slots conservatively bound count times slot size only
for cooperating workers on the same trusted local filesystem. No product
integration. No cross-host guarantee, rolling config agreement, fork safety
of live leases, physical disk or RSS benchmark, or cleanup proof for actual
HTTP sockets. Directory/files must be provisioned once in a trusted private
directory; never replace/unlink while workers run.

Browser module is explicit-only and not in normal discovery. Before running,
provision a disposable PostgreSQL 18.7 service named postgres and isolated
test environment, verify fsync and synchronous_commit, verify approved
Playwright version and complete browser distribution provenance/hashes,
keep sandbox enabled, block outbound connectivity at environment level,
and set VORNEQ_SEEK_BROWSER_LAB=DISPOSABLE_SYNTHETIC_ONLY,
SEEK_PLAYWRIGHT_VERSION, SEEK_BROWSER_ENGINE, SEEK_BROWSER_BINARY and
SEEK_BROWSER_SHA256 to independently verified values. Use
python manage.py test qualification.music_seek_r3_r5.browser_lab --verbosity 2
in that environment, once per engine. No credentials or real user assets.
Binary hash is a necessary but insufficient distribution integrity proof.
Module tests actual native audio endpoint with synthetic session and WAV,
metadata, four seek positions, progression, observed ranges and errors.
It does not prove socket-disconnect cleanup, 429 recovery, cross-worker
resource guarantees or Android/Edge hardware. No browser run claimed.
Existing secure CI is reused for subprocess tests; no new dependencies.
