# V2.1 → V2.2 MA-T01..MA-T50 Crosswalk

**Status: RECOVERED-TRANSCRIPT COMPARISON — DESIGN RECONCILIATION ONLY — NOT TEST EVIDENCE**

- V2.1 source: D08 text supplied by the Owner from a verbatim DeepSeek conversation transcript on 2026-12-26.
- Recovery classification: `RECOVERED_FROM_VERBATIM_TRANSCRIPT`.
- Original repository artifact, original blob, original SHA-256, and official baseline adoption: `UNKNOWN`.
- This crosswalk compares the supplied D08 summary with the V2.2 matrix MA-T01..MA-T83 at this documentation candidate revision. MA-T48 is non-executable; MA-T66 and MA-T83 are residual scenarios. It is not proof of repository provenance or runtime behavior.
- Classification is semantic and conservative. `MISSING_CONFIRMED` means no explicit V2.2 matrix case was identified in the reviewed pre-supplemental matrix revision; it does not prove an implementation vulnerability.
- Rows classified `REDEFINED` describe changed architecture/semantics, not necessarily a security failure.

| # | V2.1 ID | V2.1 requirement | V2.2 mapping | Classification | Reconciliation note |
|---:|---|---|---|---|---|
| 1 | MA-T01 | Valid Owner authorization → PASS | T01 | PARTIAL | T01 verifies signature; full authorization also requires target, expiry, anchor, generation and idempotency guards. |
| 2 | MA-T02 | Non-Owner authorization → DENY | T09/T10/T11/T12 | PARTIAL | Missing/unknown/revoked key and invalid signature are covered, but no single explicit non-Owner actor case. |
| 3 | MA-T03 | Wrong PR → DENY | T05 | PRESERVED | Same target-binding security property. |
| 4 | MA-T04 | Wrong SHA → DENY | T06 | PRESERVED | Changed head SHA is rejected. |
| 5 | MA-T05 | Short SHA → DENY | T73 | PRESERVED | MA-T73 explicitly rejects abbreviated, malformed, non-hex and invalid-length SHA input before lookup/consume; design coverage only, not execution evidence. |
| 6 | MA-T06 | Edited payload → DENY | T02 | PRESERVED | Altered signed field is rejected. |
| 7 | MA-T07 | Deleted authorization comment → DENY | None; ledger replaces comment authority | REDEFINED | GitHub comments are not the authorization ledger; no direct deletion case is needed for the new source of truth, but this semantic replacement must be explicit. |
| 8 | MA-T08 | Revocation → DENY | T26/T64 | PRESERVED | Revocation before consume blocks consumption. |
| 9 | MA-T09 | Deleted revocation comment → DENY | None; append-only ledger | REDEFINED | Deleting a comment cannot delete the ledger event; direct comment-deletion test is not a V2.2 control. |
| 10 | MA-T10 | Duplicate grants → DENY | T51 | REDEFINED | V2.2 atomically supersedes the prior generation on re-issuance; it preserves the one-active invariant but is not a literal denial of the replacement issuance. |
| 11 | MA-T11 | Concurrent evaluators → ONE PASS | T15/T56 | PRESERVED | Concurrent duplicate requests resolve to one durable outcome. |
| 12 | MA-T12 | PR head changes → DENY | T06 | PRESERVED | Changed head SHA rejected. |
| 13 | MA-T13 | PR closes → DENY | T74 | PRESERVED | MA-T74 explicitly checks closed PR state, including closure between evaluation and final readback; design coverage only. |
| 14 | MA-T14 | PR base changes → DENY | T07 | PRESERVED | Queue-OFF base change requires fresh authorization. |
| 15 | MA-T15 | GitHub API timeout → DENY/fail closed | T33 | PARTIAL | Ambiguous merge outcome is reconciled; timeout classes and fail-closed pre-merge API behavior need explicit fixtures. |
| 16 | MA-T16 | Incomplete pagination → DENY | T75 | PRESERVED | MA-T75 rejects truncated/incomplete pagination and cursor/total inconsistencies; design coverage only. |
| 17 | MA-T17 | Malformed authorization header → DENY | T76 | PRESERVED | MA-T76 specifies deterministic rejection of malformed/ambiguous envelope framing without fallback parsing; design coverage only. |
| 18 | MA-T18 | Stale SUCCESS → DENY | T25 | PARTIAL | Ruleset changed after evaluation is covered; stale status from an older evaluator is not explicit. |
| 19 | MA-T19 | Evaluator rerun → IDEMPOTENT | T14/T67/T70 | PRESERVED | Duplicate idempotency and retry return the original outcome. |
| 20 | MA-T20 | Revoke + reauthorize → NEW GRANT | T51/T52 | PARTIAL | Supersede and MERGE_FAILED retry require a new generation; not an exact revoke-then-reauthorize case. |
| 21 | MA-T21 | Base SHA changes → DENY | T07 | PRESERVED | Same Queue-OFF base-change guard. |
| 22 | MA-T22 | Ledger unavailable → DENY | T36/T37 | PRESERVED | Ledger read/write failures fail closed. |
| 23 | MA-T23 | Invalid Ed25519 → DENY | T12 | PRESERVED | Invalid signature bytes rejected. |
| 24 | MA-T24 | Simultaneous consumes → ONE PASS | T15/T56 | PRESERVED | One durable outcome under concurrency. |
| 25 | MA-T25 | Ledger rollback from backup → DENY | T43/T58 | PRESERVED | Restore gap and anchor rollback detected. |
| 26 | MA-T26 | Hash-chain tamper → DENY | T42/T29 | PRESERVED | Payload tamper and anchor digest mismatch fail verification. |
| 27 | MA-T27 | Key compromise → DENY | T11/T45/T60 | PRESERVED | Revoked/compromised old key cannot authorize replacement. |
| 28 | MA-T28 | Key rotation during active authorization → PASS | T44 | PRESERVED | Trusted-old-key rotation accepted only on valid non-compromise path. |
| 29 | MA-T29 | Revoke + reserve parallel → DENY | T64/T27 | PARTIAL | Revoke-before-consume and consume serialization covered; no separate pre-consume reservation state exists. |
| 30 | MA-T30 | Revoke + merge parallel → AMBIGUOUS | T65/T66 | PARTIAL | V2.2 documents the residual after final readback; T66 is not a deterministic test. |
| 31 | MA-T31 | Merge success + response lost → RECONCILE | T33/T49 | PRESERVED | Ambiguous outcome and delayed receipt reconciliation. |
| 32 | MA-T32 | Merge fail after consume → FAIL-CLOSED | T32/T52 | PRESERVED | Definitive failure is terminal; same authorization cannot retry. |
| 33 | MA-T33 | Delayed stale SUCCESS → DENY | T77 | PRESERVED | MA-T77 binds evaluator result to run identity, generation, head/base and freshness; design coverage only. |
| 34 | MA-T34 | Untrusted app duplicate context → DENY | T23 | PRESERVED | Wrong check integration identity is rejected/UNKNOWN. |
| 35 | MA-T35 | Merge queue SHA differs → DENY or defined alternative | T82 | PARTIAL | MA-T82 adds explicit merge-group/candidate-SHA and API head-precondition policy under Queue-OFF; runtime/actual GitHub event-path behavior remains unverified. Do not confuse V2.1 MA-T35 with V2.2 MA-T35 (post-CONSUME evaluator crash). |
| 36 | MA-T36 | Rerun with old result → DENY | T25 | PARTIAL | Ruleset freshness is checked; old evaluator result replay is not explicit. |
| 37 | MA-T37 | Clock skew → DENY | T41 | REDEFINED | Event ordering is sequence-based, not wall-clock based. However, authorization expiry MA-T03 still depends on trusted time; T41 does not remove that dependency. Clock-skew tolerance and trusted UTC source remain OPEN as RR-15. |
| 38 | MA-T38 | Duplicate nonce → DENY | T13 | PRESERVED | Replayed nonce rejected. |
| 39 | MA-T39 | Canonicalization mismatch → DENY | T02/T42 | PARTIAL | Signed/payload tamper covered; no explicit RFC 8785 cross-implementation mismatch vector. |
| 40 | MA-T40 | Ledger replica stale → DENY | T78 | PRESERVED | MA-T78 rejects stale replica evidence and requires authoritative primary/linearizable reads; design coverage only. |
| 41 | MA-T41 | Legitimate anchor lag (Anchor 100, Ledger 105) → PASS | T57/T61 | REDEFINED | V2.2 requires exact-tip anchor before every CONSUME; V2.2 T41 is timestamp ordering, not anchor lag. |
| 42 | MA-T42 | Anchor rollback → DENY | T58 | PRESERVED | Rollback triggers Owner notification and quarantine. |
| 43 | MA-T43 | Anchor modification → DENY | T29 | PRESERVED | Anchor digest mismatch causes quarantine. |
| 44 | MA-T44 | Anchor fork/equivocation → DENY | T79 | PRESERVED | MA-T79 explicitly detects conflicting descendants/forks and broken checkpoint ancestry; design coverage only. |
| 45 | MA-T45 | Merge queue base change → DENY | T07 | PARTIAL | Queue-OFF base change covered; no merge-queue candidate SHA case. |
| 46 | MA-T46 | Reservation expires, then re-reserve → PASS | NOT_APPLICABLE — authorization reservation state/TTL intentionally absent | REDEFINED | V2.2 has no RESERVED authorization state or authorization-reservation TTL. CONSUMED is durable/non-replayable; MA-T80 is only a stream-gate lease/fencing case and is not equivalent. |
| 47 | MA-T47 | Stale fencing token → DENY | T19 | PRESERVED | Stale writer token rejected. |
| 48 | MA-T48 | Consume after revoke → DENY | T64 | PRESERVED | Revoke committed before consume wins. |
| 49 | MA-T49 | Two ACTIVE authorizations for same target → DENY | T51 | REDEFINED | V2.2 uses an atomic SUPERSEDED transition to retain one ACTIVE authorization; this is a state-transition replacement, not a literal denial of all replacement issuance. |
| 50 | MA-T50 | Concurrent idempotent retry → ONE result | T14/T15/T67 | PRESERVED | Same tuple/payload returns one durable outcome. |

## Classification totals

| Classification | Count |
|---|---:|
| PRESERVED | 32 |
| PARTIAL | 11 |
| REDEFINED | 7 |
| MISSING_CONFIRMED | 0 |
| UNRESOLVED | 0 |
| **TOTAL** | **50** |

## Seven matrix-coverage gaps mapped by supplemental cases

MA-T05, MA-T13, MA-T16, MA-T17, MA-T33, MA-T40 and MA-T44 map respectively to MA-T73..MA-T79. These are design-level mappings, not executed test results. MA-T46 is separately classified REDEFINED because V2.2 intentionally has no authorization RESERVED state or authorization-reservation TTL. MA-T80 tests *stream-gate lease* expiry and fencing only; it is not a substitute for MA-T46 and does not cover an authorization reservation TTL.

## Important limits

1. The counts above start from the DeepSeek adversarial review classification of the supplied D08 transcript against a prior V2.2 matrix revision, with rows 10 and 49 later reclassified as REDEFINED. Current mappings refer to MA-T01..MA-T83 (MA-T48 non-executable; MA-T66 and MA-T83 residual). The counts are not independent source provenance.
2. A missing matrix case is a design/test-coverage gap, not proof that production code is vulnerable.
3. No test was executed. No case is PASS.
4. The recovered V2.1 transcript has no independently established original repository blob or SHA-256. Official adoption remains UNKNOWN.
5. This crosswalk does not qualify V2.2, close C02/SC_07, authorize LAB, or authorize merge/deploy/migration.
