# Merge Authorization Ledger and External Anchor V2.2

**Status: DESIGN ONLY**

## Sequence allocation

Use one allocation method only: lock the row for the relevant authorization stream in `merge_authorization_sequence` using `SELECT … FOR UPDATE`, increment its next sequence value, and append the event in the same transaction. A UNIQUE constraint on (authorization_id, sequence_number) and on the idempotency identity remains mandatory as a final integrity barrier.

**Stream scope (normative):** one ledger stream is scoped to exactly one `authorization_id`; `stream_id` is the immutable authorization ID. The stream is per-authorization, not global and not shared across unrelated authorizations. Sequence allocation, the 1,000-event checkpoint cadence, append/consume gate and exact-tip anchors are evaluated independently per authorization stream. Repository-wide or key-global control events that are not attributable to one authorization are outside this stream and require a separately specified control-stream design; they must not be silently inserted into an authorization stream. Do not mix INSERT-UNIQUE allocation and row-lock allocation as competing primary algorithms.

## Fencing

Each authorization has a strictly monotonically increasing fencing token. It is incremented on every generation/ownership transition that invalidates prior evaluators; it never resets or reuses a prior value. Every writer/consumer supplies the generation and fencing token it observed. A stale token is rejected at the durable write boundary, not merely in application memory.

## Checkpoints

Create a checkpoint after every 1,000 ledger events (and at a smaller boundary if operational policy requires). A checkpoint commits the event range, previous checkpoint digest, terminal event sequence, event count and canonical digest. Publish each checkpoint to the independent external anchor. The checkpoint itself becomes a chain anchor; verifiers may start from the nearest trusted checkpoint and walk forward, while still validating checkpoint ancestry and the requested event range.

Checkpointing is an optimization, not a trust shortcut. A missing, stale, malformed or unverifiable checkpoint invalidates the affected verification path.

## Anchor publishing and consumption

Anchor publishing and verification are mandatory dependencies. If the anchor service is disabled, unreachable, or cannot prove freshness, authorization is disabled and merge is blocked (SR-09).

The 1,000-event cadence is a periodic checkpoint/retention optimization only; it is not a freshness guarantee for CONSUME. Every CONSUME requires a fresh, externally acknowledged anchor covering the exact current ledger tip, even when fewer than 1,000 events have elapsed since the previous periodic checkpoint.

The consume protocol is serialized per authorization stream:

1. Acquire the stream's exclusive append/consume gate with a unique, monotonically increasing fencing token and a bounded lease/operation deadline. All appenders, including REVOKE, SUPERSEDE, key-status and quarantine events, must acquire the same gate. A gate timeout, lease loss or stale fencing token fails closed.
2. While holding the gate, read the exact latest committed ledger sequence and canonical digest. Construct a consume checkpoint that commits the complete chain through that exact tip and its prior trusted checkpoint ancestry.
3. Publish that checkpoint to the independent anchor and obtain a verifiable receipt binding the stream ID, exact terminal sequence, digest, checkpoint ID, publication nonce and anchor identity. A receipt for an earlier sequence, a merely queued publication, or an unverified response is insufficient.
4. Verify the anchor receipt and re-read the ledger tip. The sequence and digest must be byte-for-byte identical to the checkpoint just anchored. A lease may expire during publication; therefore this read is a preliminary check, not the final atomicity boundary.
5. In one SERIALIZABLE transaction, lock the authoritative stream-gate row, verify that the lease is still valid and the fencing token is still current, re-read the current ledger sequence/digest, and require an exact match to the externally anchored tip. Append CONSUME as a NEW event at sequence N+1, linked to the prior event/tip at sequence N and its digest D, while retaining the same valid fencing token. The CONSUME event does not reuse sequence N. Every append/revoke/supersede path must lock and validate the same gate row. If the lease expired, token changed, or tip differs, abort; do not renew/reuse the old token for this attempt.
6. **Before any GitHub merge API request**, publish and verify a second external anchor covering the exact post-CONSUME ledger tip, including the newly committed CONSUME event and any later cancellation/audit events. Use the same gate/fencing protocol: acquire or retain a valid gate lease, snapshot the exact tip, publish a receipt binding that sequence/digest, then atomically re-lock the gate row and confirm the lease/token and tip are unchanged. Only after this post-consume receipt is verified may the worker proceed to its final cancellation/hold/target readback and GitHub submission. The final readback field set is normative: immutable repository numeric ID; PR number; PR state; exact PR head SHA; exact PR base SHA; target branch; policy version; LIVE_RELEASE_HOLD state; authorization generation; current fencing token; and pending cancellation/revocation state. The base SHA MUST byte-for-byte equal the base SHA bound into the consumed authorization. Any missing, stale, ambiguous or mismatched field means no GitHub request, durable evidence, quarantine/reconciliation, and no replay. If the post-consume anchor is unavailable, stale, ambiguous, or cannot be proven to cover the CONSUME event, do not submit to GitHub; quarantine the consumed authorization and reconcile. Never replay or re-consume it.

Pre-consume anchor failure means CONSUME is aborted. Post-consume anchor failure cannot undo the committed CONSUME: it means the attempt remains CONSUMED/QUARANTINED, no GitHub request is sent, and recovery requires explicit Owner decision plus a new authorization if another attempt is needed. Do not fall back to the last periodic checkpoint. An implementation may use a bounded lease plus fencing rather than a long-running database transaction, but must prove that every writer is excluded for each publish–verify–commit interval and that lease loss invalidates the attempt. This protocol is a design requirement, not evidence that the current system implements it.

## Rollback recovery

On detected anchor rollback or equivocation: stop new authorization and consumption; notify Owner; quarantine all authorizations created or consumed since the last independently trusted checkpoint; preserve local and external evidence; obtain an independently trusted anchor; reconcile event ranges and hashes; require Owner recovery decision; then issue new generations for any authorization that must be recreated. Never silently rewrite or truncate the ledger.

## Retention and audit

Events are append-only. Corrections are compensating events, never UPDATE/DELETE. Preserve raw anchor receipts, checkpoint manifests, verification results and key identifiers. Retention and backup policy must be set before implementation qualification.

## Fork/equivocation and ancestry validation

Every externally anchored checkpoint must identify one predecessor checkpoint digest and one contiguous event interval. Verification must reject (a) two different checkpoint digests claiming the same stream and terminal sequence, (b) a checkpoint whose predecessor is not the previously trusted checkpoint, (c) skipped/overlapping event ranges, and (d) a receipt whose stream, sequence, digest, checkpoint ID, nonce or anchor identity does not match the requested publication. Preserve both conflicting receipts and all relevant manifests; stop new CONSUME operations, quarantine the affected range and require explicit Owner recovery. Never select one fork by timestamp or “latest response”. MA-T79 is the design-level negative case. No fallback to the last periodic checkpoint may authorize CONSUME when an exact-tip anchor is unavailable.


## Explicit sequence example (normative)

- Pre-CONSUME anchored tip: sequence **N**, digest **D**.
- CONSUME append: a distinct new event at sequence **N+1**, whose previous-event linkage commits the sequence-N tip/digest D.
- Post-CONSUME anchor: must cover the exact new tip at sequence **N+1** and the digest of the CONSUME event (plus any later audit/cancellation events included in that snapshot).

No ledger or anchor text may describe CONSUME as sharing the pre-CONSUME anchored sequence N. The sequence allocator, transaction and anchor receipt must agree on N → N+1.
