# R3E RECOVERY CONTRACT V2

DESIGN DRAFT — normative proposed requirements; no implementation or qualification claim. Both operational holds preserved. All requirements REGISTERED_DESIGN / NOT_RUN.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| RC-REQ-01 | Restore MUST activate independent holds before admission. | Restored permissive state remains held. | OD-R3E-32, CT-R3E-R1-04 |
| RC-REQ-02 | Recovery generation, barrier generation and trust epoch MUST be independent; recovery continuity outside restored DB. | Repeated restore cannot revive obsolete authority. | OD-R3E-33, CT-R3E-R1-05 |
| RC-REQ-03 | Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. | Record version, recovery target, measured RPO/RTO. | OD-R3E-04, OD-R3E-27 |
| RC-REQ-04 | Backup encryption and recoverable independent key custody require separate evidence. | Missing key fails closed. | CL-07 |
| RC-REQ-05 | Recovery state transitions MUST preserve incomplete and unknown states. | No admission from incomplete recovery. | GAP-07 |
| RC-REQ-06 | XID age MUST NOT determine financial validity. | Durable identity remains independent of XID lifetime. | OD-R3E-23 |


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
