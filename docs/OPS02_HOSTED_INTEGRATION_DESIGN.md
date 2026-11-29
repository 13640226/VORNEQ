# OPS-02 Hosted Integration — read-only audit and isolated design

Baseline main: d1b457b365e0a87fc667c11f4859c3d4f8ba328e.
Date: 2026-11-29 UTC. No operational writes, credentials, migration or deploy.

## Read-only observations

Render workspace tea-da71asm1egvs73f1fec0:
- Worker srv-dc0gruuk1f9s739482p0: live deployment metadata
  dep-dc19p8ijnfac7385gq70, SHA f5006784e0728284e4acd4128548b3eda70a3528.
  Auto deploy off, configured instance count 1, not suspended. Start command
  uses `run_image_jobs --loop --poll-seconds 5 || sleep infinity` and build
  uses scripts/build_ai_staging.sh. Neither confirms the worker process is
  alive or stopped. Eight OOM/server_available pairs on Nov 22 in returned
  event page (512 MiB limit). No claim that these are all events.
- Web Staging srv-dbm7dvc9v7es7393g70g and Production
  srv-dadn07eq1p3s73eccau0: live deployment metadata SHA
  9f2ab8a14b00fe7138fa5815b10e87cfe75ba655. Auto deploy off both.
- Receipt candidate Copy 3: dpg-dc27cpijnfac7393cdtg-a, PostgreSQL 18,
  configured original database vorneq_staging_db_9i8v_r51y, external IP
  allowlist empty. Read-only SQL connector rejected access. Logical receipt
  database vorneq_migration_receipts, actual ACLs, schema, role flags, and
  independent backup status remain NOT VERIFIED. Do not infer absence from
  metadata. Do not open networking or modify existing grants.
- Render list-deploys/events and service configuration are not authenticated
  complete OS process inventory, database session identity or restart fencing.

## Hosted design / explicit dependencies

1. Obtain separately authorized, fresh read-only internal SQL observation
   of both logical DBs and roles (current/session user, server identity,
   pg_database ACL, pg_roles, memberships, inherited CONNECT/TEMP/CREATE,
   schema/function/table ACL, backups). Verify isolation against every DB
   in that cluster. An inherited PUBLIC grant cannot be removed by a
   targeted role REVOKE. If least privilege requires changing legacy access,
   keep LOGIN disabled and obtain separate owner decision; do not broaden
   existing credentials. Existing 0006 witness roles are not reused.
2. Dedicated NOLOGIN owner and NOINHERIT writer/reader with no administrative
   privileges or memberships. Writer executes only pinned-search-path
   SECURITY DEFINER reservation function; reader only SELECTs the receipt.
   No table DML/DDL, TEMP, cross-database CONNECT, PUBLIC function execution.
   Separate least-privilege credentials and audit provenance per store.
3. Separate authenticated control plane and supervisor observations must
   prove complete inventory including uncooperative legacy consumers and
   actual platform-enforced prevention of restarts; supervisor must not
   merely sign caller assertions. Bind workspace, service, old deployment,
   old SHA, target SHA, exact Staging Web SHA, epoch, barrier ID, fresh
   timestamp, schema/restore receipts, closed gates, no active/unknown
   work, exact receipt resource, ACL verification and independent witness.
   Candidate freshness 60 seconds. Refuse missing evidence. Suspension
   metadata, process log silence, configured count, and zero jobs alone
   cannot establish proof. If Render cannot supply an enforceable barrier
   independent of legacy processes, LIVE RELEASE HOLD stays permanent.
4. Witness must be in an independent failure/restore domain, not another
   schema/database in the same backup unit. Pin resource and cluster
   identity, independent authorization/access and retention. Use one-way
   durable singleton consumption at the witness BEFORE writing receipt.
   Two separate commits are not a distributed atomic transaction: if
   witness commit or subsequent receipt write is uncertain, burn/hold
   the slot and never retry or automatically release. Reconcile only by
   separately reviewed procedure. On primary restore, query witness first;
   missing, conflicting, stale or already consumed witness means HOLD.
   Backing up both stores and rolling both back can defeat anti-replay;
   independent non-rollback checkpoint/append-only external witness and
   audited recovery are mandatory for live. Never assume a backup is safe
   merely because it restores.
5. The existing hard startup hold and read-only workflow remain unchanged.
   No trigger or activation path. Migration 0007 and actual Worker drain,
   build command correction, OOM investigation and gate reopen are separate
   future owner actions.

## Isolated rehearsal

scripts/worker_hosted_policy.py is pure fail-closed candidate validation:
it never treats Render metadata as process proof and cannot grant a live
release. Tests use synthetic observations only.

scripts/worker_hosted_receipt_lab.py is a deliberately non-operational
two-cluster test. Uses fixed disposable service aliases receipts/witness,
fixed lab database names/credentials, independent PostgreSQL 18 system
identifiers and explicit lab guard. No real endpoint, credential or
network API input. Setup creates roles only in disposable clusters; never
run its SQL on hosted databases. Two actual role logins exercise the
restricted writer/reader contract and cross-database denial. The lab owner
is privileged and can alter the schema; this is not tamper-proof against
database administrators. The witness is permanently consumed before the
primary. Concurrent grants race for the same slot. A real pg_dump of the
pre-consumption schema is restored only to the primary; witness remains
untouched and rejects old and new authorizations. The test is not a
production disaster-recovery or independent witness provisioning procedure.

## Official CI coverage

The additive `worker-hosted-integration (3.14)` job in `.github/workflows/ci.yml`
runs on the existing PR/main triggers. It uses the same pinned Python 3.14.3
and PostgreSQL 18.7 image digests as the CI matrix, downloads binary wheels
with the existing requirements-ci.lock hashes, and installs offline.
The project runs as UID 1001 with all capabilities dropped, no Docker socket,
read-only source/wheel mounts and an internal network reaching only the two
disposable clusters. It checks actual SQL readiness, independently initialized
cluster identities, ACLs, atomic singleton witness reservation, a witness
container restart with unchanged cluster identity, a checksummed pre-consumption
pg_dump, transactional pg_restore of the primary alone and replay refusal.
Every phase must exit successfully; cleanup runs even on failure. No secrets,
service credentials, deploy permissions or live endpoints are used.

This new CI job does not change repository rulesets or existing deployment
authorization requirements; separately making it a branch-protection required
context would need a repository settings decision. The existing CI workflow
conclusion includes it. No operational readiness is implied by passing the job.

No external IP allowlist changes, no live LOGIN, DDL, deploy, paid request,
or migration. Hosted operational readiness remains HOLD.
