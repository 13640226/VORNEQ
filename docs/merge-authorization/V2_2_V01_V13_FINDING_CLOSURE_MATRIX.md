# V2.2 Adversarial Finding Closure Matrix — V-01..V-13

**Source review SHA:** dd7aaf392213df324d4af552c8157744a0ec79f5  
**Branch base SHA:** dc02ac2e053389e4508ab6a0df149e022651af78  
**Remediation branch:** docs/v2-2-v01-v13-remediation  
**Candidate SHA for this matrix revision:** updated by the commit containing this line-numbered closure ledger.  
**Status vocabulary:** FIXED_IN_DOCUMENTATION_CANDIDATE means the cited source text was changed and re-read on the remediation branch. It does not mean implementation verification, test execution, independent approval, or governance closure.

| ID | Source location (path:line) | Corrected location (path:line) | Status | Closure evidence / limitation |
|---|---|---|---|---|
| V-01 | Contract:13; Concurrency:58; State Machine:12; Residual Risk:9,12,13,20,21,25; Self-Review:29,30,32,35; Changelog:24,25,27,30 | Same files/lines; risk labels are OPEN / not Owner-accepted; no millisecond bound claimed | FIXED_IN_DOCUMENTATION_CANDIDATE | No residual is represented as Owner-accepted. Any future acceptance requires a separate explicit decision record tied to risk ID and exact SHA. |
| V-02 | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md: prior R-01..R-10 register | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md:233,348 (R-11 / F-07) | FIXED_IN_DOCUMENTATION_CANDIDATE | F-07 is separately tracked with required work and acceptance criteria; source review remains the supplied report, not a new execution result. |
| V-03 | Contract:52-54; Concurrency:69-73; Ledger and Anchor:34; State Machine:28 | Same lines; one normative final-readback field set includes repository ID, PR number/state, head/base SHA, target, policy, hold, generation, fencing and cancellation state | FIXED_IN_DOCUMENTATION_CANDIDATE | Pre-readback mismatch means no submit (T81); post-readback base race remains OPEN (T83/RR-14). |
| V-04 | V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md:8-9 | Same lines; stale 72-case framing removed; crosswalk describes MA-T01..MA-T83 and the residual/non-executable boundaries | FIXED_IN_DOCUMENTATION_CANDIDATE | Crosswalk remains transcript-recovered design comparison, not provenance or execution evidence. |
| V-05 | Changelog:36; Detailed Test Matrix:5 | Changelog:36; Detailed Test Matrix:5 | FIXED_IN_DOCUMENTATION_CANDIDATE | Protocol corrections are PC-01..PC-03; DeepSeek source findings retain F-01..F-11. |
| V-06 | Detailed Test Matrix:31,71 | Same lines; MA-T23 and MA-T63 have explicit synthetic fixture IDs, input variants and fail-closed expected outcomes | FIXED_IN_DOCUMENTATION_CANDIDATE | Fixtures are design data only; no fixture was run. |
| V-07 | State Machine:10,12,48; Contract:23 | State Machine:10,12,48; Contract:23 | FIXED_IN_DOCUMENTATION_CANDIDATE | QUARANTINED has only an Owner-authorized transition to terminal, non-consumable RECOVERY_CLOSED; old authorization cannot be reactivated or replayed. |
| V-08 | Ledger and Anchor:9; Concurrency:26 | Same lines; stream_id is defined as authorization_id, per-authorization and not global | FIXED_IN_DOCUMENTATION_CANDIDATE | Stream identity is a design definition, not an implemented database constraint; global control events require a separate design. |
| V-09 | Contract:13; Concurrency:58; Residual Risk:20 | Same lines; race is unquantified, with no measured/bounded/guaranteed millisecond duration | FIXED_IN_DOCUMENTATION_CANDIDATE | RR-14 remains OPEN; no Owner risk-acceptance decision is recorded. |
| V-10 | Acceptance Criteria:36 | Acceptance Criteria:36; V2_2_OWNER_DECISION_RECORD.md:3,10,14-19 | FIXED_IN_DOCUMENTATION_CANDIDATE | Waiver record is conversation-sourced and scoped to the V2.2 independent-human-review requirement only; it is not a cryptographic signature or broader authorization. |
| V-11 | LAB Test Plan:25,27-28 | Same lines; T48 and T66 removed from executable phases and explicitly retained as residual/non-executable | FIXED_IN_DOCUMENTATION_CANDIDATE | No LAB run, manual test dispatch, or test rerun occurred. |
| V-12 | Detailed Test Matrix:63; tests/TEST_MATRIX_V2_2.md:16; LAB Test Plan:21 | Same lines; T55 is a READ COMMITTED configuration-policy negative test; T56 is the SERIALIZABLE race | FIXED_IN_DOCUMENTATION_CANDIDATE | Classification is documentation only; no test execution. |
| V-13 | Remediation Plan: prior matrix-ID section and duplicate section 6 | Remediation Plan:252,332 | FIXED_IN_DOCUMENTATION_CANDIDATE | T81/T82 are defined design cases and NOT_TESTED; remediation record is renumbered to §10. |

## Additional consistency corrections

- Crosswalk rows 10 and 49 at lines 23 and 62 are REDEFINED, because atomic generation supersession is not a literal DENY of replacement issuance. Classification totals at lines 69 and 71: **32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED**.
- Crosswalk row 37 at line 50 records that sequence ordering does not remove the trusted-clock dependency for expiry MA-T03; RR-15 at Residual Risk line 21 records that dependency as OPEN.
- The Acceptance Criteria crosswalk totals are aligned at line 20. The Changelog records the updated totals and RR-15 at lines 57 and 62.
- All counts are design classifications, not test results.

## Verification boundary

The table is a source-document closure ledger for this candidate only. Line references are for the pinned remediation branch revision and must be refreshed if any file changes. VERIFIED here does not mean V2.2 implementation verified or enforced. No tests were run. No LAB authorization, merge, deployment, migration, release, residual-risk acceptance, or closure of C02/SC_07 is granted.

**Standing state:** LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; RELEASE_GATE=NO_GO; LAB_AUTHORIZATION=NOT_GRANTED; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DEPLOY_GO=NO; MIGRATION_GO=NO.
