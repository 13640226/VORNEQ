# AI-10-03B — Provider-bound dispatch / synthetic ledger lab

Status: OFFLINE ONLY. No actual provider call or production Ledger integration.
Base: e0996e290ab314b2b2b6f7bcc3a40c1c7f46bfb5 (PR #791).

## Audit and decision
Current BudgetAccount authorizes model_id only; BudgetReservation has no
provider, model, tariff or request hash. The existing authorization context
binds UUID and kind, not an exact request. BudgetedProvider serializes OpenAI
payloads for reservation. Changing these paths directly before a provider-aware
data contract and compatibility review risks misbilling existing OpenAI calls.

This slice is an isolated executable reference lab: canonical wire plan,
actor, UUIDv4 request ID, provider/model, purpose, tariff version and digest
are bound together. Synthetic token bounds and integer tariff units are not
commercial prices or tokenizer evidence. The journal stores hashes, not
prompts or responses. A single SQLite transaction reserves synthetic budget;
a separate atomic CAS consumes the receipt before decoding a supplied fixture.
A repeated ID or mismatched binding cannot dispatch. Known valid usage settles;
invalid/unknown usage retains the full amount. Crash after consume remains
DISPATCHED with full reserved amount and cannot replay across reopen.
No transport callback, network, SDK, credential, fallback or runtime factory.

The dedicated temporary SQLite lab is not a replacement ledger, nor a
production-ready anti-rollback mechanism. Trusted local callers own the file;
file replacement, restore/replay and cross-host security are outside this lab.
No production tables, migrations, runtime flags, catalog or settings change.

## Production integration design (not implemented)
1. Add provider/model/tariff approval identity and immutable request binding
   to the existing PostgreSQL ledger, with exact actor, environment, operation,
   request digest, reservation amount, tariff version and bounded token estimates.
   Keep the existing OpenAI path unchanged until compatibility tests pass.
2. Reserve under account row lock, persist exact tariff snapshot and binding
   in the same transaction, consume once in a durable dispatch transaction.
   Use DB-backed idempotency and restore-safe external anchor where required.
3. Before client construction verify active reservation, request bytes,
   runtime identity, policy, emergency stop, provider/model and authorization.
   Do not rely on a caller-supplied object or ContextVar alone.
4. Unknown or invalid usage -> full UNCERTAIN; release only with proof that no
   request was sent. Reconcile actual provider invoices separately. Never retry
   or select a different model automatically.
5. Verify provider-specific tokenizer and pricing, cache/reasoning/tool costs,
   region, DPA, retention, endpoint, timeout, response size and redirect policy.
   No verified commercial tariff or live approval exists in this PR.

## Claude streaming design (next independent slice)
Use a bounded offline event state machine first: message_start establishes
model and input usage; content_block_start/delta/stop require ordered indices
and text-only blocks; message_delta carries cumulative output usage and
stop_reason; message_stop terminates exactly once. Reject malformed, duplicate,
out-of-order, unsupported tool/cache/fallback or oversized events. No streaming
text is a settlement receipt. Only verified terminal usage may finalize;
disconnect, timeout, cancellation or incomplete usage stays UNCERTAIN.
Bind the entire stream to the same consumed reservation and prohibit replay.
This streaming state machine is NOT implemented by the present PR.

## Boundaries
No live migration, paid request, production database, Render change, deploy,
secret change or release-hold modification. Local fixture tests only.
Rollback: revert additive code.
