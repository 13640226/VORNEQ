# OPS-04C bounded production text pilot

Scope: opt-in, synchronous general-knowledge text pilot on the existing shared
prepaid ledger. No live grant is issued by this change. No migration or new
table. The normal chat policy, release gate, actor allowlist, Request Guard,
emergency stops, provider project limits and settlement are unchanged.

## Configuration contract (not an activation runbook)

When the environment variable `VORNEQ_AI_PRODUCTION_BOUNDED_PILOT` is absent,
legacy behavior is preserved. When present in Production it must be a strict
JSON object with exactly these fields:

- grant_id: unique uppercase owner-issued operation reference (12-100 characters).
- owner_auth: exact existing production owner authorization reference.
- sha: exact authorized and deployed lowercase 40-hex commit.
- actor_id: positive integer matching the only existing production allowlist ID.
- model: exact approved provider model.
- max_reserve_micro: positive integer maximum reservation (not an invoice cap).
- max_output_tokens: positive integer maximum output budget.
- payload_sha256: digest from production_pilot.payload_digest(instructions, payload)
  using the same actual knowledge instructions and full UTF-8 payload as the
  no-history synchronous BudgetedProvider path.
- expires_utc: UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format.

Empty, malformed, duplicate or unexpected fields fail closed. Grounded and
streaming requests and caller-supplied reservation IDs are rejected in pilot
mode. Do not configure this variable on an existing live service without
independent release and financial authorization.

## Atomicity and limits

The existing PostgreSQL account lock serializes scope, computed worst-case
reservation cap, idle-account check, and insertion. The receipt is the
existing BudgetReservation primary key derived deterministically from the
grant reference. No new UUID is accepted from a browser. The same grant
cannot be used twice even after FINALIZED, UNCERTAIN or released settlement,
or after a process restart. A failed transaction leaves no consumption.
Concurrent Production calls under the same grant cannot create a second
reservation, including different HTTP Request Guard UUIDs. The SDK's existing
zero automatic retries and single text dispatch remain in effect. There is
at most one accepted reservation and dispatch attempt, not a guarantee of
successful delivery; a crash before dispatch can consume the grant.

The idle-account check is atomic at reservation time, including existing
Staging reservations. It does not prevent subsequent independent Staging
traffic. This change does not add a global cross-environment traffic freeze.
A restored stale ledger, deletion of a receipt, changed grant reference or
mixed old/new deployments can invalidate the one-use guarantee. Do not
reuse a grant after restore, and ensure all Production processes use the same
verified code/configuration before independently authorizing a pilot.
Do not remove the pilot variable while Production Chat is enabled as that
would revert to unrestricted legacy admission; close the chat gate first
under independent authorization.

The ceiling bounds the Ledger's reservation calculation, not actual external
billing. Provider tariffs, spend controls and reporting delay remain separate.
Timeouts are not retried; uncertain reservations remain charged at their full
amount. The historical Request Guard and financial rows are not modified.

## Verification

Synthetic parser and mock-provider checks run on SQLite; real PostgreSQL
tests cover exact ceiling, scope, expiry, replay after settlement, concurrent
requests, idle-account checks and failure rollback. CI runs the existing
regression matrix and security audits. No provider or live database is used.
