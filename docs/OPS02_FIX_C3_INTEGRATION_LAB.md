# OPS-02 FIX-C3 Integration — disposable PostgreSQL 18 lab

Baseline main: 6389740126fa4b46e4e83353e945ff6803a7335b.
No runtime integration, Render change, hosted DDL, deploy trigger or gate change.

## Contract

- Independent synthetic supervisor and GitHub observer HMAC-SHA256 trust domains.
  Canonical, size-bounded envelopes bind audience, issuer, type, evidence, nonce,
  barrier epoch, owner grant, SHA, and observations. Compare MAC in constant time.
  The lab keys are test-only; an HMAC is not an attestation of real Render state.
- PostgreSQL 18 durable transactions on a fixed lab-only schema, with
  synchronous_commit=on, fsync and full_page_writes checked. Guard requires
  disposable Django test mode, development environment, exact test_vorneq
  database, postgres service alias, vorneq user, no Render identity.
- One barrier row is locked by every mutating operation; freeze permanently
  blocks admission of old processes. Existing registrations remain active
  until authenticated supervisor exit evidence is accepted. A zero queue
  count cannot override an active registration. The lab tests an actual
  harmless child process termination, not a Render process.
- Consume checks both observations under the same row lock, database time,
  exact epoch/old deployment/SHA/barrier, owner grant and independent CI
  snapshot. Receipt insert and transition to consumed commit atomically.
  Uniqueness prevents replay and competing grants. No automatic release,
  retry or trigger. UPDATE/DELETE/TRUNCATE of receipts are blocked by a
  trigger in the lab schema; the schema owner can still bypass it.
- Reopened database connections observe committed receipts. Transaction
  rollback before commit leaves no receipt and the barrier remains frozen.
  No claim of surviving storage loss, restored stale backup, administrator
  compromise, or a distributed external control-plane race.

## Operational HOLD

Trusted production-grade observer adapters, independently provisioned receipt
database and least-privilege roles, platform-enforced restart barrier,
complete process inventory (including legacy/uncooperative consumers),
actual GitHub revocation/drift revalidation immediately before a future
trigger, rollback/restore anti-replay, and independent receipt backup must
be designed and separately authorized. No real Render API or GitHub token is
read by these modules. No key is accepted from a hosted environment.

Existing LIVE RELEASE HOLD is unchanged. The only implemented admission
barrier is the synthetic PostgreSQL registry; it does not prevent an already
running or uncooperative real worker. The laboratory schema is created and
dropped by tests, not by Django migrations. Do not copy fixture credentials
or keys to any operational service.

Test command (inside existing isolated PostgreSQL 18 CI test environment):
`python manage.py test config.tests.test_worker_cutover_integration`.
SQLite and PostgreSQL 16 deliberately skip PostgreSQL 18 integration tests;
the attestation tests run on all supported Python versions.
