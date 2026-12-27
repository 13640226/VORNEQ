# Merge Authorization State Machine V2.2

**Status: DESIGN ONLY**

## States

`DRAFT → ACTIVE → CONSUMED → MERGED`  
`ACTIVE → REVOKED | EXPIRED | SUPERSEDED | QUARANTINED`  
`CONSUMED → MERGED | MERGE_FAILED | QUARANTINED`

`MERGED` and `MERGE_FAILED` are terminal. No transition may reopen either state. A revoke committed before the durable CONSUMED commit blocks consumption. A revoke after CONSUMED is recorded as `REVOKE_REQUESTED_AFTER_CONSUME` (a cancellation request/audit event), not as an effective transition to REVOKED; it cannot guarantee cancellation of a GitHub API request already in flight. A post-MERGED revocation request is audit-only and cannot reverse a GitHub merge. A MERGE_FAILED retry requires a new authorization, a new generation and a fresh evaluation.

## Ordering and state resolution

Every event receives a unique positive `sequence_number` from the single serialized allocator. For a given authorization, the effective state is derived from the highest valid sequence_number, not wall-clock time, commit order, insertion order, or event arrival time. Equal sequence numbers are invalid and rejected. Event timestamps are audit metadata only.

## Generations and exclusivity

For each target tuple (repository, PR number, target head SHA), at most one authorization may occupy an active state. Creating a replacement authorization must, in one serializable transaction, increment the generation and transition the prior active authorization to `SUPERSEDED`. A stale evaluator must present the exact generation and fencing token it read; mismatch rejects the transition.

Generation and fencing token never decrease, reset, wrap, or get reused. A new authorization after MERGE_FAILED increments generation. A different head SHA is a different target and requires independent authorization.

## Transition guards

- ACTIVE: owner signature, target binding, expiry, generation uniqueness and anchor verification all valid.
- CONSUMED: fresh base/head/ruleset/status evidence; no pre-consume revoke/supersede/quarantine; exact-tip external anchor receipt under the shared stream gate; atomic idempotency reservation. The durable CONSUMED commit is the REVOKE/CONSUME linearization point.
- Before GitHub submission: verify a second external anchor receipt covering the exact post-CONSUME ledger tip including the CONSUME event; then re-read cancellation requests, LIVE_RELEASE_HOLD, generation/fencing and exact PR/head/base/target/policy. Require current base SHA == authorized base SHA; mismatch means no request and no replay. If the receipt, lease or readback is uncertain, or any cancellation/mismatch is observed, do not submit and quarantine; after the final readback, the unavoidable race with GitHub acceptance remains an explicit residual.
- MERGED: GitHub confirms the exact authorized PR/head was merged; record immutable outcome.
- MERGE_FAILED: definitive failed attempt; no same-authorization retry.
- QUARANTINED: evidence integrity or anchor rollback concern; only explicit Owner recovery may release it.

## Quarantine and Owner availability

If the Owner is unavailable, quarantine remains in force. No operator, evaluator, second verifier or automated timeout may self-release it. This accepted operational dependency is recorded as SR-08.

## Invariants

1. No more than one active authorization per target tuple.
2. Terminal states are immutable.
3. Highest valid sequence_number determines state.
4. Generation and fencing token are monotonic.
5. Every transition is append-only and uniquely sequenced.
6. Ambiguity or evidence loss fails closed.

## Explicit absence of RESERVED

There is no `RESERVED` authorization state in V2.2. `CONSUMED` is the durable, single-use claim and linearization point. Do not add a reservation TTL or release/re-reserve transition to the authorization state machine. The ledger stream-gate lease is not an authorization state: lease expiry aborts the current attempt, invalidates its fencing token, and requires a fresh gate acquisition with a strictly greater token plus full re-evaluation and exact-tip anchoring. `QUARANTINED` can be released only by an explicit, evidenced Owner recovery decision; no operator, evaluator, timeout or automated path may self-release it.


## Base-SHA boundary

The final pre-submit readback must compare the exact current base SHA with the base SHA bound into the authorization. A mismatch detected before submission blocks the GitHub request and quarantines/reconciles the consumed authorization (MA-T81). GitHub's documented merge sha parameter is a PR-head precondition, not a base-SHA precondition. A base change after final readback remains residual MA-T83/RR-14; no atomic base guard is claimed.
