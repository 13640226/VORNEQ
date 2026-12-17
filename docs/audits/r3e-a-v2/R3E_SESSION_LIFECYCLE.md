# Session and ownership lifecycle — R1-B

**HISTORICAL SNAPSHOT ONLY.** Original registration text below is preserved for traceability, not an active requirement definition or current status source. Current proposed definitions: [Tenant and Identity](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md). Current decision and execution status: [Acceptance Register](R3E_ACCEPTANCE_REGISTER.md).

Pinned parent 0fe59494c29042c4385be85f552ac8d0656ffe5f. Source inventory, not runtime qualification.

- config/settings.py — 1980858244a2aedc7f2cca2bf4db0e45e75bc84c
- templates/account/logout.html — 19ec83eff595769b3231fa6e87ff10cd6262d5c2
- docs/adr/015-social-auth-and-account-linking-policy.md — fa2d366afe3513406de38064b49abdd6627765aa
- docs/OPS06B2C_IDENTITY_EVIDENCE_HARDENING.md — a19cf8801d6c6c2ce1608a1732614a507390ecee

TI-REQ-05: Restored session state MUST NOT itself authorize admission. Require independently established current identity and revocation continuity. Acceptance: synthetic revoked and expired session cases remain denied after restore.

TI-REQ-06: Account linking, deletion and ownership transitions MUST retain distinct lifecycle evidence; unresolved conflicts retain hold. Acceptance: synthetic ownership transfer and deleted identity cases cannot regain authority without valid current evidence.

TI-REQ-07: Inventory session backend, expiry, logout semantics and token classes before implementation; distinguish policy from runtime evidence. Acceptance: complete source-to-lifecycle mapping with explicit unknowns.

All requirements NOT_RUN. Complete token class inventory and native evidence pending. Both holds preserved; NO_GO.


R1-G proposed elaboration and reviewable acceptance-evidence criteria for the relevant PARTIAL requirements are recorded in [the R1-G design addendum](R3E_RESIDUAL_SEMANTIC_ELABORATION_R1G.md). This is a proposal, not accepted implementation or execution evidence; all requirements remain NOT_RUN and both holds preserved as policy.
