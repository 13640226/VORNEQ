# Test Matrix V2.2 — MA-T01..MA-T82

**Canonical detailed cases:** `../MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md`. This index covers MA-T01..MA-T82. MA-T48 is non-executable/residual pending an observable attestation mechanism; MA-T66 and MA-T83 are documented residual scenarios. It is a plan, not execution evidence.

| IDs | Coverage |
|---|---|
| MA-T01–MA-T10 | Signature verification, payload integrity, expiry, repository/PR/head/base/branch binding, Owner signature, key identity |
| MA-T11–MA-T20 | Key revocation, replay, idempotency, concurrent duplicates, sequence uniqueness, generation, fencing |
| MA-T21–MA-T30 | Required checks, integration identity, ruleset freshness, revocation ordering, anchor availability and integrity |
| MA-T31–MA-T40 | Merge outcomes, ambiguous outcome reconciliation, crash points, ledger failures, serialization retries, invalid transitions (including exits from RECOVERY_CLOSED) |
| MA-T41–MA-T50 | Sequence-vs-time ordering, event integrity, restore gaps, key rotation/recovery, verifier independence, Owner quarantine and closure to RECOVERY_CLOSED |
| MA-T51 | Duplicate ACTIVE authorization for same target: atomically supersede prior generation |
| MA-T52 | Retry after MERGE_FAILED: reject same authorization; require new authorization and generation +1 |
| MA-T53 | REVOKE after MERGED: retain MERGED; append audit-only event |
| MA-T54 | Commit/arrival chronology differs: highest valid sequence_number determines state |
| MA-T55 | READ COMMITTED isolation-policy/configuration negative test: reject before mutation; not a race |
| MA-T56 | SERIALIZABLE race: one durable result; retry entire transaction after serialization failure |
| MA-T57 | 1,000-event checkpoint and external anchor verification |
| MA-T58 | Anchor rollback: Owner notification and quarantine of recent affected authorizations |
| MA-T59 | Anchor changes after initial evaluation: final pre-CONSUME re-check blocks |
| MA-T60 | Compromised old signing key: replacement requires backup-key signature or out-of-band enrollment |
| MA-T61–MA-T63 | Fresh exact-tip anchor before CONSUME; concurrent writer gate; stale/ambiguous anchor receipt fails closed |
| MA-T64–MA-T66 | REVOKE/CONSUME linearization, post-consume cancellation request, unavoidable GitHub API race |
| MA-T67–MA-T71 | Scoped idempotency tuple, payload digest replay/conflict, serialization retry and exhaustion |
| MA-T72 | Post-CONSUME anchor failure: do not call GitHub; quarantine consumed authorization; never replay |
| MA-T73–MA-T79 | Seven explicit parser/API/ledger/anchor coverage gaps (not including V2.1 MA-T46) |
| MA-T80 | Stream-gate lease expiry and fencing-safe reacquisition; not an authorization reservation TTL |
| MA-T81–MA-T82 | Post-CONSUME base-SHA readback mismatch; Queue-OFF merge-group/candidate-SHA handling |
| MA-T83 | Post-final-readback base-SHA race — residual only |

## Gate

No case has been run. The MA-T01..MA-T50 crosswalk is based on the recovered D08 transcript; original repository provenance remains UNKNOWN. Obtain separate LAB authorization before any execution. MA-T48 is non-executable/residual; MA-T66 and MA-T83 are residual documentation only.
