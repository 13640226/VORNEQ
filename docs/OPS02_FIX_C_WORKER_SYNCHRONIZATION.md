# OPS-02 FIX-C1 — Worker synchronization foundation

Baseline main: 48ef571545a1ae2eb1a63a73805382393ae3778a.
Observed staging Worker: srv-dc0gruuk1f9s739482p0, f5006784e0728284e4acd4128548b3eda70a3528 (183 commits behind).
Scope: code and synthetic tests only. Hosted apply, deployment, configuration,
gate changes, old-worker drain and paid operations are NOT authorized.

## Runtime contract

Hosted recurring image processing, and one-shot execution on the dedicated
Worker service, now require startup preflight. Existing one-shot Web smoke
contracts remain unchanged; production Worker remains hard-blocked.

- Exact staging environment, DEBUG=False, dedicated service ID and explicit
  release SHA (`VORNEQ_IMAGE_WORKER_RELEASE_SHA` equal to RENDER_GIT_COMMIT).
  This is an additional pin, not a substitute for existing image owner/paid
  gate checks or for deployment authorization.
- Python 3.14.3, Django 5.2.19, installed versions matching non-Babel entries
  in requirements-ci.lock, OpenAI 3.49.0. SDK extra dependency closure is NOT
  hash-locked or verified yet. Build script is not changed in this PR.
- Read-only transaction, correct database target, PostgreSQL major 18,
  consistent migration graph, 0007 recorded, lease column types, validated
  constraint names and valid lease index. No automatic migration or repair.
  This is a startup guard, not a complete schema definition/receipt audit.
- Reject legacy RUNNING jobs with no fencing. An empty legacy count does NOT
  establish that old consumer processes are quiescent.
- Require private Storage configuration; no storage I/O in preflight.
  If paid mode is configured, independently check the separate Staging image
  Ledger account, ledger schema and ledger emergency stop; no financial writes.
- Hosted recurring execution uses dedicated Worker gates, not the Web gate.
  Existing paid authorization, caps, mock precedence and emergency stop remain.
- SIGTERM/SIGINT stop further polling after the in-flight poll returns.
  Signals do not cancel the external operation or certify settlement. A
  signal concurrent with a claim can allow that in-flight poll to finish.
  Hosted wait/backoff is interruptible. Hard kill remains possible.
- Rate-limited IMAGE_WORKER_POLL_RETURNED (first returned poll, then 30s)
  also covers an empty queue. It means the poll returned, not that any job
  completed or that storage/provider worked. Long jobs need separate lease
  evidence; missing poll messages alone do not prove a dead process.
  IMAGE_WORKER_POLL_LOOP_STOPPED is not a reconciliation receipt.

Read-only command (for separately approved Worker shell only, not now):
```sh
DJANGO_SETTINGS_MODULE=config.settings_render python manage.py audit_image_worker --expected-sha <approved-40-hex>
```

Candidate Start Command, **do not apply**:
```sh
exec env PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=config.settings_render python manage.py run_image_jobs --loop --poll-seconds 5 --max-consecutive-db-errors 3 --max-backoff-seconds 60
```
Requires separate configuration of the Worker release pin. No sleep fallback.
Do not start before all cutover prerequisites are met.

## Dependency and governance follow-up — HOLD

Existing build_ai_staging.sh installs requirements-ai-staging.txt without a
complete transitive hash lock; CI's lock excludes OpenAI's dependency closure.
Prepare an independently reviewed Linux Python 3.14.3 Worker lock including
SDK closure, wheel hashes, offline installation, pip check and security audit.
Do not change Web builds or claim full runtime dependency parity from C1.

Existing deploy.yml/deploy_control.py explicitly cover only Web staging and
production; no Worker deployment hook or workflow is introduced here.
Design separate owner-only Worker release workflow in a subsequent PR:
- fixed target staging-image-worker and exact service ID; no Production option;
- exact main SHA, full CI + Security Audit + successful same-SHA Web staging
  evidence, branch/ruleset checks, one-use owner grant bound to service/SHA;
- independent migration 0007 receipt, backup/restore and schema evidence,
  fresh closed-gate drain/quiescence evidence, no unknown paid work;
- consume authorization before trigger; reject replay, drift, edited/revoked
  grants; validate actual deploy identity; no automatic retries;
- protect Worker-specific credentials; never reuse Web deploy hook or weaken
  existing Web governance; owner manually dispatches approved workflow;
- verify actual process, poll return, queue/lease and isolated mock E2E;
  preserve separate paid gate authorization.

The new workflow itself requires test coverage and review before any release.
Do not create a deployment record claiming success before verified runtime.
This PR does not authorize cutover and does not add a bypass.

## Cutover order (design only)
1. Confirm OPS-01 internal evidence, backups and isolated restore, financial
   reconciliation and actual old consumer identities. Freeze all image
   producers and consumers with separate owner approval.
2. Prove old process exit and no active/unknown dispatch; reconcile legacy
   RUNNING/uncertain rows individually. Never automatically release holds.
3. Apply only independently authorized 0007 using exact-plan guarded runner;
   verify schema/data and receipt. No runner or live migration in this PR.
4. Owner deploys Web and Worker using separate official grants with gates
   closed; same-SHA release proof is required by follow-owner image policy.
5. Verify dependency parity, actual process and poll evidence. Reopen only
   separately approved mock mode, perform controlled mock E2E, then review.
6. No paid activation without its independent release/ledger approvals.
   No rollback to unfenced consumer once fenced jobs exist.

## Tests and limitations
Run test_ops02_worker_synchronization, test_ops02_worker_reliability,
test_ops02_image_job_recovery, related image/ledger regressions in isolated CI.
POSIX child tests exercise actual termination/kill of the command with mocked
queue boundary; not a full OS-kill across both real databases and provider.
PostgreSQL 18 synthetic schema guard checks actual read-only DB metadata and
legacy RUNNING HOLD; local Windows skips POSIX/PG cases. Full isolated
OPS-02 RETEST, old/new cutover proof, operational health and full dependency
closure remain separate required stages.
