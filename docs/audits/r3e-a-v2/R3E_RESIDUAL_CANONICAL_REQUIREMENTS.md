# Residual canonical requirements — R1-D

**HISTORICAL SNAPSHOT ONLY.** Original registration text below is preserved for traceability, not an active requirement definition or current status source. Current proposed definitions: [Trust](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md), [Recovery](R3E_RECOVERY_CONTRACT_V2.md), [Qualification](R3E_QUALIFICATION_REGISTER_V2.md). Current decision and execution status: [Acceptance Register](R3E_ACCEPTANCE_REGISTER.md).

Design draft; all NOT_RUN. Supplements existing contracts without replacing historical records.

| ID | Scope | Requirement | Acceptance | Origin |
|---|---|---|---|---|
| TE-REQ-07 | Evidence custody | Provider-neutral evidence manifest and independently assessed custody; retention and access policy explicit. | Synthetic missing or altered evidence remains unqualified. | OD-R3E-05/15/29 |
| TE-REQ-08 | Policy versioning | Bind historical policy version and separately evaluate current policy; historical validity does not grant current authority. | Historical valid/current denied case remains denied. | OD-R3E-08 |
| TE-REQ-09 | TSA substitution | Timestamp provider replaceable through versioned verification contract; no unauthorized expenditure or latest-head inference. | Synthetic alternate provider and unavailable timestamp cases classified separately. | OD-R3E-16 |
| QR-REQ-05 | Residual risk | Maintain explicit risk owner, evidence, disposition and unresolved status; no silent closure. | Every open risk has disposition and blocks dependent qualification where applicable. | OD-R3E-20 |
| RC-REQ-07 | Recovery LSN | Bind recovery target and observed recovery evidence to database identity, timeline and manifest; no LSN-only equivalence. | Synthetic mismatched timeline or manifest cannot qualify restore. | CT-R3E-A-05 |
| QR-REQ-06 | Expected-head merge | Require owner authorization bound to exact candidate and repository checks; no bypass. | Changed head or failed required check prevents merge. | OD-R3E-36 |
| QR-REQ-07 | Exact tree readback | Compare independently retrieved candidate and post-merge tree identities; zero file diff is supplementary only. | Missing raw tree evidence explicitly remains unverified. | OD-R3E-36 |

Historical matrix GAP-storage → TE-REQ-07; GAP-policy → TE-REQ-08; GAP-TSA → TE-REQ-09; GAP-risk → QR-REQ-05; GAP-LSN → RC-REQ-07; GAP-merge → QR-REQ-06/07. Original source verification remains pending. Both holds preserved; NO_GO.


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
