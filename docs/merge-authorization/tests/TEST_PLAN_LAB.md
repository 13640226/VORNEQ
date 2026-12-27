# LAB Test Plan — Merge Authorization V2.2

**Status: PLANNING ONLY. Execution is NOT AUTHORIZED.**

## Scope and preconditions

This plan covers 80 executable design cases: MA-T01..MA-T82 excluding MA-T48 and MA-T66. MA-T48 is NON_EXECUTABLE/RESIDUAL pending an observable independent-attestation/custody-root mechanism; MA-T66 and MA-T83 are documented residual scenarios, not pass/fail tests. These are design counts only; no tests have run. Use synthetic repositories, synthetic identities and synthetic keys only. No production credentials, live merge endpoint, Render, production database, real Owner key or external release authority may be used.

Before any future run:
1. Review the transcript-based MA-T01..MA-T50 crosswalk at `../V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md`. The original V2.1 repository artifact, source blob and official adoption status remain UNKNOWN; do not claim repository provenance.
2. Freeze candidate commit SHA and document exact test code/fixture identities.
3. Obtain separate Owner LAB authorization bound to candidate SHA, runner, scope, time window and synthetic-only restrictions.
4. Confirm isolation, network egress policy, disposable database and cleanup evidence.
5. Confirm test harness cannot call production GitHub merge, deploy, migration or secret endpoints.
6. Pre-register expected outcomes, evidence schema, log retention and the designated evidence reviewer/recorder. The Owner's waiver of an independent human reviewer for this V2.2 proposal does not waive evidence provenance, evidence review, or separate governance gates.
7. Abort on any real credential, non-synthetic target, unexpected network access or environment ambiguity.

## Execution sequence (future only)

- Phase A: schema/payload and cryptographic vectors (MA-T01..T12).
- Phase B: replay/idempotency/sequence/generation/fencing (MA-T13..T19, MA-T51, MA-T55..MA-T56); MA-T55 is the READ COMMITTED configuration-policy negative case, while MA-T56 is the actual SERIALIZABLE concurrency race.
- Phase C: GitHub checks/ruleset evidence (MA-T20..T25) using fixtures only.
- Phase D: revocation, anchor and crash recovery (MA-T26..T30, MA-T34..T39, MA-T57..T59).
- Phase E: merge outcome and terminal states (MA-T31..T33, MA-T49, MA-T52..T54).
- Phase F: backup, key lifecycle, verifier and Owner availability (MA-T40..MA-T47, MA-T49..MA-T50, MA-T60). MA-T48 is excluded because it is non-executable/residual.
- Phase G: exact-tip anchor publication and gate fencing (MA-T61..MA-T63).
- Phase H: revoke/consume linearization and GitHub API boundary (MA-T64..MA-T65). MA-T66 is excluded because it is a documented residual, not an executable test phase.
- Phase I: idempotency tuple/payload conflict and serializable retry semantics (MA-T67..MA-T71).
- Phase J: post-CONSUME anchor receipt failure and no-submit quarantine behavior (MA-T72).
- Phase K: parser/API/ledger/anchor adversarial regressions (MA-T73..MA-T79).
- Phase L: gate lease expiry and fencing-safe reacquisition (MA-T80).
- Phase M: post-CONSUME base-SHA readback mismatch and no-submit quarantine (MA-T81).
- Phase N: Queue-OFF merge-group/candidate-SHA and head-precondition mismatch handling (MA-T82).
- MA-T48 is non-executable/residual; MA-T66 and MA-T83 are retained only in the residual-risk register and are not executable test phases.

## Case accounting (design-only; NOT_TESTED)

| Category | Count | IDs |
|---|---:|---|
| EXECUTABLE | 80 | MA-T01..MA-T82 excluding MA-T48 and MA-T66 |
| NON_EXECUTABLE | 1 | MA-T48 — no observable attestation/custody-root mechanism |
| RESIDUAL | 2 | MA-T66, MA-T83 — external API boundary races |
| NOT_YET_DEFINED | 0 | MA-T81 and MA-T82 are defined in the design matrix; both remain NOT_TESTED |

The counts are derived from the matrix classification, not from test execution. All cases remain NOT_TESTED.

## Evidence and exit criteria

For each case capture: test ID, candidate SHA, fixture IDs, preconditions, command/tool identity, start/end timestamps, exit status, expected/actual result, sanitized logs, evidence digest and reviewer. Any mismatch is FAIL/INCONCLUSIVE, never silently skipped. A test pass does not qualify the system by itself.

## Current status

No tests executed. No LAB authorization granted by this document. The eight supplemental cases are design additions only; no PASS is claimed. No production or staging actions permitted. `LIVE_RELEASE_HOLD=PRESERVED`.
