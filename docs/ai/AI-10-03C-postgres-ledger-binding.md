# AI-10-03C — Provider-bound PostgreSQL Ledger foundation

Base: c91e86d09d2314414a54a27acb6ca90930c859ac (PR #792).
Status: real PostgreSQL schema and transactions, **fixture-only** runtime.
This is not a production release or permission to call Claude.

## Architecture and compatibility

The existing shared Ledger has a single approved model per BudgetAccount;
legacy reservations do not carry a provider, tariff version or exact request
hash. Adding provider receipts to that same balance would allow legacy
settlement/authorization paths to bypass the new contract. Therefore this
additive slice uses three new tables in the existing dedicated ai_ledger
database alias: ProviderTariff, ProviderBudgetAccount, ProviderBoundReservation.
Existing OpenAI and image accounts, service, authorization context and settings
are untouched. No shared or transferred allowance is implied. Future funding
requires explicit owner-approved provisioning and a reconciliation policy.

Provider/model-specific accounts select an immutable versioned tariff. Exact
actor, account, tariff ID/version, request UUIDv4, canonical request SHA-256,
provider/model, fixture purpose, environment, input/output token bounds,
integer micro-USD tariff snapshot and reservation amount are hash-bound.
No prompts, keys, response text or raw provider payload are persisted.
The input bound and rates in tests are **synthetic**, not approved prices or
validated tokenizer limits. No commercial tariff or account is provisioned
by migration. Account emergency stop defaults closed.

Account row locking serializes reserve, consume and settle; all transactions
are durable and require an outermost commit. Duplicate UUIDs fail with
transaction rollback; a consumed reservation is never reset. The account
allowance constraint covers held, finalized, uncertain and safety amounts.
Unknown/invalid usage is uncertain at full reserved value, and crashes after
consume retain the full amount. Settlement uses the stored tariff snapshot,
not a mutable active tariff; tariff rotation denies pending dispatch. Stop
blocks reservation and dispatch, but not settlement. No automatic release.

PostgreSQL triggers protect tariff rows and immutable receipt metadata, and
allow only forward receipt state changes. They are defense in depth against
accidental SQL/ORM changes, NOT a defense against a compromised DB superuser,
TRUNCATE, restored snapshots or tampered backups. Schema-only SQLite migration
compatibility does not grant the service access; actual service requires
disposable PostgreSQL test identity. No external anchor is implemented.

## Operational boundary

No production/staging execution of the new service is possible through its
supported entry points; it requires development, disposable CI test mode,
no hosted runtime, no explicit live ledger URL, disabled legacy ledger and
a PostgreSQL test_ database whose actual identity matches. No paid authorization,
SDK, HTTP route, real transport, live migration, Render or secret changes.
No arbitrary transport callback. LIVE_RELEASE_HOLD remains unchanged.

## Before activation (separate review)

- Approve migration rehearsal and backup/restore, production schema privileges
  and DB identity, durable external anti-rollback anchor as required.
- Add a trusted provider/model/actor/environment/release approval policy,
  provider-specific daily/request caps and an owner-reviewed funding policy.
- Verify commercial pricing/retention/DPA and tokenizer/usage bounds; explicitly
  support or reject cache, reasoning, tools and additional billable categories.
- Bind exact streaming/transport protocol to the durable consumed receipt;
  ensure no retry/fallback, timeout/disconnect retain uncertain funds.
- Integrate with real dispatch only after independent authorization; do not
  reuse the old ContextVar as a provider-specific grant.

Rollback before activation: revert additive code and review migration separately.
Never drop a populated ledger table as routine rollback.
