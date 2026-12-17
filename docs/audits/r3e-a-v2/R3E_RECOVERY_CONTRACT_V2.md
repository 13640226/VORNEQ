# R3E RECOVERY CONTRACT V2

DESIGN DRAFT — proposed normative wording. See [R3E_ACCEPTANCE_REGISTER.md](R3E_ACCEPTANCE_REGISTER.md) for the sole current acceptance and execution status. This document grants no authority to operate.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| RC-REQ-01 | Restore MUST activate independent holds before admission. | Restored permissive state remains held. | OD-R3E-32, CT-R3E-R1-04 |
| RC-REQ-02 | Recovery generation, barrier generation and trust epoch MUST be independent; recovery continuity outside restored DB. | Repeated restore cannot revive obsolete authority. | OD-R3E-33, CT-R3E-R1-05 |
| RC-REQ-03 | Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. | Record version, recovery target, measured RPO/RTO. | OD-R3E-04, OD-R3E-27 |
| RC-REQ-04 | Backup encryption and recoverable independent key custody require separate evidence. | Missing key fails closed. | CL-07 |
| RC-REQ-05 | Recovery state transitions MUST preserve incomplete and unknown states. | No admission from incomplete recovery. | GAP-07 |
| RC-REQ-06 | XID age MUST NOT determine financial validity. | Durable identity remains independent of XID lifetime. | OD-R3E-23 |
| RC-REQ-07 | Bind recovery target and observed recovery evidence to database identity, timeline and manifest; no LSN-only equivalence. | Synthetic mismatched timeline or manifest cannot qualify restore. | CT-R3E-A-05; R1-D residual register (Recovery LSN) |

Related historical proposal: [R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). The addendum is not an authoritative definition or acceptance decision.
