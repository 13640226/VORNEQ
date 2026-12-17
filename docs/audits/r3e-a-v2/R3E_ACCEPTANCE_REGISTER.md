# R3-E-A-FINAL — Design Acceptance Register (draft; baseline wording accepted)

Owner scope approved 2026-12-17, PR #874 [scope](https://github.com/13640226/VORNEQ/pull/874#issuecomment-7797257240) and [authorization](https://github.com/13640226/VORNEQ/pull/874#issuecomment-7797257477). Baseline main `b45498271b1d56d6958331b64b7ec11587c4794d`, tree `f96a9ee7e0b20a5825c56a9c91997a409cc254bc`. **DRAFT: Owner accepted the baseline wording of all 36 requirements at the exact reviewed candidate, design only. Detailed decisions and proposal acceptance remain open. No implementation, qualification, merge or authority to operate.** All 36 execution dispositions NOT_RUN. The new acceptance register is intended to be the single current decision index; historical status snapshots remain unchanged.

## 1. Design freeze and evidence policy (owner-approved scope)

No R1-H. New findings go into the consolidated backlog below, with target stage. Reopening an accepted requirement requires a critical finding against that requirement, with explicit owner disposition. Design, execution, merge, deployment, historical source verification and current operational authority remain separate. Use only accepted requirements as normative implementation references; proposals may be cited as proposals in review/preparation. Maintain separate exact code, tree, harness, run/attempt, job and test identities; document skips and reasons. Evidence about an earlier candidate resides separately, never as self-qualification; no automatic evidence transfer; append-only policy is not proof of immutability. No qualification without admissible execution evidence.

## 2. Acceptance decision index (36/36)

36 existing definition texts and acceptance criteria are consolidated into exactly five active tables; the seven displaced residual rows and three session rows retain their historical source in the archived sections, and QR-REQ-01–04 already had texts in the prior register. The R1-G addendum remains a proposal. Consolidation preserved the existing wording. The owner has accepted precisely that baseline wording for design only; later changes to wording require separate owner disposition. This does not constitute implementation authorization. Historical snapshots are excluded from active-definition counts.

| Requirement | Current definition file | Review work | Elaboration | Owner baseline wording decision | Execution |
|---|---|---|---|---|---|
| FF-REQ-01 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| FF-REQ-02 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| FF-REQ-03 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| FF-REQ-04 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| FF-REQ-05 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| FF-REQ-06 | [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-01 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-02 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-03 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-04 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-05 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-06 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | EVIDENCE | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| QR-REQ-07 | [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) | EVIDENCE | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-01 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-02 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | OWNER_DECISION | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-03 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-04 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-05 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-06 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| RC-REQ-07 | [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-01 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-02 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | OWNER_DECISION | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-03 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-04 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | OWNER_DECISION | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-05 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | EVIDENCE | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-06 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | OWNER_DECISION | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-07 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | OWNER_DECISION | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-08 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TE-REQ-09 | [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) | OWNER_DECISION | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-01 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-02 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-03 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-04 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | IMPLEMENTATION_FUTURE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-05 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | WORDING | BASELINE_DESIGN | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-06 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | WORDING | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |
| TI-REQ-07 | [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) | EVIDENCE | PROPOSED_R1G | ACCEPTED_BASELINE_DESIGN | NOT_RUN |

**Owner disposition (2026-12-17): ACCEPTED_BASELINE_DESIGN = 36/36.** Exact accepted candidate `77c3f0f2dea0e266913b6a4b53ece0dfeff8f59b`, raw tree `887b87527af42e8261e0238a97a475621e52b7d6`; [owner decision recorded on PR #875](https://github.com/13640226/VORNEQ/pull/875#issuecomment-7798133178). Explicit conversation response: «متن پایه ۳۶ الزام را فقط در سطح طراحی می‌پذیرم؛ شش تصمیم باز و ۲۴ پیشنهاد تفصیلی همچنان مشروط/در انتظار بررسی بمانند». The assistant recorded this response on behalf of the owner; it is not a cryptographically signed owner declaration or a merge authorization.

Accepted wording is exactly the five source blobs below; the decision remains tied to that immutable content, not future changes of wording. No new implementation acceptance is asserted.

| Contract definition file | Accepted source blob SHA |
|---|---|
| R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md | `695fadc24c6fb9231565d7f0aa755847b5a68fac` |
| R3E_FINANCIAL_FINALITY_CONTRACT_V2.md | `a929dc3ce4600a4f435857d850503fc946116fdd` |
| R3E_RECOVERY_CONTRACT_V2.md | `0f508b810d03832b298833680cc6379ac8864d86` |
| R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md | `c4fd6dac51ef582f334fa52e1f691dbacedcd861` |
| R3E_QUALIFICATION_REGISTER_V2.md | `bd9573220d69bd5fde9019dc4184627b5a69ca16` |

24 R1-G elaborations remain PROPOSED / PENDING (12 rows have baseline design only). Six design directions now accepted separately; evidence-dependent details and actual TSA selection remain conditional. EXECUTION_QUALIFIED = 0/36, all execution dispositions NOT_RUN. No provider selection, operational keys or paid service authorized.

### Owner-approved architectural directions (6/6, design only)

Reviewed candidate `2bf72783ec4ad5ebaa3ca5f3fee84f5978801890`, raw tree `c89c0aeaddeef3f30271c351376b8dc50f96bbf2`; [explicit owner decision recorded](https://github.com/13640226/VORNEQ/pull/875#issuecomment-7798596258). Owner's conversation response: «بله؛ هر شش جهت‌گیری را در سطح طراحی تصویب می‌کنم و جزئیات وابسته به شواهد و انتخاب TSA واقعی همچنان مشروط بمانند». The assistant recorded this response on behalf of the owner; not a cryptographically signed owner declaration. These are approved design directions, not complete implementation specifications, not blanket acceptance of any of the 24 elaboration proposals and not permission to merge or operate.

| Requirement | Owner direction (ACCEPTED_DIRECTION_DESIGN) | Conditional detail / evidence |
|---|---|---|
| TE-REQ-02 | Externally governed Head with two separately administered domains; not organizational independence. | Actual authority and custody arrangement require separate evidence and authorization. |
| TE-REQ-04 | Offline Root custody policy with two locations and independent recovery/revocation policy; no key generation. | Detailed custody controls, recovery evidence and any operational key action remain separate. |
| TE-REQ-06 | 300 seconds is a provisional LAB hypothesis for age of confirmed Head against authenticated time and documented uncertainty; not a production target. | Calibration, authenticated-time source and acceptable uncertainty remain evidence-dependent; no measurement claimed. |
| TE-REQ-07 | Second offline evidence custody; preserve evidence pending explicit retention/deletion disposition. | Actual custody location, access and retention/deletion decision require separate review. |
| TE-REQ-09 | Replaceable no-cost TSA design. | Actual provider selection, availability, use and any spending approval remain separate; no service chosen or invoked. |
| RC-REQ-02 | Independent Recovery, Barrier and Trust generations; restore changes Recovery and Barrier; Trust Epoch changes only on Root change; obsolete authorization does not regain validity. | Detailed implementation and execution evidence remain pending; no state or control change authorized. |

DIRECTION_DESIGN_ACCEPTED = 6/6; evidence-dependent decisions and real TSA selection are explicitly conditional. 24/24 elaboration proposals remain pending as elaborations. No implementation, deployment, live migration/restore, paid calls, key generation or control change authorized.

## 3. Owner governance decision index (43/43)

OD-01–36 are preserved as reported design approvals in the historical register, not new approvals of detailed final normative text. The owner expressly accepted OD-37–43 in the 2026-12-17 approval linked above, with ChatGPT's scope corrections. Acceptance here is of governance and design scope only. No operative authority is conveyed.

| Decision | Registered subject | Disposition |
|---|---|---|
| OD-R3E-01 | External verifiable anchor — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-02 | Versioned canonical serialization — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-03 | Financial finality vector — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-04 | Native PITR LAB — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-05 | Provider-neutral evidence storage — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-06 | Durable operation identity and recovery generation — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-07 | Linear chain and fork handling — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-08 | Historical and current policy — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-09 | Backup encryption and key custody — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-10 | Measured RPO/RTO — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-11 | Historical stage structure — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-12 | External anchor terminology — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-13 | Actual tenant architecture — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-14 | Offline root and recovery policy — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-15 | Separate evidence failure domains — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-16 | Replaceable TSA without unauthorized expenditure — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-17 | Restore preserves holds and invalidates obsolete authority — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-18 | Historical serialization and new JCS — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-19 | Exact PostgreSQL environment — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-20 | Residual risk register — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-21 | No automatic retry for unresolved outcomes — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-22 | 300s provisional LAB freshness only — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-23 | No fixed XID financial threshold — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-24 | Operation-level obligation reconciliation — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-25 | Externally verifiable recovery continuity — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-26 | Hold on identity conflicts — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-27 | PG18.7 native LAB; separate production qualification — owner-approved design in conversation; repository qualification pending. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-28 | Preliminary documentation merge only. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-29 | Separate evidence registration; append-only policy is not immutability proof. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-30 | Normative requirements with acceptance criteria. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-31 | Witness-first plus independent obligation coverage. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-32 | Restore activates independent holds before admission. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-33 | Separate recovery generation, barrier generation and trust epoch. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-34 | Classify actual administrative separation; no organizational independence claim. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-35 | Separate exact code identity from test harness identity. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-36 | Expected-head merge and post-merge tree verification. REGISTERED_DESIGN; owner approval 2026-12-17. | PRIOR_DESIGN_APPROVAL_RECORDED; final specification pending |
| OD-R3E-37 | OPTION B for exact head fd305a06… and tree f96a9ee7… only; preliminary documentation merge performed via repository authorization. No transfer to another PR. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-38 | Design freeze after #874, consolidated findings backlog, reopening accepted requirement only for critical substantiated finding and owner disposition. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-39 | Bounded search for historical sources, followed by separate explicit SOURCE_UNAVAILABLE_ACCEPTED disposition for remaining sources without reconstruction. Approval of procedure does not itself accept all 66 missing sources as unavailable. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-40 | Conditional D2-14 deferral only if R3-E-B does not handle tenant/identity data, with hard qualification gate before R3-E-D; deferral invalidated if scope changes. D2-01–13 remain mandatory before R3-E-B. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-41 | One authoritative acceptance index; only accepted requirements used as normative implementation requirements. Proposed material remains citeable as proposed for review. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-42 | Separate design maturity and execution maturity dimensions; unknown facts remain unknown; independence type explicit. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |
| OD-R3E-43 | Read-only runtime hold readback approved; no changes, deploys or requests that create operational authority. Unknown effective flag values remain unknown. | OWNER_ACCEPTED_SCOPE; 2026-12-17 |

## 4. Historical source disposition (141 pre-existing IDs)

All source associations are deliberately conservative ASSOCIATED_WITH pending source-level review. This table preserves the original 141 IDs and R1-F target associations; it does not claim fusion, derivation or split validation. Owner decisions can be traced to the separate decision index. CL-01–10: the owner-provided Claude R1-G review reports the author confirmed the paraphrases; attribution is conversation-reported, not independently authenticated original artifact. The 66 CF/CT originals remain SOURCE_REQUIRED. The bounded-search procedure was accepted, but SOURCE_UNAVAILABLE_ACCEPTED itself still requires an explicit final disposition. No reconstructed text.

| Historical ID | Prior target | Relation | Prior disposition |
|---|---|---|---|
| OD-R3E-01 | TE-REQ-01/02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-02 | TE-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-03 | FF-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-04 | RC-REQ-03/07 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-05 | TE-REQ-07 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-06 | FF-REQ-01; RC-REQ-02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-07 | TE-REQ-02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-08 | TE-REQ-08 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-09 | RC-REQ-04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-10 | RC-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-11 | QR-REQ-01/04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-12 | TE-REQ-01/02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-13 | TI-REQ-01 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-14 | TE-REQ-04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-15 | TE-REQ-05/07 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-16 | TE-REQ-09 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-17 | RC-REQ-01; TI-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-18 | TE-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-19 | RC-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-20 | QR-REQ-05 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-21 | FF-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-22 | TE-REQ-06 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-23 | RC-REQ-06 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-24 | FF-REQ-01/02/05 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-25 | RC-REQ-02; TE-REQ-02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-26 | TI-REQ-02/04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-27 | RC-REQ-03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-28 | QR-REQ-03/06 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-29 | TE-REQ-07; QR-REQ-02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-30 | QR-REQ-01/03 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-31 | FF-REQ-02 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-32 | RC-REQ-01 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-33 | RC-REQ-02; TE-REQ-04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-34 | TE-REQ-05 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-35 | QR-REQ-02/04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| OD-R3E-36 | QR-REQ-06/07 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| CF-R3E-01 | TE-REQ-01/02/05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-02 | RC-REQ-03/07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-03 | RC-REQ-06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-04 | FF-REQ-01/03/04/05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-05 | TE-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-06 | RC-REQ-01/05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-07 | TE-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-08 | TE-REQ-08 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-09 | TE-REQ-07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-10 | QR-REQ-02/04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-11 | TI-REQ-01/02/04/06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-12 | RC-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-13 | RC-REQ-05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-14 | RC-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3E-15 | QR-REQ-02/03/04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-01 | TE-REQ-01/02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-02 | TE-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-03 | RC-REQ-03/07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-04 | TI-REQ-02; FF-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-05 | FF-REQ-03/04/05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-06 | TE-REQ-07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-07 | TE-REQ-08 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-08 | FF-REQ-06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-09 | RC-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-10 | QR-REQ-02/03/07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CL-01 | TE-REQ-01/02 | ASSOCIATED_WITH | PARTIAL |
| CL-02 | RC-REQ-01 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| CL-03 | FF-REQ-01/02/04/05 | ASSOCIATED_WITH | PARTIAL |
| CL-04 | QR-REQ-01; component inventory | ASSOCIATED_WITH | PARTIAL |
| CL-05 | TE-REQ-04 | ASSOCIATED_WITH | PARTIAL |
| CL-06 | TE-REQ-03 | ASSOCIATED_WITH | PARTIAL |
| CL-07 | RC-REQ-04 | ASSOCIATED_WITH | REGISTERED_DESIGN |
| CL-08 | TI-REQ-02/03/05/07 | ASSOCIATED_WITH | PARTIAL |
| CL-09 | RC-REQ-03; QR-REQ-05 | ASSOCIATED_WITH | PARTIAL |
| CL-10 | TE-REQ-02/08; RC-REQ-07 | ASSOCIATED_WITH | PARTIAL |
| CF-R3D2-01 | QR-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-02 | TE-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-03 | FF-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-04 | FF-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-05 | RC-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-06 | RC-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-07 | TE-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-08 | RC-REQ-06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-09 | TI-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-10 | RC-REQ-05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CF-R3D2-11 | QR-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-01 | QR-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-02 | FF-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-03 | RC-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-04 | TE-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-05 | FF-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-06 | RC-REQ-06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-07 | RC-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-08 | TI-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-09 | RC-REQ-05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3D2-10 | QR-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-01 | TE-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-02 | TE-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-03 | FF-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-04 | FF-REQ-05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-05 | RC-REQ-07 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-06 | TE-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-07 | TI-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-08 | RC-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-09 | RC-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-A-10 | RC-REQ-03 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-01 | TE-REQ-02/05 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-02 | FF-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-03 | FF-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-04 | RC-REQ-01 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-05 | TE-REQ-04; RC-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-06 | TE-REQ-04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-07 | TI-REQ-02/04 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-08 | QR-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-09 | TE-REQ-07; QR-REQ-02 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| CT-R3E-R1-10 | QR-REQ-03/06 | ASSOCIATED_WITH | SOURCE_REQUIRED |
| GAP-01 | QR-REQ-01/03 | ASSOCIATED_WITH | PARTIAL |
| GAP-02 | TE-REQ-01/02 | ASSOCIATED_WITH | PARTIAL |
| GAP-03 | FF-REQ-01/02/05 | ASSOCIATED_WITH | PARTIAL |
| GAP-04 | RC-REQ-02 | ASSOCIATED_WITH | PARTIAL |
| GAP-05 | RC-REQ-01 | ASSOCIATED_WITH | PARTIAL |
| GAP-06 | TE-REQ-04 | ASSOCIATED_WITH | PARTIAL |
| GAP-07 | RC-REQ-05 | ASSOCIATED_WITH | PARTIAL |
| GAP-08 | TI-REQ-01/02/04/07 | ASSOCIATED_WITH | PARTIAL |
| GAP-09 | TE-REQ-01/06 | ASSOCIATED_WITH | PARTIAL |
| GAP-10 | QR-REQ-01 | ASSOCIATED_WITH | PARTIAL |
| GAP-11 | QR-REQ-03/06 | ASSOCIATED_WITH | PARTIAL |
| GAP-12 | QR-REQ-02/04 | ASSOCIATED_WITH | PARTIAL |
| GAP-13 | TE-REQ-06 | ASSOCIATED_WITH | PARTIAL |
| GAP-14 | QR-REQ-01 | ASSOCIATED_WITH | PARTIAL |
| RR-01 | TE-REQ-02 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-02 | FF-REQ-02/05 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-03 | RC-REQ-01 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-04 | QR-REQ-02/04 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-05 | TE-REQ-04 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-06 | RC-REQ-04 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-07 | TI-REQ-02/03/04/05/07 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-08 | QR-REQ-01/03 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-09 | QR-REQ-03/06 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-10 | QR-REQ-01 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-11 | RC-REQ-03; QR-REQ-05 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-12 | TE-REQ-05/07 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-13 | TE-REQ-05 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-14 | FF-REQ-06 | ASSOCIATED_WITH | OPEN / NOT_RUN |
| RR-15 | RC-REQ-01; QR-REQ-03 | ASSOCIATED_WITH | OPEN / NOT_RUN |

## 5. Consolidated review backlog

All findings retained as source-reported review entries, not execution evidence. No automatic closure. The findings below follow the Design Freeze approved in OD-38.

| Finding | Disposition / target |
|---|---|
| DS-R3E-V2-01 | Source association and bounded search; R3-E-A-FINAL |
| DS-R3E-V2-02 | Acceptance status; R3-E-A-FINAL |
| DS-R3E-V2-03 | Provisional freshness, measured future LAB; R3-E-B |
| DS-R3E-V2-04 | Durable identity definition; R3-E-A-FINAL |
| DS-R3E-V2-05 | Generation lifecycle policy; R3-E-A-FINAL |
| DS-R3E-V2-06 | Native target version evidence; R3-E-C |
| DS-R3E-V2-07 | Runtime read-only readback; partial / effective values UNKNOWN |
| DS-R3E-V2-08 | Parent qualification; R3-D-R2 |
| DS-R3E-V2-09 | Two-axis assessment; R3-E-A-FINAL (OD-42 accepted taxonomy direction, each assessed value pending) |
| DS-R3E-V2-10 | Evidence policy now proposed in section 1; acceptance/enforcement separate |
| CT-R3E-G-01 | Correct job counts (14 success, one expected skip); prior evidence |
| CT-R3E-G-02 | Missing sources not proved irrevocably lost |
| CT-R3E-G-03 | Association not fusion |
| CT-R3E-G-04 | Separate supplied Claude review from unavailable originals |
| CT-R3E-G-05 | Preserve unaccepted detailed wording |
| CT-R3E-G-06 | Preliminary docs risk retained |
| CT-R3E-G-07 | Separate D2-14 bounded deferral decision OD-40 |
| CT-R3E-G-08 | Separate time attestation, access rules, and independence |
| CT-R3E-G-09 | Preserve R3-E-A-FINAL and approved dependencies |
| CT-R3E-G-10 | Formal merge authorization verified for #874; not transferable |
| CL-R3E-G-01 | Existing QR-REQ-01–04 text and criteria relocated into the canonical QR table; structural correction complete, owner decision pending |
| CL-R3E-G-02 | Identity inventory incomplete; partial source correction, exhaustive review remains R3-E-A-FINAL |
| CL-R3E-G-03 | 36 current definitions consolidated in five canonical tables; historical snapshots explicitly non-authoritative |
| CL-R3E-G-04 | Active contract headers point to this sole current decision index; historical status statements remain snapshots, not current decisions |
| CL-R3E-G-05 | Provider cost-path coverage needs source evidence and separate qualification; R3-E-D |
| CL-R3E-G-06 | Separate execution outcome, review and authority; R3-E-C design review |
| CL-R3E-G-07 | Author-reported missing nuances require explicit source disposition; R3-E-A-FINAL |
| CL-R3E-G-08 | Design freeze approved OD-38; no recurring R1-H series |
| CL-R3E-G-09 | OD-28–36 previously owner-approved in conversation; final precise wording acceptance distinct |
| CL-R3E-G-10 | R1-C partial (67 table rows); all 141 associations indexed here and R1-F |

Existing RR-01–15 remain open. New RR-16 (identity inventory completeness) and RR-17 (reported cost-path coverage gap) are added as OPEN / PROPOSED_RISK entries, the latter requires independent source evidence. Their inclusion does not assert an observed runtime defect. No risk silently closed.

## 6. D2 and runtime evidence gates

PR #872 read-only GitHub observation: parent `ee66faa0a80fc3556bb480171172551e9fd8a687`, tree `091ed11a2be8f12daf685b1dcfdcf7781e975dcf`, open draft. Nine historical successful workflows on that parent are predecessor evidence only, not new native D2 execution. D2-01 parent identity readback VERIFIED, full D2 control qualification pending; D2-02–14 native qualification NOT_RUN as this stage. Harness, run, individual test identity and control evidence must be separately reviewed. OD-40 applies only within its explicit boundary; R3-E-B remains BLOCKED until all required gates qualified. See [independent parent evidence readback](evidence/r3d2-parent-ee66faa0-readback.md) for verified historical run/job counts, stale preview and outstanding evidence gates. Additional [exact parent run/attempt readback](evidence/r3d2-parent-ee66faa0-run-attempt-readback.md) distinguishes historical workflow results, rerun attempts, and authorization-evaluator metadata. [Static workflow identity reconciliation](evidence/r3d2-parent-ee66faa0-workflow-identity.md) binds historical run-reported workflow paths to the exact parent Git tree. It does not establish executed harness/test identity or independent D2 execution. No fresh native D2 execution or qualified control. No workflow changed or dispatched here.

Runtime read-only evidence: see [snapshot](evidence/runtime-hold-readback-20261217.md). Control-plane metadata readable; effective hold flag values not exposed. No proof of released or active financial hold. No control changes; report any verified released hold immediately and do not correct it in this stage.

## 7. Remaining exit criteria (not attained)

- Canonical definitions consolidated (36/36); exact baseline wording accepted at the recorded candidate (36/36, design only). Six architectural directions accepted at design level; evidence-dependent detail, actual TSA selection and 24 proposed elaborations remain pending/conditional; R3-E-A-FINAL not closed.
- Complete or disposition sources without fabricated text; final source-unavailability declaration separate.
- Complete identity inventory; current patch is partial.
- PR #875 prior reviewed head CI completed: [candidate evidence](evidence/77c3f0f2dea0e266913b6a4b53ece0dfeff8f59b.md). Latest reviewed head before this registration also completed: [exact candidate evidence](evidence/2bf72783ec4ad5ebaa3ca5f3fee84f5978801890.md). Neither result transfers to this later commit; current-head checks require fresh readback.
- #874 post-merge push CI readback complete: [completion evidence](evidence/b45498271b1d56d6958331b64b7ec11587c4794d-completed.md). This is documentation-regression evidence, not execution qualification.
- Review all 17 risk dispositions (15 prior, 2 proposed additions).
- Separate exact-head owner approval and protected checks for this future documentation PR. No #874 authorization transfer.
- No execution or operational qualification claim.

LIVE_RELEASE_HOLD = PRESERVED (policy; effective runtime value UNKNOWN)
FINANCIAL_OPERATIONAL_HOLD = PRESERVED (policy; effective runtime value UNKNOWN)
SECURITY_CONTROLS = NO_CHANGE
FINANCIAL_CONTROLS = NO_CHANGE
R3-E-B = BLOCKED
FINAL_OPERATIONAL_DECISION = NO_GO
