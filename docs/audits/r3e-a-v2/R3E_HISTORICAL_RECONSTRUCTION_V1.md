# R3-E-A-FINAL-R1-A — Historical semantic reconstruction

Derived analysis only, not recovered original text, not attributed to historical reviewers. All 66 originals remain SOURCE_REQUIRED; execution NOT_RUN. No new normative requirements or operational authority. The following entries are contract-based reconstructions, not evidence of original intent. Identical mappings intentionally share semantics.

Source candidate: `84466880061aa9514d12e823c39b9de51c312551`; acceptance register blob `17b93851415ce58a2b89a42ecda9e10f2c9451c1`.

## CF-R3E-01

Recorded association: TE-REQ-01/02/05.

Derived semantic scope:
- TE-REQ-01: Separate historical attestation, current time uncertainty and latest-head continuity. Acceptance criterion (existing contract, not executed): Each predicate has independent result; stale signed head rejected. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- TE-REQ-05: Classify actual administrative and organizational independence separately; no assumption from two stores. Acceptance criterion (existing contract, not executed): Inventory documents shared failure domains. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-02

Recorded association: RC-REQ-03/07.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.
- RC-REQ-07: Bind recovery target and observed recovery evidence to database identity, timeline and manifest; no LSN-only equivalence. Acceptance criterion (existing contract, not executed): Synthetic mismatched timeline or manifest cannot qualify restore. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-03

Recorded association: RC-REQ-06.

Derived semantic scope:
- RC-REQ-06: XID age MUST NOT determine financial validity. Acceptance criterion (existing contract, not executed): Durable identity remains independent of XID lifetime. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-04

Recorded association: FF-REQ-01/03/04/05.

Derived semantic scope:
- FF-REQ-01: Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. Acceptance criterion (existing contract, not executed): Disjoint 100 and 80 obligations reconcile to 180. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.
- FF-REQ-03: Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. Acceptance criterion (existing contract, not executed): Unknown case cannot release authority. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.
- FF-REQ-04: MATCH alone MUST NOT release budget; require finality, policy and authorization. Acceptance criterion (existing contract, not executed): Matched but unauthorized case retains hold. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.
- FF-REQ-05: Preserve reserved, finalized, uncertain and safety reserve semantics; aggregate counter supplementary. Acceptance criterion (existing contract, not executed): Restore cannot increase available budget without valid reconciliation. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-05

Recorded association: TE-REQ-04.

Derived semantic scope:
- TE-REQ-04: Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. Acceptance criterion (existing contract, not executed): Historical verification and revoked-key cases distinguished. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-06

Recorded association: RC-REQ-01/05.

Derived semantic scope:
- RC-REQ-01: Restore MUST activate independent holds before admission. Acceptance criterion (existing contract, not executed): Restored permissive state remains held. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.
- RC-REQ-05: Recovery state transitions MUST preserve incomplete and unknown states. Acceptance criterion (existing contract, not executed): No admission from incomplete recovery. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-07

Recorded association: TE-REQ-02.

Derived semantic scope:
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-08

Recorded association: TE-REQ-08.

Derived semantic scope:
- TE-REQ-08: Bind historical policy version and separately evaluate current policy; historical validity does not grant current authority. Acceptance criterion (existing contract, not executed): Historical valid/current denied case remains denied. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-09

Recorded association: TE-REQ-07.

Derived semantic scope:
- TE-REQ-07: Provider-neutral evidence manifest and independently assessed custody; retention and access policy explicit. Acceptance criterion (existing contract, not executed): Synthetic missing or altered evidence remains unqualified. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-10

Recorded association: QR-REQ-02/04.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-04: Parent D2-01–14 remain independent gates. Acceptance criterion (existing contract, not executed): native evidence reviewed before dependent stages. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-11

Recorded association: TI-REQ-01/02/04/06.

Derived semantic scope:
- TI-REQ-01: Inventory actual identity, ownership, session, token and deletion mechanisms before implementation. Acceptance criterion (existing contract, not executed): Inventory maps each mechanism to source and lifecycle. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.
- TI-REQ-02: Separate business identity from database keys; prevent restored identity collisions. Acceptance criterion (existing contract, not executed): Synthetic collision retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.
- TI-REQ-04: Ownership and deletion continuity require evidence beyond orphan detection. Acceptance criterion (existing contract, not executed): Unresolved ownership or deletion conflict retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.
- TI-REQ-06: Account linking, deletion and ownership transitions MUST retain distinct lifecycle evidence; unresolved conflicts retain hold. Acceptance criterion (existing contract, not executed): synthetic ownership transfer and deleted identity cases cannot regain authority without valid current evidence. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-12

Recorded association: RC-REQ-03.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-13

Recorded association: RC-REQ-05.

Derived semantic scope:
- RC-REQ-05: Recovery state transitions MUST preserve incomplete and unknown states. Acceptance criterion (existing contract, not executed): No admission from incomplete recovery. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-14

Recorded association: RC-REQ-04.

Derived semantic scope:
- RC-REQ-04: Backup encryption and recoverable independent key custody require separate evidence. Acceptance criterion (existing contract, not executed): Missing key fails closed. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3E-15

Recorded association: QR-REQ-02/03/04.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-03: No QUALIFIED without execution evidence. Acceptance criterion (existing contract, not executed): all unexecuted requirements remain NOT_RUN. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-04: Parent D2-01–14 remain independent gates. Acceptance criterion (existing contract, not executed): native evidence reviewed before dependent stages. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-01

Recorded association: TE-REQ-01/02.

Derived semantic scope:
- TE-REQ-01: Separate historical attestation, current time uncertainty and latest-head continuity. Acceptance criterion (existing contract, not executed): Each predicate has independent result; stale signed head rejected. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-02

Recorded association: TE-REQ-04.

Derived semantic scope:
- TE-REQ-04: Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. Acceptance criterion (existing contract, not executed): Historical verification and revoked-key cases distinguished. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-03

Recorded association: RC-REQ-03/07.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.
- RC-REQ-07: Bind recovery target and observed recovery evidence to database identity, timeline and manifest; no LSN-only equivalence. Acceptance criterion (existing contract, not executed): Synthetic mismatched timeline or manifest cannot qualify restore. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-04

Recorded association: TI-REQ-02; FF-REQ-01.

Derived semantic scope:
- TI-REQ-02: Separate business identity from database keys; prevent restored identity collisions. Acceptance criterion (existing contract, not executed): Synthetic collision retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.
- FF-REQ-01: Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. Acceptance criterion (existing contract, not executed): Disjoint 100 and 80 obligations reconcile to 180. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-05

Recorded association: FF-REQ-03/04/05.

Derived semantic scope:
- FF-REQ-03: Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. Acceptance criterion (existing contract, not executed): Unknown case cannot release authority. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.
- FF-REQ-04: MATCH alone MUST NOT release budget; require finality, policy and authorization. Acceptance criterion (existing contract, not executed): Matched but unauthorized case retains hold. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.
- FF-REQ-05: Preserve reserved, finalized, uncertain and safety reserve semantics; aggregate counter supplementary. Acceptance criterion (existing contract, not executed): Restore cannot increase available budget without valid reconciliation. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-06

Recorded association: TE-REQ-07.

Derived semantic scope:
- TE-REQ-07: Provider-neutral evidence manifest and independently assessed custody; retention and access policy explicit. Acceptance criterion (existing contract, not executed): Synthetic missing or altered evidence remains unqualified. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-07

Recorded association: TE-REQ-08.

Derived semantic scope:
- TE-REQ-08: Bind historical policy version and separately evaluate current policy; historical validity does not grant current authority. Acceptance criterion (existing contract, not executed): Historical valid/current denied case remains denied. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-08

Recorded association: FF-REQ-06.

Derived semantic scope:
- FF-REQ-06: Record provider reconciliation capability; absent evidence remains unknown. Acceptance criterion (existing contract, not executed): Missing capability does not imply execution outcome. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-09

Recorded association: RC-REQ-04.

Derived semantic scope:
- RC-REQ-04: Backup encryption and recoverable independent key custody require separate evidence. Acceptance criterion (existing contract, not executed): Missing key fails closed. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-10

Recorded association: QR-REQ-02/03/07.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-03: No QUALIFIED without execution evidence. Acceptance criterion (existing contract, not executed): all unexecuted requirements remain NOT_RUN. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-07: Compare independently retrieved candidate and post-merge tree identities; zero file diff is supplementary only. Acceptance criterion (existing contract, not executed): Missing raw tree evidence explicitly remains unverified. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-01

Recorded association: QR-REQ-01.

Derived semantic scope:
- QR-REQ-01: Each historical ID MUST map to a source and requirement or explicit SOURCE_REQUIRED. Acceptance criterion (existing contract, not executed): complete individual mapping review. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-02

Recorded association: TE-REQ-01.

Derived semantic scope:
- TE-REQ-01: Separate historical attestation, current time uncertainty and latest-head continuity. Acceptance criterion (existing contract, not executed): Each predicate has independent result; stale signed head rejected. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-03

Recorded association: FF-REQ-03.

Derived semantic scope:
- FF-REQ-03: Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. Acceptance criterion (existing contract, not executed): Unknown case cannot release authority. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-04

Recorded association: FF-REQ-01.

Derived semantic scope:
- FF-REQ-01: Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. Acceptance criterion (existing contract, not executed): Disjoint 100 and 80 obligations reconcile to 180. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-05

Recorded association: RC-REQ-02.

Derived semantic scope:
- RC-REQ-02: Recovery generation, barrier generation and trust epoch MUST be independent; recovery continuity outside restored DB. Acceptance criterion (existing contract, not executed): Repeated restore cannot revive obsolete authority. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-06

Recorded association: RC-REQ-03.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-07

Recorded association: TE-REQ-02.

Derived semantic scope:
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-08

Recorded association: RC-REQ-06.

Derived semantic scope:
- RC-REQ-06: XID age MUST NOT determine financial validity. Acceptance criterion (existing contract, not executed): Durable identity remains independent of XID lifetime. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-09

Recorded association: TI-REQ-04.

Derived semantic scope:
- TI-REQ-04: Ownership and deletion continuity require evidence beyond orphan detection. Acceptance criterion (existing contract, not executed): Unresolved ownership or deletion conflict retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-10

Recorded association: RC-REQ-05.

Derived semantic scope:
- RC-REQ-05: Recovery state transitions MUST preserve incomplete and unknown states. Acceptance criterion (existing contract, not executed): No admission from incomplete recovery. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CF-R3D2-11

Recorded association: QR-REQ-02.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-01

Recorded association: QR-REQ-01.

Derived semantic scope:
- QR-REQ-01: Each historical ID MUST map to a source and requirement or explicit SOURCE_REQUIRED. Acceptance criterion (existing contract, not executed): complete individual mapping review. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-02

Recorded association: FF-REQ-01.

Derived semantic scope:
- FF-REQ-01: Reconcile obligations per stable operation identity; aggregate maxima MUST NOT substitute. Acceptance criterion (existing contract, not executed): Disjoint 100 and 80 obligations reconcile to 180. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-03

Recorded association: RC-REQ-02.

Derived semantic scope:
- RC-REQ-02: Recovery generation, barrier generation and trust epoch MUST be independent; recovery continuity outside restored DB. Acceptance criterion (existing contract, not executed): Repeated restore cannot revive obsolete authority. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-04

Recorded association: TE-REQ-01.

Derived semantic scope:
- TE-REQ-01: Separate historical attestation, current time uncertainty and latest-head continuity. Acceptance criterion (existing contract, not executed): Each predicate has independent result; stale signed head rejected. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-05

Recorded association: FF-REQ-03.

Derived semantic scope:
- FF-REQ-03: Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. Acceptance criterion (existing contract, not executed): Unknown case cannot release authority. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-06

Recorded association: RC-REQ-06.

Derived semantic scope:
- RC-REQ-06: XID age MUST NOT determine financial validity. Acceptance criterion (existing contract, not executed): Durable identity remains independent of XID lifetime. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-07

Recorded association: RC-REQ-03.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-08

Recorded association: TI-REQ-04.

Derived semantic scope:
- TI-REQ-04: Ownership and deletion continuity require evidence beyond orphan detection. Acceptance criterion (existing contract, not executed): Unresolved ownership or deletion conflict retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-09

Recorded association: RC-REQ-05.

Derived semantic scope:
- RC-REQ-05: Recovery state transitions MUST preserve incomplete and unknown states. Acceptance criterion (existing contract, not executed): No admission from incomplete recovery. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3D2-10

Recorded association: QR-REQ-02.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-01

Recorded association: TE-REQ-02.

Derived semantic scope:
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-02

Recorded association: TE-REQ-01.

Derived semantic scope:
- TE-REQ-01: Separate historical attestation, current time uncertainty and latest-head continuity. Acceptance criterion (existing contract, not executed): Each predicate has independent result; stale signed head rejected. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-03

Recorded association: FF-REQ-03.

Derived semantic scope:
- FF-REQ-03: Keep C/P/X/R independent; unknown outcomes MUST remain unresolved without automatic retry. Acceptance criterion (existing contract, not executed): Unknown case cannot release authority. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-04

Recorded association: FF-REQ-05.

Derived semantic scope:
- FF-REQ-05: Preserve reserved, finalized, uncertain and safety reserve semantics; aggregate counter supplementary. Acceptance criterion (existing contract, not executed): Restore cannot increase available budget without valid reconciliation. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-05

Recorded association: RC-REQ-07.

Derived semantic scope:
- RC-REQ-07: Bind recovery target and observed recovery evidence to database identity, timeline and manifest; no LSN-only equivalence. Acceptance criterion (existing contract, not executed): Synthetic mismatched timeline or manifest cannot qualify restore. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-06

Recorded association: TE-REQ-04.

Derived semantic scope:
- TE-REQ-04: Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. Acceptance criterion (existing contract, not executed): Historical verification and revoked-key cases distinguished. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-07

Recorded association: TI-REQ-04.

Derived semantic scope:
- TI-REQ-04: Ownership and deletion continuity require evidence beyond orphan detection. Acceptance criterion (existing contract, not executed): Unresolved ownership or deletion conflict retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-08

Recorded association: RC-REQ-01.

Derived semantic scope:
- RC-REQ-01: Restore MUST activate independent holds before admission. Acceptance criterion (existing contract, not executed): Restored permissive state remains held. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-09

Recorded association: RC-REQ-04.

Derived semantic scope:
- RC-REQ-04: Backup encryption and recoverable independent key custody require separate evidence. Acceptance criterion (existing contract, not executed): Missing key fails closed. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-A-10

Recorded association: RC-REQ-03.

Derived semantic scope:
- RC-REQ-03: Native PG18.7 LAB PITR evidence MUST distinguish logical restore and production qualification. Acceptance criterion (existing contract, not executed): Record version, recovery target, measured RPO/RTO. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-01

Recorded association: TE-REQ-02/05.

Derived semantic scope:
- TE-REQ-02: Define externally governed head with chain, epoch, sequence, manifest digest, predecessor and issuance metadata; disagreement or unavailable authority MUST hold. Acceptance criterion (existing contract, not executed): Synthetic stale/fork/unavailable cases hold. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- TE-REQ-05: Classify actual administrative and organizational independence separately; no assumption from two stores. Acceptance criterion (existing contract, not executed): Inventory documents shared failure domains. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-02

Recorded association: FF-REQ-02.

Derived semantic scope:
- FF-REQ-02: Require prior externally witnessed intent and independent coverage evidence for authorized cost-bearing paths. Acceptance criterion (existing contract, not executed): Missing coverage retains hold. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-03

Recorded association: FF-REQ-04.

Derived semantic scope:
- FF-REQ-04: MATCH alone MUST NOT release budget; require finality, policy and authorization. Acceptance criterion (existing contract, not executed): Matched but unauthorized case retains hold. Source: [R3E_FINANCIAL_FINALITY_CONTRACT_V2.md](R3E_FINANCIAL_FINALITY_CONTRACT_V2.md) blob `a929dc3ce4600a4f435857d850503fc946116fdd`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-04

Recorded association: RC-REQ-01.

Derived semantic scope:
- RC-REQ-01: Restore MUST activate independent holds before admission. Acceptance criterion (existing contract, not executed): Restored permissive state remains held. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-05

Recorded association: TE-REQ-04; RC-REQ-02.

Derived semantic scope:
- TE-REQ-04: Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. Acceptance criterion (existing contract, not executed): Historical verification and revoked-key cases distinguished. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- RC-REQ-02: Recovery generation, barrier generation and trust epoch MUST be independent; recovery continuity outside restored DB. Acceptance criterion (existing contract, not executed): Repeated restore cannot revive obsolete authority. Source: [R3E_RECOVERY_CONTRACT_V2.md](R3E_RECOVERY_CONTRACT_V2.md) blob `0f508b810d03832b298833680cc6379ac8864d86`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-06

Recorded association: TE-REQ-04.

Derived semantic scope:
- TE-REQ-04: Separate ordinary rotation, root replacement and compromise recovery; independent recovery policy required. Acceptance criterion (existing contract, not executed): Historical verification and revoked-key cases distinguished. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-07

Recorded association: TI-REQ-02/04.

Derived semantic scope:
- TI-REQ-02: Separate business identity from database keys; prevent restored identity collisions. Acceptance criterion (existing contract, not executed): Synthetic collision retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.
- TI-REQ-04: Ownership and deletion continuity require evidence beyond orphan detection. Acceptance criterion (existing contract, not executed): Unresolved ownership or deletion conflict retains hold. Source: [R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md](R3E_TENANT_AND_IDENTITY_CONTRACT_V2.md) blob `c4fd6dac51ef582f334fa52e1f691dbacedcd861`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-08

Recorded association: QR-REQ-02.

Derived semantic scope:
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-09

Recorded association: TE-REQ-07; QR-REQ-02.

Derived semantic scope:
- TE-REQ-07: Provider-neutral evidence manifest and independently assessed custody; retention and access policy explicit. Acceptance criterion (existing contract, not executed): Synthetic missing or altered evidence remains unqualified. Source: [R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md](R3E_TRUST_AND_EVIDENCE_CONTRACT_V2.md) blob `695fadc24c6fb9231565d7f0aa755847b5a68fac`.
- QR-REQ-02: Evidence MUST bind code and harness identity separately. Acceptance criterion (existing contract, not executed): exact SHA and test inventory recorded. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.

## CT-R3E-R1-10

Recorded association: QR-REQ-03/06.

Derived semantic scope:
- QR-REQ-03: No QUALIFIED without execution evidence. Acceptance criterion (existing contract, not executed): all unexecuted requirements remain NOT_RUN. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.
- QR-REQ-06: Require owner authorization bound to exact candidate and repository checks; no bypass. Acceptance criterion (existing contract, not executed): Changed head or failed required check prevents merge. Source: [R3E_QUALIFICATION_REGISTER_V2.md](R3E_QUALIFICATION_REGISTER_V2.md) blob `bd9573220d69bd5fde9019dc4184627b5a69ca16`.

Disposition: DERIVED_CONTRACT_MAPPING; SOURCE_REQUIRED; NOT_RUN.
