# R3E TRUST AND EVIDENCE CONTRACT V2

DESIGN DRAFT — proposed normative wording. See [R3E_ACCEPTANCE_REGISTER.md](R3E_ACCEPTANCE_REGISTER.md) for the sole current acceptance and execution status. This document grants no authority to operate.

| Requirement | MUST / MUST NOT | Acceptance criterion | Origin |
|---|---|---|---|
| TE-REQ-01 | Separate historical attestation, current time uncertainty and latest-head continuity. | Each predicate has independent result; stale signed head rejected. | CL-01, CT-R3E-R1-01 |
| TE-REQ-02 | Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. | Synthetic stale/fork/unavailable cases hold. | GAP-02, OD-R3E-34 |
| TE-REQ-03 | Version historical serialization separately from JCS; exact large integers use decimal strings. | Cross-language canonical vectors match. | CL-06, OD-R3E-18 |
| TE-REQ-04 | Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. | Historical verification and revoked-key cases distinguished. | CL-05, CT-R3E-R1-05, CT-R3E-R1-06 |
| TE-REQ-05 | Classify actual administrative and organizational independence separately; no assumption from two stores. | Inventory documents shared failure domains. | OD-R3E-34 |
| TE-REQ-06 | 300 seconds is provisional LAB parameter only; define measured quantity before use. | No latest-head claim based solely on timestamp. | OD-R3E-22 |
| TE-REQ-07 | Provider-neutral evidence manifest and independently assessed custody; retention and access policy explicit. | Synthetic missing or altered evidence remains unqualified. | OD-R3E-05/15/29; R1-D residual register (Evidence custody) |
| TE-REQ-08 | Bind historical policy version and separately evaluate current policy; historical validity does not grant current authority. | Historical valid/current denied case remains denied. | OD-R3E-08; R1-D residual register (Policy versioning) |
| TE-REQ-09 | Timestamp provider replaceable through versioned verification contract; no unauthorized expenditure or latest-head inference. | Synthetic alternate provider and unavailable timestamp cases classified separately. | OD-R3E-16; R1-D residual register (TSA substitution) |

Related historical proposal: [R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). The addendum is not an authoritative definition or acceptance decision.
