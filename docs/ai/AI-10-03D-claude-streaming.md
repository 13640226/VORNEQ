# AI-10-03D — Claude Streaming and secure fixture transport

Base: 4f262a6e2095358e744ec63445aba30a66ffbb79 (PR #793).
Status: bounded offline SSE and durable PostgreSQL dispatch integration only.
No real transport, live provider, production authorization or user-facing stream.

Protocol reference (reviewed 2026-11-30):
https://platform.claude.com/docs/en/build-with-claude/streaming
https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback

The exact canonical request contains stream=true, unlike the existing JSON
response path. Both are hash-bound by the PostgreSQL reservation; a stream
cannot consume a non-stream receipt (or vice versa). The legacy SQLite lab
still rejects stream requests. Existing non-stream request serialization and
OpenAI paths are unchanged. No schema or migration change.

The fixture byte transport uses a finite tuple of bounded chunks, with
synthetic elapsed milliseconds and explicit complete/timeout/cancelled/
disconnect outcomes. No socket, SDK, credentials, retry, fallback, callback,
external iterator or network request. Idle and total timeout limits are
fixture-only, not measured network timeouts. Split UTF-8/CRLF and SSE framing
are parsed incrementally with total byte, event, text, block and chunk limits.

The supported subset is ordered text blocks and cumulative usage, a single
message_start, one or more message_delta events, then a terminal message_stop.
Reject unexpected types, duplicate JSON keys, malformed/out-of-order frames,
unsupported billable categories (including server tools, fallback and nonzero
cache), model mismatch, output truncation, and missing/contradictory terminal
usage. Partial text is not returned. Successful fixture dispatch consumes the
durable receipt before parsing and returns only after committed settlement.
Error/cancellation/timeout/disconnect retains the entire reserved amount as
UNCERTAIN; settlement failure leaves a consumed held receipt and no text.
A crashed process cannot replay the consumed receipt. Restore rollback across
DB backups remains outside this guarantee. The PostgreSQL test-only guard
remains unchanged and fails closed on hosted runtimes.

## Remaining real transport work (not implemented)

Before live use, independently approve commercial tariff, tokenizer bounds,
DPA/retention, funding, restore-safe protection and runtime authorization.
Then implement a fixed HTTPS endpoint with TLS verification, no redirects,
no retries, bounded socket/read/deadline/cancellation and header/error
redaction; pin the supported protocol and reject all unpriced features.
Recheck emergency stop immediately before transport and during network
streaming, close the response on cancellation, never return partial usage as
settlement evidence, and reconcile uncertain reservations. No API connection
or actual network cancellation was exercised in this PR. User-facing
incremental delivery and real transport remain separately gated.
LIVE_RELEASE_HOLD remains unchanged.
