# R3E FINANCIAL FINALITY CONTRACT V2

DESIGN DRAFT — proposed normative wording. See [R3E_ACCEPTANCE_REGISTER.md](R3E_ACCEPTANCE_REGISTER.md) for the sole current acceptance and execution status. This document grants no authority to operate.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| FF-REQ-01 | Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. | Disjoint 100 and 80 obligations reconcile to 180. | OD-R3E-24 |
| FF-REQ-02 | Require prior externally witnessed intent and independent coverage evidence for authorized cost-bearing paths. | Missing coverage retains hold. | OD-R3E-31, CT-R3E-R1-02 |
| FF-REQ-03 | Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. | Unknown case cannot release authority. | OD-R3E-03, OD-R3E-21 |
| FF-REQ-04 | MATCH alone MUST NOT release budget; require finality, policy and authorization. | Matched but unauthorized case retains hold. | CT-R3E-R1-03 |
| FF-REQ-05 | Preserve reserved, finalized, uncertain and safety reserve semantics; aggregate counter supplementary. | Restore cannot increase available budget without valid reconciliation. | CL-03 |
| FF-REQ-06 | Record provider reconciliation capability; absent evidence remains unknown. | Missing capability does not imply execution outcome. | CT-08 |

Related historical proposal: [R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). The addendum is not an authoritative definition or acceptance decision.
