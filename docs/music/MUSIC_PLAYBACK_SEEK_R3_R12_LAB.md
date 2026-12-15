# SEEK-01B-A-R3-R12 — offline Python bootstrap recovery

Parent d9b7a7d0db7dcadd7a880c999719ee712cfb7e17.
R11 Full Regression CI 49492865685: 11 success, 1 skip, 0 failure.
PG18.7/3.12: 4116 tests, 25 skips, 536.432s; two supplementary tests PASS.
R11 Browser LAB 49492865800: four failures, all in the native execution step.
Jobs 152363570433, 152363570886, 152363570993, 152363570998.
All image/wheel download, disposable PG provisioning, egress probes and cleanup
succeeded. All four stopped before Django/browser execution at python3 -m venv:
"ensurepip is not available". Browser playback and seeking remain NOT RUN.

R12 correction: install the existing hash-pinned binary wheel set in the
already approved CPython 3.12 image, in a network-none, nonroot container.
Mount installed dependencies read-only into the digest-pinned browser image;
create an isolated venv without pip and verify required imports originate
from /deps. Compile localization through the pinned Babel module rather
than cross-container entrypoint shebangs. This avoids installing operating
system packages in the runtime image. The full browser harness and assertions,
all image digests, lockfile, existing CI, sandbox and network controls are
unchanged. Cross-image CPython 3.12 wheel ABI compatibility must still be
verified by execution. No result claimed until actual four-job completion.

Only R12 test branch; R11 historical branch and PR #866 unchanged.
No merge/deploy/live migration or production changes.
LIVE_RELEASE_HOLD = PRESERVED.
