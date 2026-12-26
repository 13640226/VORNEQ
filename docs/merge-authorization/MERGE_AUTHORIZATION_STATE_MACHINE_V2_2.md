# Merge Authorization State Machine V2.2

**Status: DESIGN ONLY**

## States

`DRAFT → ACTIVE → CONSUMED → MERGED`  
`ACTIVE → REVOKED | EXPIRED | SUPERSEDED | QUARANTINED`  
`CONSUMED → MERGED | MERGE_FAILED | QUARANTINED`

`MERGED` and `MERGE_FAILED` are terminal. No transition may reopen either state. A post-MERGED revocation request appends an audit event but does not mutate state or reverse a GitHub merge. A MERGE_FAILED retry requires a new authorization, a new generation and a fresh evaluation.

## Ordering and state resolution

Every event receives a unique positive `sequence_number` from the single serialized allocator. For a given authorization, the effective state is derived from the highest valid sequence_number, not wall-clock time, commit order, insertion order, or event arrival time. Equal sequence numbers are invalid and rejected. Event timestamps are audit metadata only.

## Generations and exclusivity

For each target tuple (repository, PR number, target head SHA), at most one authorization may occupy an active state. Creating a replacement authorization must, in one serializable transaction, increment the generation and transition the prior active authorization to `SUPERSEDED`. A stale evaluator must present the exact generation and fencing token it read; mismatch rejects the transition.

Generation and fencing token never decrease, reset, wrap, or get reused. A new authorization after MERGE_FAILED increments generation. A different head SHA is a different target and requires independent authorization.

## Transition guards

- ACTIVE: owner signature, target binding, expiry, generation uniqueness and anchor verification all valid.
- CONSUMED: fresh base/head/ruleset/status evidence; no revoke/supersede/quarantine; final anchor re-check immediately before consumption; atomic idempotency reservation.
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
