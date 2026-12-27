# V2.2 Adversarial Finding Closure Matrix — V-01..V-13

**Source review SHA:** dd7aaf392213df324d4af552c8157744a0ec79f5  
**Branch base SHA:** dc02ac2e053389e4508ab6a0df149e022651af78  
**Remediation branch:** docs/v2-2-v01-v13-remediation  
**Status vocabulary:** FIXED_IN_DOCUMENTATION_CANDIDATE means the cited source text was changed and re-read on the remediation branch. It does not mean implementation verification, test execution, independent approval, or governance closure.

**Path aliases used below:** Contract = `docs/merge-authorization/MERGE_AUTHORIZATION_CONTRACT_V2_2.md`; Concurrency = `docs/merge-authorization/MERGE_AUTHORIZATION_CONCURRENCY_AND_RECOVERY_V2_2.md`; Ledger and Anchor = `docs/merge-authorization/MERGE_AUTHORIZATION_LEDGER_AND_ANCHOR_V2_2.md`; Residual Risk = `docs/merge-authorization/MERGE_AUTHORIZATION_RESIDUAL_RISK_V2_2.md`; Self-Review = `docs/merge-authorization/MERGE_AUTHORIZATION_SELF_REVIEW_V2_1.md`; State Machine = `docs/merge-authorization/MERGE_AUTHORIZATION_STATE_MACHINE_V2_2.md`; Changelog = `docs/merge-authorization/MERGE_AUTHORIZATION_V2_1_TO_V2_2_CHANGELOG.md`; Detailed Test Matrix = `docs/merge-authorization/MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md`; LAB Test Plan = `docs/merge-authorization/tests/TEST_PLAN_LAB.md`; test index = `docs/merge-authorization/tests/TEST_MATRIX_V2_2.md`.

| ID | Source location in reviewed PR #936 (path:line) | Corrected location in this branch (path:line) | Status | Closure evidence / limitation |
|---|---|---|---|---|
| V-01 | docs/merge-authorization/MERGE_AUTHORIZATION_CONTRACT_V2_2.md:13; MERGE_AUTHORIZATION_CONCURRENCY_AND_RECOVERY_V2_2.md:56; MERGE_AUTHORIZATION_STATE_MACHINE_V2_2.md:34; MERGE_AUTHORIZATION_RESIDUAL_RISK_V2_2.md:9,12,13; MERGE_AUTHORIZATION_V2_1_TO_V2_2_CHANGELOG.md:24,27; MERGE_AUTHORIZATION_SELF_REVIEW_V2_1.md:29-35 | Contract:13; Concurrency:58; State Machine:35; Residual Risk:9,12,13,20,21,25; Changelog:24,25,27,30; Self-Review:29,30,32,35 | FIXED_IN_DOCUMENTATION_CANDIDATE | All risk/dependency labels are OPEN / not Owner-accepted; no millisecond bound is measured, bounded or guaranteed. Any future acceptance requires a separate explicit decision record tied to risk ID and exact SHA. |
| V-02 | docs/merge-authorization/V2_2_ADVERSARIAL_REMEDIATION_PLAN.md:31-230 | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md:233,348 (R-11 / F-07) | FIXED_IN_DOCUMENTATION_CANDIDATE | F-07 is separately tracked with required work and acceptance criteria; the source review remains the supplied report, not a new execution result. |
| V-03 | MERGE_AUTHORIZATION_LEDGER_AND_ANCHOR_V2_2.md:32; MERGE_AUTHORIZATION_CONCURRENCY_AND_RECOVERY_V2_2.md:35; compared with MERGE_AUTHORIZATION_CONTRACT_V2_2.md:52 | Contract:52,54; Concurrency:69,71,73; Ledger and Anchor:34; State Machine:28 | FIXED_IN_DOCUMENTATION_CANDIDATE | One normative final-readback field set includes repository ID, PR number/state, head/base SHA, target, policy, hold, generation, fencing and cancellation state. Pre-readback mismatch means no submit (T81); post-readback base race remains OPEN (T83/RR-14). |
| V-04 | V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md:9,82 | V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md:8,9,23,50,62,69,71,82 | FIXED_IN_DOCUMENTATION_CANDIDATE | Stale 72-case framing removed; crosswalk identifies MA-T01..MA-T83. It remains transcript-recovered design comparison, not provenance or execution evidence. |
| V-05 | MERGE_AUTHORIZATION_V2_1_TO_V2_2_CHANGELOG.md:36-40; MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md:5 | Changelog:36; Detailed Test Matrix:5 | FIXED_IN_DOCUMENTATION_CANDIDATE | Protocol corrections are PC-01..PC-03; DeepSeek source findings retain F-01..F-11. |
| V-06 | MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md:31,71 | Same file:31,71 | FIXED_IN_DOCUMENTATION_CANDIDATE | MA-T23 and MA-T63 have explicit synthetic fixture IDs, input variants and fail-closed expected outcomes. Fixtures are design data only; none was run. |
| V-07 | MERGE_AUTHORIZATION_STATE_MACHINE_V2_2.md:7-9,30 | State Machine:10,12,48; Contract:23 | FIXED_IN_DOCUMENTATION_CANDIDATE | QUARANTINED has only an Owner-authorized transition to terminal, non-consumable RECOVERY_CLOSED; old authorization cannot be reactivated or replayed. |
| V-08 | MERGE_AUTHORIZATION_LEDGER_AND_ANCHOR_V2_2.md:7,15,27 | Ledger and Anchor:9; Concurrency:26 | FIXED_IN_DOCUMENTATION_CANDIDATE | stream_id is defined as authorization_id, per-authorization and not global. This is a design definition, not an implemented database constraint; global control events require separate design. |
| V-09 | MERGE_AUTHORIZATION_CONTRACT_V2_2.md:13 | Contract:13; Concurrency:58; Residual Risk:20 | FIXED_IN_DOCUMENTATION_CANDIDATE | Race is unquantified, with no measured/bounded/guaranteed millisecond duration. RR-14 remains OPEN; no Owner risk-acceptance decision is recorded. |
| V-10 | MERGE_AUTHORIZATION_ACCEPTANCE_CRITERIA_V2_2.md:36 | Acceptance Criteria:36; V2_2_OWNER_DECISION_RECORD.md:3,10,14-19 | FIXED_IN_DOCUMENTATION_CANDIDATE | Waiver record is conversation-sourced and scoped to the V2.2 independent-human-review requirement only; it is not a cryptographic signature or broader authorization. |
| V-11 | tests/TEST_PLAN_LAB.md:25,27,34 | tests/TEST_PLAN_LAB.md:25,27-28 | FIXED_IN_DOCUMENTATION_CANDIDATE | T48 and T66 are excluded from executable phases and retained as residual/non-executable. No LAB run, manual test dispatch, or test rerun occurred. |
| V-12 | tests/TEST_MATRIX_V2_2.md:16 | tests/TEST_MATRIX_V2_2.md:16; MERGE_AUTHORIZATION_TEST_MATRIX_V2_2.md:63; tests/TEST_PLAN_LAB.md:21 | FIXED_IN_DOCUMENTATION_CANDIDATE | T55 is a READ COMMITTED configuration-policy negative test; T56 is the SERIALIZABLE race. Classification is documentation only; no test execution. |
| V-13 | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md:237,254,312 | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md:252,332 | FIXED_IN_DOCUMENTATION_CANDIDATE | T81/T82 are defined design cases and NOT_TESTED; duplicate section heading is renumbered to §10. |

## Additional consistency corrections

- Crosswalk rows 10 and 49 at lines 23 and 62 are REDEFINED, because atomic generation supersession is not a literal DENY of replacement issuance. Classification totals at lines 69 and 71: **32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED**.
- Crosswalk row 37 at line 50 records that sequence ordering does not remove the trusted-clock dependency for expiry MA-T03; RR-15 at Residual Risk line 21 records that dependency as OPEN.
- Acceptance Criteria crosswalk totals are aligned at line 20. Changelog records updated totals and RR-15 at lines 57 and 62.
- All counts are design classifications, not test results.

## Follow-up corrections (X-01..X-08, review of ee62a178f85d90213066a0607ac7ebd365298da5)

- X-01, X-06, X-07: restored the C/SR Resolution Matrix, Cryptographic Protocol, GitHub Integration and Threat Model documents.
- X-02: removed the remaining 72-case wording. X-03: one normative readback field list in Concurrency.
- X-04: MA-T23 and MA-T63 have one outcome per fixture variant. X-05: MA-T40 and MA-T50 cover RECOVERY_CLOSED; case counts are unchanged.
- X-08: corrected the State Machine location for V-01.
- All items are documentation changes only and remain NOT_TESTED and not independently verified.

## Verification boundary

The table is a source-document closure ledger for this candidate only. Line references apply to the pinned remediation branch revision; refresh them if any file changes. FIXED_IN_DOCUMENTATION_CANDIDATE does not mean V2.2 implementation verified or enforced. No tests were run. No LAB authorization, merge, deployment, migration, release, residual-risk acceptance, or closure of C02/SC_07 is granted.

**Standing state:** LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; RELEASE_GATE=NO_GO; LAB_AUTHORIZATION=NOT_GRANTED; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DEPLOY_GO=NO; MIGRATION_GO=NO.
