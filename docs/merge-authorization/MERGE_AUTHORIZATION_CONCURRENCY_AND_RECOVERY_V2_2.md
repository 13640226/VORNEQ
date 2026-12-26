# Merge Authorization Concurrency and Recovery V2.2

**Status: DESIGN ONLY**

## Transaction isolation and idempotency

All operations that allocate sequence numbers, reserve idempotency keys, change authorization state, supersede generations or consume authorization MUST execute in PostgreSQL SERIALIZABLE transactions. READ COMMITTED is insufficient for the required cross-row invariants and is not an allowed substitute.

Use a stable idempotency identity scoped to the operation and authorization. Enforce it with a UNIQUE constraint. The transaction first locks the sequence registry row, checks the idempotency record, validates generation/fencing, writes the event and reservation, and commits atomically. Concurrent duplicate requests must resolve to one durable outcome. On serialization failure, retry the entire transaction from the beginning with the same idempotency identity; never retry only the final statement. Bound retries and fail closed after exhaustion.

## Ordering

State resolution uses the highest valid sequence_number. Wall-clock timestamps and commit order are not authoritative. The allocator's row lock serializes sequence assignment; uniqueness constraints detect corruption or implementation defects. All state transitions must verify that the expected prior state, generation and fencing token still match.

## Revocation linearization

Revocation obtains the same authorization serialization boundary and appends a uniquely sequenced event. If revoke wins before CONSUME, consumption is rejected. If CONSUME wins first, the consumer must still perform the immediate pre-CONSUME anchor check and verify that no later revocation/supersession event exists in the serialized view. A MERGED result is terminal; a revoke after MERGED is audit-only. SERIALIZABLE conflict detection and sequence ordering are both required; neither alone replaces the other.

## Generation uniqueness

At most one authorization per target tuple may be active. Replacement increments generation and supersedes the prior active authorization in one serializable transaction. All evaluators and consumers must compare both generation and fencing token.

## Recovery

- Serialization retry exhaustion: no consume; alert and preserve evidence.
- Lost response after commit: resolve by idempotency key and ledger readback; do not issue a second consume.
- Evaluator crash before consume: resume only after full re-evaluation and anchor re-check.
- Crash after consume: reconcile GitHub outcome by exact PR/head; never replay blindly.
- Anchor rollback/equivocation: quarantine affected recent authorizations and follow the external-anchor recovery procedure.
- Owner unavailable: quarantine remains; no self-release.

The proposed millisecond gap between final API read and GitHub merge is an accepted residual risk, not eliminated by SERIALIZABLE database isolation.
