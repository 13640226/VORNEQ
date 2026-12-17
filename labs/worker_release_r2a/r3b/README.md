# R3-B — native schema qualification candidate (LAB only)

This forward-only incremental SQL migration reuses the actual vdeploy
prototype in a fresh disposable PostgreSQL 18.7 cluster. No second barrier,
consumption schema, Django app, production migration, provider call or anchor
implementation. It does not replace GitHub governance or OPS02 signed anchor.

Apply 0001 then 0002 in order, before any authority evidence exists. Both
refuse nonempty or wrong-stage migration, and both require the explicit LAB
mode. Revision 2 fixes the stage to R3-B in the database, freezes stage/epoch/
service identity, removes broad pg_read_all_stats membership, and restricts
read-only receipt inspection to the designated reader. The legacy mutators
and old outcome body raise R3B_LEGACY_DISABLED in addition to revoked ACLs.

Scope: exact native authorization ID grammar, composite FK including epoch,
existing unique unresolved-operation barrier, restricted ACL (all runtime
mutation functions revoked), append-only event seals with a full-field
versioned per-operation linear hash, read-only gate status, and a nonempty
migration refusal. The event SQL format and UTF-8 bytes are PG18.7-specific;
a SHA-256 chain provides consistency evidence, not proof against an owner or
superuser rewriting history. Actual independent witness and restore protection
remain R3-E work. Migration test uses a CI-created isolated DB; its mode
marker and DB name are defense-in-depth, not proof of isolation on an
arbitrary cluster. Never execute against a hosted or persistent database.

The previous prototype remains byte-for-byte unchanged. The new CI workflow
bootstraps it inside a separate no-published-port internal network; wheels are
downloaded before running project code and installed offline. All runtime
roles, including a no-membership probe, must deny access to the old ingestion,
admission, transition and outcome functions. Privileged fixture inserts only
model historical synthetic events to exercise constraints and receipt sealing.
They do not represent authentic grants, durable external reservations, or an
operational admission. No real observer, new-ID retry or trigger route exists.

Revision 2 stores and constrains two separate digests: SHA-256 of exact
canonical bytes (governance format) and SHA-256 of domain-prefixed bytes
(native v1). The SQL validates bytes and owner actor string, not authenticated
provenance or canonical governance validation. Receipt seals additionally bind
the governance digest. `inspect_lab_receipt` verifies current stage, durability
and actual cluster system identifier, exact operation binding, ordered event
hashes and state continuity. It returns LAB_SCHEMA_RECEIPT_MATCH only for a
matching synthetic local chain; absence returns HOLD_UNKNOWN, mismatches hold.
It is not the R3-D unknown-COMMIT adjudicator, does not prove a witness reservation,
and cannot open a gate. CI tests both digest constraints, all readback binding
substitutions, restricted ACLs and observed PostgreSQL lock wait with bounded
timeout/no retained event. A system identifier is only one part of authority
identity; backup replay and independent external checkpoint are R3-E work.

**NOT IMPLEMENTED / NOT QUALIFIED:** trusted provenance bridge, atomic
witness-first integration with vdeploy, revocation synchronization and
deterministic race outcomes, external epoch/restore reconciliation, unknown
COMMIT protocol and complete integrated adversarial matrix. In this schema-only
stage, all runtime admission/transition operations are denied; R3-C and later
must not restore EXECUTE without reviewed new contracts. The original
preflight, hosted integrations, financial gates and Django configurations are
unchanged. No reverse DROP; no bypass. CI is candidate evidence only.

LIVE_RELEASE_HOLD=PRESERVED
LIVE_TRIGGER=DISABLED
PAID_PROVIDER_CALLS=FORBIDDEN
PRODUCTION_MIGRATION=FORBIDDEN
MERGE_AUTHORIZATION=NONE
DEPLOY_AUTHORIZATION=NONE
