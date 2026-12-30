# VORNEQ V2.2 — Authoritative C/SR Resolution Matrix

**Status: DESIGN-ONLY STATUS REGISTER — NOT VERIFICATION EVIDENCE — NOT QUALIFIED**

This is the single status register for the seven V2.1 contradictions (C-01..C-07) and eighteen gap findings (SR-01..SR-18). Each identifier appears exactly once. Status describes the current documentary/design disposition, not implementation or runtime truth.

## Controlled statuses

- ADDRESSED_DESIGN_ONLY: a proposed rule/document mapping exists; implementation and verification are not established.
- UNKNOWN_PENDING_EVIDENCE: evidence required to determine the claim is not available or not independently verified.
- OPEN: unresolved finding with no accepted closure.
- RESIDUAL_NOT_ACCEPTED: residual limitation is documented but no explicit Owner risk-acceptance record exists.
- RESIDUAL_ACCEPTED_BY_OWNER: permitted only with a separate, explicit Owner decision record identifying the exact risk, scope, candidate SHA, date and decision. No item in this matrix currently has this status.
- VERIFIED_CLOSED: permitted only after the required evidence is independently verified and the applicable decision record is present. No item in this matrix currently has this status.

## Contradictions

| ID | Source finding | Current status | V2.2 mapping | Evidence class | Remaining dependency / objective closure criterion |
|---|---|---|---|---|---|
| C-01 | App-specific required-check constraint lacks authoritative supporting evidence | UNKNOWN_PENDING_EVIDENCE | GitHub Integration; RR-01/RR-12 | REPORTED + DESIGN_ONLY | Independently resolve GitHub App identity and app-specific ruleset enforcement with authorized evidence; documentation alone cannot close. |
| C-02 | Competing sequence allocation methods | ADDRESSED_DESIGN_ONLY | Ledger §Sequence allocation | DESIGN_ONLY | Verify implemented single allocator, row lock and UNIQUE constraints against source/runtime and test evidence. |
| C-03 | Fencing-token monotonicity implicit | ADDRESSED_DESIGN_ONLY | Ledger §Fencing; State Machine §Generations | DESIGN_ONLY | Verify monotonicity/non-reuse in implementation and concurrency evidence. |
| C-04 | MERGED terminality unstated | ADDRESSED_DESIGN_ONLY | State Machine §States/Transition guards | DESIGN_ONLY | Verify all mutation paths preserve terminal MERGED state. |
| C-05 | MERGE_FAILED retry semantics unstated | ADDRESSED_DESIGN_ONLY | State Machine §States; Contract §Lifecycle | DESIGN_ONLY | Verify same-authorization retry is impossible and new authorization increments generation. |
| C-06 | Event chronology and sequence ordering conflict | ADDRESSED_DESIGN_ONLY | State Machine §Ordering; Ledger §Sequence allocation | DESIGN_ONLY | Verify all reads resolve state by highest valid sequence_number. |
| C-07 | Idempotency isolation requirement omitted | ADDRESSED_DESIGN_ONLY | Concurrency §Transaction isolation and idempotency | DESIGN_ONLY | Verify SERIALIZABLE transaction boundaries and whole-transaction retry with implementation tests. |

## Gap register

| ID | Source finding | Current status | V2.2 mapping | Evidence class | Remaining dependency / objective closure criterion |
|---|---|---|---|---|---|
| SR-01 | New authorization required after MERGE_FAILED | ADDRESSED_DESIGN_ONLY | State Machine; MA-T52 | DESIGN_ONLY | Verify no same-authorization retry path in implementation. |
| SR-02 | External checkpoint cadence and anchoring | ADDRESSED_DESIGN_ONLY | Ledger §Checkpoints | DESIGN_ONLY | Verify checkpoint publication, ancestry and recovery; performance remains unmeasured. |
| SR-03 | App-specific classification remains unknown | UNKNOWN_PENDING_EVIDENCE | GitHub Integration; RR-01/RR-12 | REPORTED + DESIGN_ONLY | Same evidence dependency as C-01; authoritative App identity/enforcement readback required. |
| SR-04 | Second verifier does not mitigate Owner compromise/collusion | ADDRESSED_DESIGN_ONLY | Threat Model §Owner compromise; Contract | DESIGN_ONLY | Verify operational separation; residual Owner/collusion risk remains. |
| SR-05 | Fencing token monotonicity | ADDRESSED_DESIGN_ONLY | Ledger §Fencing; MA-T19/MA-T80 | DESIGN_ONLY | Verify implementation rejects stale/reused tokens. |
| SR-06 | SERIALIZABLE required; retry whole transaction | ADDRESSED_DESIGN_ONLY | Concurrency §Transaction isolation; MA-T55/MA-T56/MA-T70 | DESIGN_ONLY | Verify isolation and retry behavior with actual tests. |
| SR-07 | Highest sequence_number resolves state | ADDRESSED_DESIGN_ONLY | State Machine §Ordering; Ledger | DESIGN_ONLY | Verify all state reads and conflict paths use authoritative sequence. |
| SR-08 | Owner unavailable can prolong quarantine | RESIDUAL_NOT_ACCEPTED | State Machine §Quarantine; RR-06 | DESIGN_ONLY | No Owner acceptance record supplied; obtain explicit scoped Owner risk decision or keep residual unaccepted. |
| SR-09 | Anchor outage disables authorization | RESIDUAL_NOT_ACCEPTED | Ledger §Anchor publishing; RR-03 | DESIGN_ONLY | Fail-closed availability trade-off has no separate Owner acceptance record; obtain one or keep unaccepted. |
| SR-10 | MERGED terminal; post-merge revoke audit-only | ADDRESSED_DESIGN_ONLY | State Machine §States; MA-T53 | DESIGN_ONLY | Verify immutable terminal handling in implementation. |
| SR-11 | Base-SHA race and external merge precondition | RESIDUAL_NOT_ACCEPTED | Contract §9; MA-T81; MA-T83; RR-14 | DESIGN_ONLY + OFFICIAL API DOCUMENTATION | Pre-readback mismatch must block request; post-readback race remains unprevented by documented GitHub API. No Owner risk-acceptance record supplied. |
| SR-12 | Compromised old key cannot authorize its replacement | ADDRESSED_DESIGN_ONLY | Cryptographic Protocol; MA-T45/MA-T60 | DESIGN_ONLY | Verify key lifecycle/recovery implementation and evidence. |
| SR-13 | RFC 8785 vectors and cross-implementation verification | UNKNOWN_PENDING_EVIDENCE | Cryptographic Protocol; RR-09 | DESIGN_ONLY | Publish vectors and obtain independent cross-implementation test evidence. |
| SR-14 | Queue OFF causes additional re-authorization as base changes | RESIDUAL_NOT_ACCEPTED | Residual Risk RR-07; MA-T07/MA-T81 | DESIGN_ONLY | Operational trade-off has no separate Owner acceptance record; obtain one or keep unaccepted. |
| SR-15 | Duplicate of C-07/SR-06 | ADDRESSED_DESIGN_ONLY | Concurrency §Transaction isolation; C-07/SR-06 consolidation | DESIGN_ONLY | Confirm no duplicate independent control is claimed; preserve traceability to C-07/SR-06. |
| SR-16 | Anchor re-check immediately before CONSUME | ADDRESSED_DESIGN_ONLY | Ledger §Anchor publishing and consumption; MA-T59 | DESIGN_ONLY | Verify exact-tip readback and fencing in implementation. |
| SR-17 | At most one active authorization per target tuple | ADDRESSED_DESIGN_ONLY | State Machine §Generations; MA-T51 | DESIGN_ONLY | Verify atomic supersede/generation uniqueness under concurrency. |
| SR-18 | Anchor rollback triggers Owner notification/quarantine | ADDRESSED_DESIGN_ONLY | Ledger §Rollback recovery; MA-T58/MA-T79 | DESIGN_ONLY | Verify recovery procedure, trusted checkpoint and Owner decision evidence. |

## Separate governance gates (not the C-01..C-07 contradiction namespace)

- C02 = OPEN_CRITICAL — preserved; separate evidence and decision record required.
- SC_07 = OPEN_CRITICAL — preserved; separate evidence and decision record required.

Do not confuse contradiction C-02 (sequence allocation) with governance gate C02. No matrix row is VERIFIED_CLOSED. The Owner's scoped waiver of an independent human reviewer does not close any technical finding or governance gate.

RR-15 (trusted time source and clock skew for authorization expiry) is tracked in the Residual Risk Register. It is OPEN and is not part of the C/SR identifier set.

## Governance / authorization boundary

LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; RELEASE_GATE=NO_GO; LAB_AUTHORIZATION=NOT_GRANTED; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DEPLOY_GO=NO; MIGRATION_GO=NO.

A status change to RESIDUAL_ACCEPTED_BY_OWNER or VERIFIED_CLOSED requires the evidence and decision record specified above. A documentation change, CI result, or Owner reviewer-waiver alone is insufficient.
