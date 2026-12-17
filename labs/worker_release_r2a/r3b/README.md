# R3-B — initial native schema qualification candidate (LAB only)

This forward-only incremental SQL migration reuses the actual vdeploy
prototype in a fresh disposable PostgreSQL 18.7 cluster. No second barrier,
consumption schema, Django app, production migration, provider call or anchor
implementation. It does not replace GitHub governance or OPS02 signed anchor.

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

**NOT IMPLEMENTED / NOT QUALIFIED:** trusted provenance bridge, atomic
witness-first integration with vdeploy, revocation synchronization and
deterministic race outcomes, external epoch/restore reconciliation, unknown
COMMIT protocol and complete integrated adversarial matrix. In this initial
slice, all runtime admission/transition operations are denied; R3-C and later
must not restore EXECUTE without reviewed new contracts. The original
preflight, hosted integrations, financial gates and Django configurations are
unchanged. No reverse DROP; no bypass. CI is candidate evidence only.

LIVE_RELEASE_HOLD=PRESERVED
LIVE_TRIGGER=DISABLED
PAID_PROVIDER_CALLS=FORBIDDEN
PRODUCTION_MIGRATION=FORBIDDEN
MERGE_AUTHORIZATION=NONE
DEPLOY_AUTHORIZATION=NONE
