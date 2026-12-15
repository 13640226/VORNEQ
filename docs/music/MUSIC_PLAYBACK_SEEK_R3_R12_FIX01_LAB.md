# SEEK-01B-A-R3-R12-FIX01 — CSP-compatible media polling

Parent 102dd97cb19264da8608792a7cdcf935f7a9ffe6.
Browser workflow 49500552382: 4/4 failed; all offline installs, dependency
imports, PG provisioning, network egress probes, DB/binary preflight and
cleanup passed. Firefox jobs 152389604915 and 152389605663 launched and
failed at Playwright wait_for_function: call to eval() blocked by CSP.
Chromium jobs 152389605394 and 152389605531 failed at launch:
Chromium sandboxing failed; No usable sandbox. No seeking PASS.

FIX01 replaces eval-based wait_for_function with bounded Python polling
of direct DOM media properties using locator.evaluate, retaining the same
metadata and four seek assertions and adding error state diagnostics,
browser version and HTTP evidence even on failure. Existing CSP is asserted
present. No unsafe-eval, bypass_csp, no-sandbox, elevated privileges or
changes to container security, images, lockfiles, runtime source or main CI.
Chromium remains blocked unless an independently approved environment
supports its enabled sandbox; this change does not claim to repair that
environment. The full four-job matrix remains fail-closed.

R12 historical branch unchanged; new isolated branch only.
No merge/deploy/live migration; PR #866 unchanged.
LIVE_RELEASE_HOLD = PRESERVED.
