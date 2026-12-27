# V2.1 → V2.2 Design Changelog

**Status: proposed documentation revision**

## Contradictions corrected

- C-01: app-specific constraint is UNKNOWN pending authoritative integration identity/enforcement evidence.
- C-02: sequence allocation standardized on a locked sequence-registry row; UNIQUE event constraints remain.
- C-03: fencing token strictly increases and never resets.
- C-04: MERGED terminal; later revoke is audit-only.
- C-05: MERGE_FAILED terminal; retry requires new Owner authorization and generation.
- C-06: highest valid sequence_number determines state.
- C-07: SERIALIZABLE required for idempotency and state-changing concurrency.

## Gaps addressed

- SR-01: new authorization after failed merge.
- SR-02: external checkpoint anchors every 1,000 events.
- SR-03: app identity and enforcement verification protocol.
- SR-04: second verifier does not mitigate Owner compromise.
- SR-05: monotonic fencing.
- SR-06: SERIALIZABLE isolation and whole-transaction retry.
- SR-07: sequence-based state resolution plus serialization.
- SR-08: Owner-only quarantine recovery remains an OPEN operational dependency; no Owner risk acceptance is recorded.
- SR-09: anchor unavailable means authorization disabled; the availability dependency remains OPEN and is not Owner-accepted.
- SR-10: MERGED terminal.
- SR-11: final base-SHA race remains an OPEN residual; no Owner risk acceptance is recorded.
- SR-12: compromised old key cannot authorize its replacement.
- SR-13: RFC 8785 test vectors required before implementation qualification.
- SR-14: Queue-OFF re-authorization cost documented as an OPEN policy trade-off; no Owner acceptance is recorded.
- SR-15: duplicate of SR-06/C-07, consolidated.
- SR-16: anchor re-check immediately before CONSUME.
- SR-17: one active authorization per target; atomic SUPERSEDED transition and generation increment.
- SR-18: rollback triggers Owner notification and quarantine of recent affected authorizations.

## Protocol corrections (PC-01..PC-03; distinct from DeepSeek findings F-01..F-11)

- PC-01: periodic 1,000-event checkpoints are not a CONSUME freshness guarantee. Every CONSUME requires a fresh exact-tip pre-consume anchor and a second verified post-consume anchor covering the CONSUME event before GitHub submission. Shared gate/fencing checks reject lease loss or tip drift; post-consume anchor failure quarantines the consumed authorization and prohibits submission/replay.
- PC-02: the durable CONSUMED commit is the REVOKE/CONSUME linearization point. A revoke before it blocks consume; after it is a cancellation request/audit event, with a candid residual for the race between final pre-submit readback and GitHub accepting the request. No claim of atomic external cancellation is made.
- PC-03: idempotency is scoped by repository ID, PR number, authorization ID, generation, operation type and client request ID. RFC 8785 + SHA-256 payload digest is persisted; same tuple/same digest returns the original outcome, while same tuple/different digest is rejected and audited. Whole-transaction retries reuse identical tuple and payload.

## Scope

New V2.2 design documents, self-review, changelog, residual risk register, acceptance criteria and test planning only. No implementation, migration, workflow, config, or manual test-case execution. Automatic PR checks are disclosed in the PR and are not LAB qualification. No merge, deploy or release. No claim that V2.2 is qualified.

## Follow-up after V2.1 transcript recovery and adversarial crosswalk (2026-12-26)

- Added `V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md`, comparing all 50 recovered D08 cases with the prior V2.2 matrix revision reviewed at that time. Classification totals: 27 PRESERVED, 11 PARTIAL, 4 REDEFINED, 8 MISSING_CONFIRMED, 0 UNRESOLVED. This is transcript-based comparison only; original V2.1 repository provenance, original blob/SHA-256 and official adoption remain UNKNOWN.
- Added MA-T73..MA-T79 for the seven parser/API/ledger/anchor coverage gaps. MA-T80 separately covers stream-gate lease expiry/fencing and does not cover V2.1 MA-T46.
- MA-T48 is NON_EXECUTABLE/RESIDUAL until an observable independent-attestation/custody-root mechanism exists. MA-T66 and MA-T83 are documented residuals. MA-T55 is an isolation-policy negative test; MA-T56 is the actual SERIALIZABLE concurrency race; MA-T50 remains deterministic fail-closed.
- Clarified that V2.2 has no `RESERVED` authorization state or authorization-reservation TTL. `CONSUMED` is the atomic single-use claim. Gate lease expiry is a separate concurrency event that invalidates the old fencing token.
- Updated the LAB plan and acceptance criteria. These changes remain design/documentation only; no tests were executed and no LAB authorization is granted.


## Adversarial remediation record (2026-12-27)

- Reconciled the 50-row crosswalk: 32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED. Rows 10 and 49 are REDEFINED because atomic generation supersession is not a literal DENY of replacement issuance. V2.1 MA-T46 is REDEFINED; MA-T80 is not its equivalent.
- Added MA-T81 (pre-readback base-SHA mismatch) and MA-T82 (Queue-OFF/candidate-SHA policy); documented MA-T83 as the post-final-readback base-SHA residual.
- Reclassified V2.2 MA-T48 as NON_EXECUTABLE/RESIDUAL pending an observable attestation/custody-root mechanism; corrected V2.2 MA-T15 terminology.
- Added the authoritative C/SR resolution matrix (`MERGE_AUTHORIZATION_C_SR_RESOLUTION_MATRIX_V2_2.md`); C-01 remains UNKNOWN_PENDING_EVIDENCE; C02 and SC_07 remain OPEN_CRITICAL. DeepSeek F-07 status-consistency is tracked explicitly as R-11 in the remediation plan.
- Clarified ledger ordering: pre-anchor N, CONSUME N+1, post-anchor N+1. The GitHub REST merge sha parameter is a PR-head precondition only; no atomic base-SHA precondition is documented. RR-14/MA-T83 remains OPEN. Authorization streams are per-authorization, not global; the final pre-submit readback field set is aligned across Contract, Concurrency and Ledger.
- Added RR-15 for the unresolved trusted-clock/skew dependency in authorization expiry (MA-T03); sequence-based event ordering does not remove that wall-clock dependency.
- MA-T23 and MA-T63 now name deterministic synthetic fixture variants; MA-T55 is explicitly a configuration-policy test, not a race.
- MA-T66/T48 are excluded from LAB phases; T81/T82 are defined design cases, NOT_TESTED. Quarantine can close only to terminal non-consumable RECOVERY_CLOSED.
- These are documentation/design changes only. No tests were executed; no LAB, implementation, merge, deployment, migration or gate closure is authorized.
