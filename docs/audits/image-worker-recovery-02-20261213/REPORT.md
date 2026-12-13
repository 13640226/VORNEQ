# VORNEQ-IMAGE-WORKER-RECOVERY-02 — Scoped evidence checkpoint

Date: 2026-12-13 (UTC).
Baseline main: `42b3980adfcfdc2e969b4356ee81127891973349`.
Baseline tree: `867c2c38b606c891e797cfa192f4563042cbca64`.
Scope: documentation only; existing CI and Security Audit evidence. No product code, workflow, runtime configuration or live database changes.

## GitHub evidence

- [CI run 49040776723](https://github.com/13640226/VORNEQ/actions/runs/49040776723), attempt 1: SUCCESS.
- [CI run 49040776723, attempt 2](https://github.com/13640226/VORNEQ/actions/runs/49040776723/attempts/2): SUCCESS, 11 successful jobs and 1 skipped job. Worker Hosted Integration was explicitly rerun; other matrix results are not asserted to be fresh full-matrix executions.
- [Security Audit run 49040776747, attempt 2](https://github.com/13640226/VORNEQ/actions/runs/49040776747/attempts/2): SUCCESS. Dependency audit log contains three "No known vulnerabilities found" results, not a general guarantee of security.
- [Worker Hosted Integration attempt 2 job 150867841953](https://github.com/13640226/VORNEQ/actions/runs/49040776723/job/150867841953): success. Log confirms 14 tests OK, 118 tests OK, two actual disposable PostgreSQL restores (receipts and witness), HOSTED_INTEGRATION_CI_PASS, EXTERNAL_ANCHOR_CI_PASS, OPERATIONAL_ANCHOR_CI_PASS and GITHUB_ANCHOR_ADAPTER_CI_PASS, with LIVE_RELEASE_HOLD.
- [Security attempt 2 job 150867845918](https://github.com/13640226/VORNEQ/actions/runs/49040776747/job/150867845918): success.
- [Worker dependencies attempt 1 job 150846395082](https://github.com/13640226/VORNEQ/actions/runs/49040776723/job/150846395082): WORKER_DEPENDENCY_PARITY_PASS packages=42.
- R3D/R3E targeted job skipped by its branch condition on main. This is not a new successful execution.

### Attempt 1 regression log summary

Each of the nine matrix jobs reports 3,616 test executions. PostgreSQL jobs additionally report two successful tests each.

| Database | Python versions | Executions per job (including extra PostgreSQL tests) | Skipped per job |
|---|---|---:|---:|
| SQLite | 3.11, 3.12, 3.14 | 3616 | 230 |
| PostgreSQL 16 | 3.11, 3.12, 3.14 | 3618 | 26 |
| PostgreSQL 18.7 | 3.11, 3.12, 3.14 | 3618 | 19 |

Total executions 32,556; passed 31,731; skipped 825; failures/errors 0. These are execution counts, not unique test identities. Separate worker-specific and security checks are not added to these totals. Source: individual attempt-1 job logs from run 49040776723. Disposable PostgreSQL 18 logs report server_version_num=180007.

## Control-plane and readback boundary

Earlier read-only observation in this audit: staging and production web deployed SHA `ffe61131c3cfaab308f3b9cf3659c45325225ed4`, health endpoints reported HTTP 200 and schema ok. Image worker deployed record `f5006784e0728284e4acd4128548b3eda70a3528`; service suspended, zero instances reported by CLI. Auto Deploy off. These observations are not current process attestation or proof of startup compatibility. No live credentials or environment values included.

Source contract reviewed: [worker_preflight.py](https://github.com/13640226/VORNEQ/blob/42b3980adfcfdc2e969b4356ee81127891973349/apps/ai_core/image_generation/worker_preflight.py), [lease migration](https://github.com/13640226/VORNEQ/blob/42b3980adfcfdc2e969b4356ee81127891973349/apps/ai_core/migrations/0007_image_job_lease_recovery.py), [worker heartbeat](https://github.com/13640226/VORNEQ/blob/42b3980adfcfdc2e969b4356ee81127891973349/apps/ai_core/image_generation/worker_heartbeat.py).

## Open live controls (not verified)

- Runtime database identity and durability settings for application and ledger, using explicit read-only transactions and bounded timeouts.
- Applied migration graph, including ai_core 0007 and ai_ledger 0002, lease field types/nullability, validated constraints, valid lease index and absence of legacy RUNNING jobs.
- Independent Image versus Chat ledger accounts and staging eligibility.
- Actual deployed worker dependency versions, storage readiness, shared-cache heartbeat and effective worker gates.
- Safe start-command and release SHA configuration, and owner-authorized controlled idle startup. Do not mask worker failures with a fallback sleep.
- Existing direct environment-key inventory is not proof of effective configuration; do not infer missing values or enable processing.

GitHub hosted test databases are disposable and must not be used as evidence for Render live schema. No live SQL result was received in this stage. No risk acceptance, release authorization or worker activation is implied.

## Disposition

```text
EVIDENCE_CHECKPOINT = PASS_SCOPED
PREVIOUS_FULL_MATRIX = PASS
WORKER_HOSTED_RERUN = PASS
SECURITY_RERUN = PASS
FRESH_FULL_MATRIX_RERUN = NOT_ESTABLISHED
LIVE_SCHEMA = NOT_VERIFIED
LEASE_INTEGRITY = NOT_VERIFIED
FINANCIAL_INDEPENDENCE = NOT_VERIFIED
IDLE_STARTUP = HOLD
WORKER_DEPLOY_GO = NO
OPERATIONAL_QUALIFICATION = HOLD
LIVE_RELEASE_HOLD = PRESERVED
```

This document records evidence only. No commit to main, merge, deploy, resume, live migration, provider request or configuration change is authorized by it.
