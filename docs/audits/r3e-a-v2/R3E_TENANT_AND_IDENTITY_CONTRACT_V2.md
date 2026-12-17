# R3E TENANT AND IDENTITY CONTRACT V2

DESIGN DRAFT — normative proposed requirements; no implementation or qualification claim. Both operational holds preserved. All requirements REGISTERED_DESIGN / NOT_RUN.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| TI-REQ-01 | Inventory actual identity, ownership, session, token and deletion mechanisms before implementation. | Inventory maps each mechanism to source and lifecycle. | CL-08 |
| TI-REQ-02 | Separate business identity from database keys; prevent restored identity collisions. | Synthetic collision retains hold. | CT-R3E-R1-07 |
| TI-REQ-03 | Obsolete sessions and authorizations MUST NOT revive after restore. | Revoked identity remains unauthorized. | OD-R3E-26 |
| TI-REQ-04 | Ownership and deletion continuity require evidence beyond orphan detection. | Unresolved ownership or deletion conflict retains hold. | GAP-08 |


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
