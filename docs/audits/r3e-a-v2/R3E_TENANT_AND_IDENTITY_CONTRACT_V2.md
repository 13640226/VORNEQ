# R3E TENANT AND IDENTITY CONTRACT V2

DESIGN DRAFT — proposed normative wording. See [R3E_ACCEPTANCE_REGISTER.md](R3E_ACCEPTANCE_REGISTER.md) for the sole current acceptance and execution status. This document grants no authority to operate.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| TI-REQ-01 | Inventory actual identity, ownership, session, token and deletion mechanisms before implementation. | Inventory maps each mechanism to source and lifecycle. | CL-08 |
| TI-REQ-02 | Separate business identity from database keys; prevent restored identity collisions. | Synthetic collision retains hold. | CT-R3E-R1-07 |
| TI-REQ-03 | Obsolete sessions and authorizations MUST NOT revive after restore. | Revoked identity remains unauthorized. | OD-R3E-26 |
| TI-REQ-04 | Ownership and deletion continuity require evidence beyond orphan detection. | Unresolved ownership or deletion conflict retains hold. | GAP-08 |
| TI-REQ-05 | Restored session state MUST NOT itself authorize admission. Require independently established current identity and revocation continuity. | synthetic revoked and expired session cases remain denied after restore. | R1-B session and ownership lifecycle |
| TI-REQ-06 | Account linking, deletion and ownership transitions MUST retain distinct lifecycle evidence; unresolved conflicts retain hold. | synthetic ownership transfer and deleted identity cases cannot regain authority without valid current evidence. | R1-B session and ownership lifecycle |
| TI-REQ-07 | Inventory session backend, expiry, logout semantics and token classes before implementation; distinguish policy from runtime evidence. | complete source-to-lifecycle mapping with explicit unknowns. | R1-B session and ownership lifecycle |

Related historical proposal: [R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). The addendum is not an authoritative definition or acceptance decision.
