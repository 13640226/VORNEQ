# SEEK-01B-A-R3-R12-FIX04 — native regression recovery and security policy review

Parent fd6eff84fe6cd3234bd60051586a681ead04f3f1.
FIX02 browser CI 49504417884 and FIX03 browser CI 49505190415 each:
Firefox OFF/ON PASS; Chromium OFF/ON FAIL at sandbox launch. FIX03
Ubuntu 24.04 runner probe returned Operation not permitted for
unprivileged user namespace creation, with AppArmor restriction=1,
Seccomp=2, NoNewPrivs=1 and CapEff=0. Neither AppArmor nor Seccomp
was individually isolated as the cause. No security relaxation applied.

FIX02 CI 49504417865: 2 success, 6 failure, 3 cancelled, 1 skip.
FIX03 CI 49505190588 incomplete at registration; failures observed.
FIX02 PG18.7/3.12 job 152402777651: 4122 tests, 25 skips, 1 error,
715.638s. FIX03 SQLite 3.11 job 152405427030: 4107 tests, 398 skips,
1 error. Both failures are test_integrity_failure_not_retried:
NoReverseMatch, reverse for 'home' not found while rendering the
integrity_error template after the deliberately injected IntegrityFailure.
The test-only URLconf lacked routes used by the base template.
The pre-existing complete test URLconf apps.music_studio.tests.urls
and staticfiles test storage are already used by the successful
test_seek_authentication_and_integrity_before_emission regression.

FIX04 changes only the failing test to use that complete URLconf,
reverse the named real audio_play route, and assert the 500 response
is non-streaming, lacks partial-content and export-digest headers,
renders the expected template, reads once, never sleeps/retries,
and releases the budget. No assertions removed. All six FIX02 tests
remain. Product code, resource limits, runtime flags and existing
main CI unchanged. Full regression and exact-SHA browser runs pending.

Security review sources (read-only):
https://playwright.dev/python/docs/docker
https://docs.docker.com/engine/security/seccomp/
https://chromium.googlesource.com/chromium/src/+/main/docs/security/apparmor-userns-restrictions.md

The vendor profile may permit namespace-related syscalls beyond the
Docker default. It is not automatically equivalent to the current
runtime's security policy; AppArmor could independently block use.
A future policy proposal must identify the exact Docker/Playwright
version and baseline, compare all allowed/denied syscalls and arguments,
pin the approved profile digest, preserve all other restrictions, and
validate inside a disposable synthetic runner with no secrets/external
network. Require explicit owner approval for any policy change. If no
approved sandbox-compatible environment is available, retain HOLD.
No profile provisioned, applied, or independently qualified by FIX04.
The unchanged four-job browser matrix is rerun to bind evidence to SHA.
No merge/deploy/live migration, no PR #866 change.
LIVE_RELEASE_HOLD = PRESERVED.
