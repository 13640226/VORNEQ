# Merge Authorization Ledger and External Anchor V2.2

**Status: DESIGN ONLY**

## Sequence allocation

Use one allocation method only: lock the row for the relevant authorization stream in `merge_authorization_sequence` using `SELECT … FOR UPDATE`, increment its next sequence value, and append the event in the same transaction. A UNIQUE constraint on (authorization_id, sequence_number) and on the idempotency identity remains mandatory as a final integrity barrier. Do not mix INSERT-UNIQUE allocation and row-lock allocation as competing primary algorithms.

## Fencing

Each authorization has a strictly monotonically increasing fencing token. It is incremented on every generation/ownership transition that invalidates prior evaluators; it never resets or reuses a prior value. Every writer/consumer supplies the generation and fencing token it observed. A stale token is rejected at the durable write boundary, not merely in application memory.

## Checkpoints

Create a checkpoint after every 1,000 ledger events (and at a smaller boundary if operational policy requires). A checkpoint commits the event range, previous checkpoint digest, terminal event sequence, event count and canonical digest. Publish each checkpoint to the independent external anchor. The checkpoint itself becomes a chain anchor; verifiers may start from the nearest trusted checkpoint and walk forward, while still validating checkpoint ancestry and the requested event range.

Checkpointing is an optimization, not a trust shortcut. A missing, stale, malformed or unverifiable checkpoint invalidates the affected verification path.

## Anchor publishing and consumption

Anchor publishing and verification are mandatory dependencies. If the anchor service is disabled, unreachable, or cannot prove freshness, authorization is disabled and merge is blocked (SR-09). Immediately before CONSUME, re-read and verify the external anchor against the latest ledger sequence/digest. If it changed, rolled back, or is unavailable, abort consumption (SR-16).

## Rollback recovery

On detected anchor rollback or equivocation: stop new authorization and consumption; notify Owner; quarantine all authorizations created or consumed since the last independently trusted checkpoint; preserve local and external evidence; obtain an independently trusted anchor; reconcile event ranges and hashes; require Owner recovery decision; then issue new generations for any authorization that must be recreated. Never silently rewrite or truncate the ledger.

## Retention and audit

Events are append-only. Corrections are compensating events, never UPDATE/DELETE. Preserve raw anchor receipts, checkpoint manifests, verification results and key identifiers. Retention and backup policy must be set before implementation qualification.
