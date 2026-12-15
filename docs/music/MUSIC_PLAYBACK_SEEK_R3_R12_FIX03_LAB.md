# SEEK-01B-A-R3-R12-FIX03 — sandbox compatibility and native evidence

Parent 669c894be20fa29558cc1ada91cbf71c0b713046.
FIX02 browser CI 49504417884: Firefox 144.0.2 both modes PASS, Chromium
both modes FAIL at launch (No usable sandbox). Firefox jobs 152402776878,
152402776947 verified all four seek targets, 14 HTTP 206 responses combined,
no page/media errors, and response cleanup. Admission recovered after two
verified_read retries (OFF), three snapshot retries (ON). This does not
prove behavior under sustained saturation. FIX02 full CI 49504417865 is
still running at registration.

FIX02 Chromium job 152402776300 runner log identifies Ubuntu 26.04.1 LTS
runner image 20261129.15.1. FIX03 pins the supported ubuntu-24.04 hosted
runner label as a controlled comparison (not an immutable VM image or
a guarantee of success). A diagnostic-only step logs host and container
policy, non-root identity, capabilities, no-new-privileges, seccomp and
the outcome of a disposable unprivileged user namespace probe. No host
configuration is changed; probe denial is recorded, not overridden.
The original native browser matrix must still execute with Chromium sandbox
enabled and unchanged assertions, default Docker seccomp/AppArmor,
internal network, capabilities dropped and no-new-privileges.

Official references:
https://playwright.dev/python/docs/docker
https://docs.github.com/en/actions/reference/runners/github-hosted-runners
https://chromium.googlesource.com/chromium/src/+/main/docs/security/apparmor-userns-restrictions.md

Playwright documents a Docker seccomp profile permitting namespace-related
syscalls for sandboxed Chromium. Adopting a different security profile
would be a separate security decision requiring review and explicit owner
approval; it is not applied here. No host policy changes, no privileged
mode, no disable-sandbox or relaxed CSP. A denied probe or failed launch
is not a product test PASS. Product code and main CI unchanged. No merge,
deployment, live migration, PR #866 change, or paid external request.
LIVE_RELEASE_HOLD = PRESERVED.
