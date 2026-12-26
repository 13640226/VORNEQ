# Test Matrix V2.2 — MA-T01..MA-T80

**Canonical detailed cases:** `../MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md`. This index covers MA-T01..MA-T80; MA-T66 is a documented residual scenario, not an executable test. It is a plan, not execution evidence.

| IDs | Coverage |
|---|---|
| MA-T01–MA-T10 | Signature verification, payload integrity, expiry, repository/PR/head/base/branch binding, Owner signature, key identity |
| MA-T11–MA-T20 | Key revocation, replay, idempotency, concurrent duplicates, sequence uniqueness, generation, fencing |
| MA-T21–MA-T30 | Required checks, integration identity, ruleset freshness, revocation ordering, anchor availability and integrity |
| MA-T31–MA-T40 | Merge outcomes, ambiguous outcome reconciliation, crash points, ledger failures, serialization retries, invalid transitions |
| MA-T41–MA-T50 | Sequence-vs-time ordering, event integrity, restore gaps, key rotation/recovery, verifier independence, Owner quarantine |
| MA-T51 | Duplicate ACTIVE authorization for same target: atomically supersede prior generation |
| MA-T52 | Retry after MERGE_FAILED: reject same authorization; require new authorization and generation +1 |
| MA-T53 | REVOKE after MERGED: retain MERGED; append audit-only event |
| MA-T54 | Commit/arrival chronology differs: highest valid sequence_number determines state |
| MA-T55 | READ COMMITTED idempotency race: reject isolation level |
| MA-T56 | SERIALIZABLE race: one durable result; retry entire transaction after serialization failure |
| MA-T57 | 1,000-event checkpoint and external anchor verification |
| MA-T58 | Anchor rollback: Owner notification and quarantine of recent affected authorizations |
| MA-T59 | Anchor changes after initial evaluation: final pre-CONSUME re-check blocks |
| MA-T60 | Compromised old signing key: replacement requires backup-key signature or out-of-band enrollment |
| MA-T61–MA-T63 | Fresh exact-tip anchor before CONSUME; concurrent writer gate; stale/ambiguous anchor receipt fails closed |
| MA-T64–MA-T66 | REVOKE/CONSUME linearization, post-consume cancellation request, unavoidable GitHub API race |
| MA-T67–MA-T71 | Scoped idempotency tuple, payload digest replay/conflict, serialization retry and exhaustion |
| MA-T72 | Post-CONSUME anchor failure: do not call GitHub; quarantine consumed authorization; never replay |
| MA-T73–MA-T80 | SHA parser boundaries; closed PR; incomplete pagination; malformed header; delayed stale SUCCESS; stale replica read; anchor fork/equivocation; expired gate lease and fenced reacquisition |

## Gate

No case has been run. The MA-T01..MA-T50 crosswalk is based on the recovered D08 transcript; original repository provenance remains UNKNOWN. Obtain separate LAB authorization before any execution. MA-T66 is residual documentation only.