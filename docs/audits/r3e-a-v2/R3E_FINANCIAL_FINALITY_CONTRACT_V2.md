# R3E FINANCIAL FINALITY CONTRACT V2

DESIGN DRAFT — normative proposed requirements; no implementation or qualification claim. Both operational holds preserved. All requirements REGISTERED_DESIGN / NOT_RUN.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| FF-REQ-01 | Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. | Disjoint 100 and 80 obligations reconcile to 180. | OD-R3E-24 |
| FF-REQ-02 | Require prior externally witnessed intent and independent coverage evidence for authorized cost-bearing paths. | Missing coverage retains hold. | OD-R3E-31, CT-R3E-R1-02 |
| FF-REQ-03 | Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. | Unknown case cannot release authority. | OD-R3E-03, OD-R3E-21 |
| FF-REQ-04 | MATCH alone MUST NOT release budget; require finality, policy and authorization. | Matched but unauthorized case retains hold. | CT-R3E-R1-03 |
| FF-REQ-05 | Preserve reserved, finalized, uncertain and safety reserve semantics; aggregate counter supplementary. | Restore cannot increase available budget without valid reconciliation. | CL-03 |
| FF-REQ-06 | Record provider reconciliation capability; absent evidence remains unknown. | Missing capability does not imply execution outcome. | CT-08 |


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
