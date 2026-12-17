# R3E TRUST AND EVIDENCE CONTRACT V2

DESIGN DRAFT — normative proposed requirements; no implementation or qualification claim. Both operational holds preserved. All requirements REGISTERED_DESIGN / NOT_RUN.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| TE-REQ-01 | Separate historical attestation, current time uncertainty and latest-head continuity. | Each predicate has independent result; stale signed head rejected. | CL-01, CT-R3E-R1-01 |
| TE-REQ-02 | Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. | Synthetic stale/fork/unavailable cases hold. | GAP-02, OD-R3E-34 |
| TE-REQ-03 | Version historical serialization separately from JCS; exact large integers use decimal strings. | Cross-language canonical vectors match. | CL-06, OD-R3E-18 |
| TE-REQ-04 | Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. | Historical verification and revoked-key cases distinguished. | CL-05, CT-R3E-R1-05, CT-R3E-R1-06 |
| TE-REQ-05 | Classify actual administrative and organizational independence separately; no assumption from two stores. | Inventory documents shared failure domains. | OD-R3E-34 |
| TE-REQ-06 | 300 seconds is provisional LAB parameter only; define measured quantity before use. | No latest-head claim based solely on timestamp. | OD-R3E-22 |


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
