# Migration Safety Hardening — integration candidate (HOLD)

Base: 0b9f725075dc071c29973032bb9b1aed6612e223.

Pending migration reverse guards: Memory 0001 refuses any consent or memory
record, including tombstones; AI Core 0007 refuses any of seven non-default
lease evidence fields. PostgreSQL table locks precede the checks. The change
has no forward data operation or schema state delta. Do not merge until the
owner verifies that both migrations remain unapplied in every target.

The read-only legacy rollback assessment is advisory and fail-closed on
missing schema/database errors. It reports blocker codes, never a release
authorization. Retain the additive schema when reverting application code.
Do not start a legacy runtime when new feature data exist or workers are
active/uncertain. Before any release, independently establish a service-wide
write barrier, drain workers, verify artifact and DB identity, ACL, fresh
backup and restore evidence, and separate shared-ledger approval. Do not
drop data, rewrite foreign keys, or disable constraints to make rollback
appear compatible. Recheck under the barrier; an empty result is not GO.

The earlier local synthetic HMAC/SQLite receipt and SQL lock rehearsals
are not hosted authorizations. Use the existing OPS-06 independent
authority design; no operational anchor, credentials, grant, live runner,
migration, or deploy is introduced. C02 hard stop and LIVE_RELEASE_HOLD
remain in force. Full regression and target migration status are required
before any merge authorization.
