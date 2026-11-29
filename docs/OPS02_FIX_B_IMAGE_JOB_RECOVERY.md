# OPS-02 FIX-B — Image job lease/recovery protocol (candidate)

Baseline: main 2a537046bb7d3fc04771acad9fd30e4abcbe5e50.
Scope: image jobs only; keep existing admission, owner isolation, provider
allowlists, paid-call boundary and budget caps. No live execution authorization.

## Protocol
- Claim only fresh QUEUED rows (attempts=0, token=0, no financial/dispatch
  intent), under the existing PostgreSQL row lock. Assign a unique per-claim
  worker identity, increment token and attempts, set DB-clock timestamps.
- Every subsequent worker-owned DB mutation requires RUNNING + matching
  job ID, worker ID, token, and unexpired database-clock lease.
- Lease 180s; heartbeat 20s on a separate thread-local DB connection; renewal
  capped at 900s from claim. A failed heartbeat loses ownership locally.
- Each authorized poll first reaps at most 50 expired fenced rows in its
  provider mode; existing gate checks are not relaxed. Recovery is not a
  separate live scheduler. It runs after a healthy worker resumes polling.
- Expired mock jobs and paid jobs with provably no reservation/dispatch intent
  become FAILED. Paid jobs with any financial/dispatch intent become UNCERTAIN.
  Reaper increments the fencing token, clears prompt and lease, never requeues
  or calls the Ledger, Provider or Storage. Legacy RUNNING rows with token zero
  and no lease are excluded and require separately reviewed reconciliation.
- Reservation UUIDv4 and reserving state are recorded in the app DB BEFORE
  entering either Ledger reservation path. An acknowledged matching UUID is
  required to proceed. Lost commit ACK or mismatch is UNCERTAIN, not a refund.
- A dispatch intent is durably recorded before any image provider request.
  Lease, paid gate, actor and open reservation are rechecked after moderation
  immediately before the image request. The authorized_paid_call context and
  max_retries=0 remain unchanged.
- Storage evidence is recorded privately before settlement; only acknowledged
  finalized usage within the existing bound permits COMPLETED/publication.
  Release is restricted to the existing proven-unsent provider outcome.
- Short Ledger operations use the current app row lock to serialize with the
  reaper; no app lock spans provider or storage calls.

## Crash boundaries and limitations
No distributed transaction spans App DB, Ledger DB, external SDK and object
storage. Fencing is atomic for app DB writes, not for external side effects.
An already-dispatched or paused process can still have an ambiguous external
outcome. The reaper never assumes a negative outcome or releases a hold,
never resends, and never publishes an uncertain object. Storage orphans may
exist if a crash interrupts persistence; preserve for owner review. A late
Ledger commit remains correlated to the stored UUID. Do not reconcile or
release until the old process is proven quiescent and the actual ledger/account,
provider and storage evidence have been reviewed. Financial reconciliation
and the existing six Production uncertain reservations are outside this PR.

## Additive schema and transition HOLD
0007 adds nullable timestamps, DB-defaulted ownership/ledger fields, index and
constraints. Legacy inserts can use the database defaults; that is NOT a
claim that old consumers are compatible with fenced execution.

Before any hosted apply or enablement, require separate owner-authorized
release with exact SHA, fresh backups + restore verification, read-only
0006/Receipt/schema/gate/ledger evidence, migration exact-plan, and a tested
rollout manifest. Quiesce ALL old image consumers and old producers before
the migration/cutover; prove no active processes or paid dispatches; reconcile
legacy RUNNING jobs independently. Do not overlap old/unfenced and new
consumers. Apply only the approved schema migration, verify data preservation,
then deploy web and worker according to separate authorizations, with gates
closed until the compatible release is proven. Remove the Render
`|| sleep infinity` fallback only through separate owner-controlled action.
Reopen only a separately authorized mock/paid gate. No destructive rollback
or automatic downgrade to old consumers once fenced jobs exist. Rollback
requires drain, evidence review and a compatible forward repair.

## Reproducible tests
Use the repository's existing offline CI (SQLite, PostgreSQL 16/18, Python
3.11/3.12/3.14). Focused labels:
- apps.ai_core.tests.test_ops02_image_job_recovery
- apps.ai_core.tests.test_image_settlement_v1
- apps.ai_core.tests.test_image_paid_worker_v1
- apps.ai_core.tests.test_image_paid_worker_identity_v1
- apps.ai_core.tests.test_image_paid_provider_v1
- apps.ai_core.tests.test_image_prepaid_only
- apps.ai_core.tests.test_image_generation_v1
- apps.ai_core.tests.test_image_worker_identity_v1
- apps.ai_core.tests.test_v4_paid_provider_boundary
- apps.ai_core.tests.test_ops02_worker_reliability
- apps.ai_ledger.tests.test_ledger_image_worker_client (PostgreSQL only)

Crash tests inject process-death exceptions at the financial/provider/storage
boundaries with synthetic providers and Ledger doubles. PostgreSQL-only tests
exercise real claim concurrency, independent heartbeat, and duplicate
reservation rollback. They are not a full OS-kill, dual-database crash or
live-provider rehearsal; those remain OPS-02 RETEST scope. No approval to
deploy or apply a live migration is implied by a green CI.
