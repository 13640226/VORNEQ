# SEEK-01B-A-R3-R11 — secure hosted browser candidate

Parent 2f6ecc077a708b09e6e8a97388c12c54aa16e149 (R8).
R8 CI 49489933316 complete: 11 success, 1 skip, 0 failure.
PG18.7/3.12 4116 tests, 25 skips, 726.593s; two supplemental tests pass.
Separate branch test/music-seek-01b-a-r3-r11 only.
LIVE_RELEASE_HOLD = PRESERVED.

An additive, branch-restricted push-only workflow (existing ci.yml untouched)
provisions four isolated matrix jobs: Chromium/Firefox x host authority off/on.
Uses standard GitHub hosted Ubuntu, digest-pinned existing PG18.7 and Python
3.12 images, and the historical Playwright 1.57.0 Python image (not latest).
Manifest-list digest from Microsoft Artifact Registry:
https://mcr.microsoft.com/en-us/artifact/mar/playwright/python/tag/v1.57.0
Wheel SHA-256 from official PyPI release files:
https://pypi.org/project/playwright/1.57.0/
https://pypi.org/project/pyee/13.0.0/
https://pypi.org/project/greenlet/3.2.4/
https://pypi.org/project/typing-extensions/4.15.0/
Pinning is integrity, not a claim of independent signature or vulnerability
qualification. Docker must actually pull by digest and validate layers.
Browser binary hash is measured from that immutable image, not a separately
published expected binary digest. No runtime browser download.

Network phase downloads hash-pinned binary wheels only, no project code.
Execution is internal Docker network only, no host port, no credentials,
nonroot uid, caps dropped, no-new-privileges, default seccomp and Chromium
sandbox enabled. Do not retry with --no-sandbox, privileged mode or weakened
container security. Runtime may fail closed if kernel policy blocks sandbox.
The disposable DB system ID comes from provisioning, before Django startup.
Full browser matrix and release of snapshot budgets are required; actual
wire-disconnect fault injection, fleet-wide admission, physical production
resource pressure, UI slider interaction and Android/Edge remain separate.

R11 adds no production feature/flag changes, no merge/deploy/migration live.
Results pending actual execution.
