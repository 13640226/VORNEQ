# V2.2 Adversarial Finding Closure Matrix — V-01..V-13

**Source review SHA:** dd7aaf392213df324d4af552c8157744a0ec79f5  
**Base SHA:** dc02ac2e053389e4508ab6a0df149e022651af78  
**Remediation branch:** docs/v2-2-v01-v13-remediation  
**Status vocabulary:** FIXED_IN_DOCUMENTATION_CANDIDATE means the cited text was changed and re-read at the candidate SHA; it is not implementation verification, test execution, independent approval, or governance closure.

| ID | Source location | Remediation location | Status | Closure evidence / limitation |
|---|---|---|---|---|
| V-01 | Contract §2; Concurrency recovery section; State Machine quarantine section; Residual Risk RR-03/RR-06/RR-07; Changelog SR-08/SR-09/SR-11/SR-14; Self-Review SR-08/SR-09/SR-11/SR-14 | Same sections; all risk status labels changed to OPEN / not Owner-accepted; no millisecond bound claimed | FIXED_IN_DOCUMENTATION_CANDIDATE | No residual is represented as Owner-accepted. Any future acceptance requires a separate exact-risk decision record. |
| V-02 | V2_2_ADVERSARIAL_REMEDIATION_PLAN.md R-01..R-10 | R-11 explicitly tracks DeepSeek F-07 and its status-consistency acceptance criteria | FIXED_IN_DOCUMENTATION_CANDIDATE | F-07 is now independently traceable; source report text remains the supplied review, not a new execution result. |
| V-03 | Contract §9 vs Concurrency final readback vs Ledger pre-submit step | Identical normative final readback fields in Contract, Concurrency and Ledger; exact base-SHA equality required | FIXED_IN_DOCUMENTATION_CANDIDATE | Pre-readback mismatch is no-submit (T81); post-readback race remains OPEN (T83/RR-14). |
| V-04 | Crosswalk introduction and classification definition | Crosswalk identifies MA-T01..MA-T83 and removes stale 72-case framing | FIXED_IN_DOCUMENTATION_CANDIDATE | Crosswalk remains transcript-recovered design comparison, not provenance or execution evidence. |
| V-05 | Changelog protocol-correction IDs vs DeepSeek F-01..F-11 | Changelog uses PC-01..PC-03; matrix describes protocol corrections separately from DeepSeek finding IDs | FIXED_IN_DOCUMENTATION_CANDIDATE | Identifier namespaces are explicitly distinguished. |
| V-06 | Detailed Test Matrix MA-T23 and MA-T63 | Synthetic fixture IDs and wrong/missing/ambiguous variants with expected fail-closed outcomes | FIXED_IN_DOCUMENTATION_CANDIDATE | Fixtures are specified as design data only; no fixture was run. |
| V-07 | State Machine QUARANTINED state and exit text | Only transition is Owner-authorized QUARANTINED → RECOVERY_CLOSED; terminal/non-consumable; new generation required for any later attempt | FIXED_IN_DOCUMENTATION_CANDIDATE | No path reactivates or replays the old authorization. |
| V-08 | Ledger stream and checkpoint semantics | Stream explicitly scoped per authorization_id, not global; global control events require separate design | FIXED_IN_DOCUMENTATION_CANDIDATE | Stream identity is a design definition, not an implemented database constraint. |
| V-09 | Contract external-boundary wording | Race duration described as unquantified; no milliseconds measured, bounded or guaranteed; RR-14 retained | FIXED_IN_DOCUMENTATION_CANDIDATE | Residual remains OPEN and not Owner-accepted. |
| V-10 | Acceptance Criteria waiver checkbox | Links to V2_2_OWNER_DECISION_RECORD.md, OD-V22-IRW-2026-12-26 | FIXED_IN_DOCUMENTATION_CANDIDATE | Conversation-sourced decision transcription; not a cryptographic signature or broader authorization. |
| V-11 | LAB Plan Phases F/H and residual statement | T48 and T66 excluded from executable phases; both remain non-executable/residual | FIXED_IN_DOCUMENTATION_CANDIDATE | No LAB run or manual test dispatch. |
| V-12 | Detailed Test Matrix MA-T55; test index; LAB Phase B | T55 labelled configuration/isolation-policy negative test; T56 alone is SERIALIZABLE race | FIXED_IN_DOCUMENTATION_CANDIDATE | Classification is documentation only; no test execution. |
| V-13 | Remediation Plan matrix-ID section and duplicated section heading | T81/T82 stated as defined design cases, NOT_TESTED; later record heading renumbered to §10 | FIXED_IN_DOCUMENTATION_CANDIDATE | No claim of implementation acceptance or test execution. |

## Additional consistency corrections

- Crosswalk rows 10 and 49 are classified REDEFINED, because atomic generation supersession is not a literal DENY of replacement issuance. Totals: 32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED.
- Crosswalk row 37 now states that sequence ordering does not remove the trusted-clock dependency for expiry MA-T03; RR-15 records that dependency as OPEN.
- All counts are design classifications, not test results.

## Verification boundary

The table is a source-document closure ledger for this candidate only. Each status must be rechecked against the exact final commit SHA. VERIFIED here does not mean V2.2 implementation verified or enforced. No tests were run. No LAB authorization, merge, deployment, migration, release, residual-risk acceptance, or closure of C02/SC_07 is granted.

**Standing state:** LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; RELEASE_GATE=NO_GO; LAB_AUTHORIZATION=NOT_GRANTED; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DEPLOY_GO=NO; MIGRATION_GO=NO.
