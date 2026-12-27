# Merge Authorization Concurrency and Recovery V2.2

**Status: DESIGN ONLY**

## Transaction isolation and idempotency

All operations that allocate sequence numbers, reserve idempotency keys, change authorization state, supersede generations or consume authorization MUST execute in PostgreSQL SERIALIZABLE transactions. READ COMMITTED is insufficient for the required cross-row invariants and is not an allowed substitute.

The canonical idempotency identity is the tuple:

`(repository_id, pull_request_number, authorization_id, generation, operation_type, client_request_id)`

All fields are mandatory. `repository_id` is the immutable GitHub repository numeric ID, not an owner/name string; `operation_type` is a closed, versioned enum (for example ISSUE, REVOKE, CONSUME, MERGE_OUTCOME); and `client_request_id` is a cryptographically random, caller-generated unique value. Enforce a UNIQUE constraint over the complete tuple. The repository/PR/authorization/generation/operation scope prevents a client key from colliding across unrelated targets or lifecycle operations.

For every request, compute and persist a payload digest over the complete semantic request using RFC 8785 JSON Canonicalization Scheme and SHA-256. The digest MUST include the complete idempotency tuple itself, fencing token, actor/key identity, target head/base SHAs, policy version, and every operation-specific field that can change the outcome. Use a fixed domain separator (for example, `VORNEQ-MERGE-AUTH-IDEMPOTENCY-V1`) and persist the canonicalization-profile version, digest algorithm and resulting SHA-256 digest with the record.

On reuse of an idempotency tuple:
- Same tuple and same canonical payload digest: return the original durable outcome; do not append a second event, reserve a second consume, or repeat the external side effect.
- Same tuple but a different payload digest: reject with an idempotency-conflict result (HTTP 409 at an API boundary), append a security/audit event under a server-generated unique conflict-event UUID (not the colliding client tuple), and do not mutate authorization state.
- Same client_request_id under a different tuple: it is a distinct scoped identity; it must not alias or overwrite the other operation.

The transaction first locks the sequence registry row, resolves the exact idempotency tuple, validates the payload digest, generation/fencing and expected prior state, then writes the event and idempotency outcome atomically. Concurrent duplicates must resolve to one durable outcome. On serialization failure, retry the entire transaction from the beginning with the identical tuple and byte-identical semantic payload; never retry only the final statement or mint a new client_request_id for a retry. Bound retries and fail closed after exhaustion. A retry with changed payload is a new request and must use a new client_request_id after fresh authorization/evaluation.

## Ordering

**Stream scope (normative):** one ledger stream is scoped to exactly one `authorization_id`; `stream_id` is the immutable authorization ID. The stream is per-authorization, not global and not shared across unrelated authorizations. Sequence allocation, checkpoint cadence, append/consume gate and exact-tip anchors are evaluated independently per authorization stream. Repository-wide or key-global control events outside one authorization require a separately specified control-stream design and must not be silently inserted into an authorization stream.

State resolution uses the highest valid sequence_number. Wall-clock timestamps and commit order are not authoritative. The allocator's row lock serializes sequence assignment; uniqueness constraints detect corruption or implementation defects. All state transitions must verify that the expected prior state, generation and fencing token still match.

## Revocation linearization and the external GitHub boundary

REVOKE and CONSUME acquire the same per-authorization serialization gate and append uniquely sequenced events. The linearization point is the durable commit of the CONSUME transaction, not the later GitHub API response.

- If REVOKE commits before CONSUME commits, REVOKE wins: CONSUME must abort.
- If CONSUME commits first, the one-time authorization is durably claimed by transition to CONSUMED (there is no separate RESERVED state). A subsequent revoke cannot retroactively change CONSUMED to REVOKED or claim that an already in-flight GitHub request was cancelled. Record it as `REVOKE_REQUESTED_AFTER_CONSUME` (audit/cancellation request), not as an effective pre-consume revocation.
- Before submitting the GitHub merge request, the worker must first publish and verify a second external anchor covering the exact post-CONSUME ledger tip, including the CONSUME event. The receipt must be verified against a fresh ledger-tip read under the same valid fencing gate; lease loss, tip drift or anchor uncertainty means no submission and quarantine (the consumed authorization is never replayed).
- Only after that post-CONSUME anchor is verified may the worker perform its final cancellation-request, hold, generation/fencing, exact PR/head and policy readback. If any cancellation request or mismatch is observed, it must not submit; the attempt is quarantined/reconciled and the consumed authorization is not reused.
- There remains an unavoidable interval between that final readback and GitHub accepting the API request. A revoke arriving in that interval cannot be guaranteed to prevent the merge because the database cannot atomically fence GitHub's external API. Record this as an explicit residual risk; do not claim that SERIALIZABLE isolation or a database fencing token closes it.
- After GitHub has confirmed MERGED, all later revocation requests are audit-only and cannot reverse the merge.

The external operation must be at-most-once from the authorization service's perspective: after CONSUMED, an ambiguous timeout is reconciled against the exact PR/head and is never blindly replayed. A stronger guarantee that revocation always defeats an unaccepted external merge request requires a GitHub-side atomic conditional/cancellation primitive or a trusted merge gateway that enforces the same fencing token. Unless such a primitive is demonstrated, that stronger guarantee is NOT provided.

SERIALIZABLE conflict detection, shared gate ownership, sequence ordering and explicit external-boundary semantics are all required; none alone replaces the others.

## Generation uniqueness

At most one authorization per target tuple may be active. Replacement increments generation and supersedes the prior active authorization in one serializable transaction. All evaluators and consumers must compare both generation and fencing token.

## Recovery

- Serialization retry exhaustion: no consume; alert and preserve evidence.
- Lost response after commit: resolve by idempotency key and ledger readback; do not issue a second consume.
- Evaluator crash before consume: resume only after full re-evaluation and anchor re-check.
- Crash after consume: reconcile GitHub outcome by exact PR/head; never replay blindly.
- Anchor rollback/equivocation: quarantine affected recent authorizations and follow the external-anchor recovery procedure.
- Owner unavailable: quarantine remains; no self-release.

The interval between the final cancellation/hold/target readback and GitHub accepting the merge request is an OPEN external-boundary residual risk. Its duration is unquantified: no millisecond bound is measured or guaranteed, and no Owner risk-acceptance decision is recorded. Database SERIALIZABLE isolation does not eliminate it. The system must not describe post-CONSUME revocation as guaranteed cancellation.

## Test semantics and non-test residuals

- MA-T55 is an isolation-policy negative test, not a concurrency race: a state-changing operation configured for READ COMMITTED must be rejected before mutation with `ISOLATION_LEVEL_NOT_ALLOWED`; assert no event, idempotency row or side effect. The actual concurrency race is MA-T56 under SERIALIZABLE.
- MA-T66 is not an executable pass/fail test. It documents the unavoidable interval after final cancellation/hold/target readback and before GitHub accepts the request, tracked as RR-08. Do not count it as a test pass or claim that a database fence atomically cancels GitHub.
- MA-T80 tests expiry of the *stream-gate lease*, not an authorization reservation. On expiry, the old token is invalid; a new holder must obtain a strictly greater fencing token, repeat exact-tip anchoring and full evaluation, and cannot reuse the abandoned attempt.


## Base-SHA readback and external API residual

The authorization binds the observed base SHA. After CONSUME and immediately before submission, perform a fresh PR readback using the normative final pre-submit field set below. A mismatch at this readback means no GitHub request, durable mismatch evidence, quarantine/reconciliation, and no replay of CONSUMED (MA-T81).

## Normative final pre-submit readback field set

The final readback field set is normative: immutable repository numeric ID; PR number; PR state; exact PR head SHA; exact PR base SHA; target branch; policy version; LIVE_RELEASE_HOLD state; authorization generation; current fencing token; and pending cancellation/revocation state. The base SHA MUST byte-for-byte equal the base SHA bound into the consumed authorization. Any missing, stale, ambiguous or mismatched field means no GitHub request, durable evidence, quarantine/reconciliation, and no replay. The same field set is specified in Contract §9, Ledger and Anchor and State Machine transition guards.

The GitHub REST merge endpoint's documented sha body parameter is a precondition on the PR head SHA, not the base SHA. The documented asynchronous merge endpoint also describes sha as a PR-head precondition. No atomic base-SHA precondition is documented. A base change after final readback and before GitHub acceptance is therefore a separate residual (MA-T83 / RR-14). Do not claim that MA-T81, SERIALIZABLE isolation, a database fencing token, or the GitHub sha parameter eliminates it.
