# R3-E-A-V2-R1-F — historical source reconciliation and semantic contract audit

**DESIGN DRAFT / DOCUMENTATION ONLY.** This is an additive review of the prior candidate ce4598ff62eb4cd22d8621c63375d64914728a4d, not an authorization or qualification of the commit that introduces this file. No architecture, financial, security, or operational qualification is asserted.

## 1. Evidence provenance

- S1 — Repository qualification register (V2), blob 20b55b77675c9ee082714323e271a2a67915a888, and preceding R1-C matrix, blob c51aea332228ccbb634f88b4b48aca2ca6665311; pinned to the reviewed candidate. Register-derived topics are not original author passages.
- S2 — Owner-supplied German review “VORNEQ R3-E-A-R2-R1 – Unabhängiges Review PR #873 (Claude)”, dated 2026-12-17, sections B, C, D, E, G and I, supplied in the conversation. The CL, GAP and RR entries below are concise semantic paraphrases of that supplied review. The separate Claude artifact and earlier original Claude review were not independently retrieved. The CF-R3E and original CT titles are explicitly secondary citations in B.2, not verified original text.
- S3 — Owner's 2026-12-17 conversation approval of OD-R3E-28–36 and CT-R3E-R1-01–10 at design level, with distinct preliminary #873 authorization; #873 conversation comments [7794227608](https://github.com/13640226/VORNEQ/pull/873#issuecomment-7794227608) and [7794246110](https://github.com/13640226/VORNEQ/pull/873#issuecomment-7794246110). These corroborate #873 governance only. They are not authorization for #874 and not the original text of each CT correction.

Source-discovery results on 2026-12-17: repository code search for CF-R3E-01, CT-R3E-R1-01, and the Claude review title did not return originals; CF-R3D2-01 returned the preliminary register only. Repository issue/PR search for CF-R3E-01 and CT-R3E-R1-01 returned no results. A conversation-context search returned references and summaries, not the requested original passages. Exact author texts of the CF and CT series remain SOURCE_REQUIRED wherever listed. No invented verbatim wording. This is a bounded discovery attempt, not proof that sources do not exist.

## 2. Exact Git identity and prior-candidate evidence

| Object | Exact identity |
|---|---|
| PR | [#874](https://github.com/13640226/VORNEQ/pull/874), OPEN DRAFT, unmerged |
| Main SHA | `0fe59494c29042c4385be85f552ac8d0656ffe5f` |
| Main tree | `e14ff2dc06b5d87808038e6512a4ec1111198fce` |
| Reviewed candidate/branch head | `ce4598ff62eb4cd22d8621c63375d64914728a4d` |
| Reviewed candidate tree | `0cf161aa61045b91bbaab7c0a1f4bccd6a3ae123` |
| Merge preview | `2e4687adca8cb329d25699f4fa11249da249261d` |
| Preview tree | `0cf161aa61045b91bbaab7c0a1f4bccd6a3ae123` |

Raw commit objects retrieved from GitHub Git data; preview parents are the above main and candidate; candidate and preview trees equal. Main-to-candidate comparison: 11 added Markdown files in docs/audits/r3e-a-v2/, 412 additions, zero deletions, 11 commits ahead, zero behind. No runtime/workflow changes. These observations apply only to the reviewed candidate, never automatically to a subsequent head.

| Workflow | Run | Attempt | Event | Conclusion |
|---|---|---|---|---|
| Backup Restore Rehearsal | [49979511670](https://github.com/13640226/VORNEQ/actions/runs/49979511670) | 1 | pull_request | SUCCESS |
| Security Audit | [49979511674](https://github.com/13640226/VORNEQ/actions/runs/49979511674) | 1 | pull_request | SUCCESS |
| Global Quality Verification | [49979511660](https://github.com/13640226/VORNEQ/actions/runs/49979511660) | 1 | pull_request | SUCCESS |
| CI | [49979511749](https://github.com/13640226/VORNEQ/actions/runs/49979511749) | 1 | pull_request | SUCCESS |

Each run reports the reviewed candidate as head_sha. Job inventory read from the exact run API:

| Run | Job ID | Job | Conclusion |
|---|---|---|---|
| 49979511670 | 154056946657 | postgres-backup-restore | SUCCESS |
| 49979511674 | 154056946892 | dependencies | SUCCESS |
| 49979511660 | 154056946971 | quality-verification | SUCCESS |
| 49979511749 | 154056947415 | test-postgres (3.12) | SUCCESS |
| 49979511749 | 154056947663 | worker-hosted-integration (3.14) | SUCCESS |
| 49979511749 | 154056947708 | test-postgres (3.14) | SUCCESS |
| 49979511749 | 154056947727 | test-postgres-18 (3.14) | SUCCESS |
| 49979511749 | 154056947736 | test (3.14) | SUCCESS |
| 49979511749 | 154056947758 | worker-dependencies (3.14) | SUCCESS |
| 49979511749 | 154056947759 | test (3.12) | SUCCESS |
| 49979511749 | 154056947788 | test (3.11) | SUCCESS |
| 49979511749 | 154056947945 | test-postgres (3.11) | SUCCESS |
| 49979511749 | 154056947967 | test-postgres-18 (3.11) | SUCCESS |
| 49979511749 | 154056948172 | test-postgres-18 (3.12) | SUCCESS |
| 49979511749 | 154056949862 | Chat recovery R3D and R3E (PG18.7 / 3.12) | SKIPPED |

14 success, one skipped, zero failures, four workflows successful. Skipped targeted recovery job is excluded by the pinned CI workflow's existing push-only branch condition (blob 583018de77d52960437aae49b9ed7d909be129aa, line 373). A skip is not a test pass. Individual test identities and executed assertions were not established by run/job metadata; green documentation CI is not architecture acceptance. Required branch-protection evaluation was not independently obtained; no bypass authorized. New candidate must have its own exact SHA/tree and CI evidence in a later record (not self-referential).

## 3. Unified historical reconciliation (141 unique register IDs)

This supersedes only the *provisional mapping status*, not the historical wording or ID namespaces. Older files remain historical snapshots. Every row is a proposed design association; **every execution acceptance is NOT_RUN**. REGISTERED_DESIGN does not mean implemented; SOURCE_REQUIRED means no original passage was recovered; PARTIAL means a related design requirement exists but source or semantic closure is incomplete. RR entries remain OPEN irrespective of proposed design. For IDs with SOURCE_REQUIRED, topic/target is a provisional association based on S1/S2, not a reconstruction of original wording.

| Historical ID | Topic (paraphrase) | Canonical target | Source | Disposition | Remaining evidence/action |
|---|---|---|---|---|---|
| OD-R3E-01 | External anchor | TE-REQ-01/02 | S1 | REGISTERED_DESIGN | Define authority and sequence policy |
| OD-R3E-02 | Serialization | TE-REQ-03 | S1 | REGISTERED_DESIGN | Version names and vectors pending |
| OD-R3E-03 | Finality vector | FF-REQ-03 | S1 | REGISTERED_DESIGN | Define C/P/X/R and observable outcomes |
| OD-R3E-04 | Native PITR LAB | RC-REQ-03/07 | S1 | REGISTERED_DESIGN | Native evidence pending |
| OD-R3E-05 | Provider-neutral storage | TE-REQ-07 | S1 | REGISTERED_DESIGN | Custody and retention policy pending |
| OD-R3E-06 | Durable operation identity and generation | FF-REQ-01; RC-REQ-02 | S1 | REGISTERED_DESIGN | Identity and generation criteria separate |
| OD-R3E-07 | Chain and fork handling | TE-REQ-02 | S1 | REGISTERED_DESIGN | External authority specification pending |
| OD-R3E-08 | Historical/current policy | TE-REQ-08 | S1 | REGISTERED_DESIGN | Version schema pending |
| OD-R3E-09 | Backup encryption | RC-REQ-04 | S1 | REGISTERED_DESIGN | Separate key-custody evidence |
| OD-R3E-10 | Measured RPO/RTO | RC-REQ-03 | S1 | REGISTERED_DESIGN | Measurements NOT_RUN |
| OD-R3E-11 | Historical stage structure | QR-REQ-01/04 | S1 | REGISTERED_DESIGN | Stage links retained |
| OD-R3E-12 | External anchor terminology | TE-REQ-01/02 | S1 | REGISTERED_DESIGN | Separate time and continuity |
| OD-R3E-13 | Actual tenant architecture | TI-REQ-01 | S1 | REGISTERED_DESIGN | Complete inventory pending |
| OD-R3E-14 | Offline root/recovery | TE-REQ-04 | S1 | REGISTERED_DESIGN | Recovery policy pending |
| OD-R3E-15 | Evidence failure domains | TE-REQ-05/07 | S1 | REGISTERED_DESIGN | Independent assessment pending |
| OD-R3E-16 | Replaceable TSA | TE-REQ-09 | S1 | REGISTERED_DESIGN | No paid activity |
| OD-R3E-17 | Restore holds and obsolete authority | RC-REQ-01; TI-REQ-03 | S1 | REGISTERED_DESIGN | Strengthened by OD-32 |
| OD-R3E-18 | Historical serialization/JCS | TE-REQ-03 | S1 | REGISTERED_DESIGN | Version specifics pending |
| OD-R3E-19 | Exact PostgreSQL environment | RC-REQ-03 | S1 | REGISTERED_DESIGN | Version evidence pending |
| OD-R3E-20 | Residual risks | QR-REQ-05 | S1 | REGISTERED_DESIGN | Open risks below |
| OD-R3E-21 | No automatic retry for unresolved outcomes | FF-REQ-03 | S1 | REGISTERED_DESIGN | Acceptance NOT_RUN |
| OD-R3E-22 | Provisional 300s | TE-REQ-06 | S1 | REGISTERED_DESIGN | Measured quantity undefined |
| OD-R3E-23 | No fixed XID threshold | RC-REQ-06 | S1 | REGISTERED_DESIGN | Durable identity criteria |
| OD-R3E-24 | Operation-level obligation reconciliation | FF-REQ-01/02/05 | S1 | REGISTERED_DESIGN | Coverage proof pending |
| OD-R3E-25 | Externally verifiable recovery continuity | RC-REQ-02; TE-REQ-02 | S1 | REGISTERED_DESIGN | Authority evidence pending |
| OD-R3E-26 | Hold on identity conflicts | TI-REQ-02/04 | S1 | REGISTERED_DESIGN | Lifecycle evidence pending |
| OD-R3E-27 | PG18.7 LAB separate from production | RC-REQ-03 | S1 | REGISTERED_DESIGN | No runtime inference |
| OD-R3E-28 | Preliminary documentation only | QR-REQ-03/06 | S1+S3 | REGISTERED_DESIGN | Approval of #873 is not approval of #874 |
| OD-R3E-29 | Separate append-only evidence registration | TE-REQ-07; QR-REQ-02 | S1+S3 | REGISTERED_DESIGN | Append-only policy is not integrity proof |
| OD-R3E-30 | Normative requirements format | QR-REQ-01/03 | S1+S3 | REGISTERED_DESIGN | Semantic review below |
| OD-R3E-31 | Witness-first and independent coverage | FF-REQ-02 | S1+S3 | REGISTERED_DESIGN | Design only |
| OD-R3E-32 | Activate independent holds on restore | RC-REQ-01 | S1+S3 | REGISTERED_DESIGN | No runtime readback |
| OD-R3E-33 | Distinct generation/epoch counters | RC-REQ-02; TE-REQ-04 | S1+S3 | REGISTERED_DESIGN | Definitions/authority pending |
| OD-R3E-34 | Administrative vs organizational separation | TE-REQ-05 | S1+S3 | REGISTERED_DESIGN | No claim of achieved independence |
| OD-R3E-35 | Separate code and harness identity | QR-REQ-02/04 | S1+S3 | REGISTERED_DESIGN | Native execution records pending |
| OD-R3E-36 | Expected-head merge and exact tree | QR-REQ-06/07 | S1+S3 | REGISTERED_DESIGN | New authorization needed |
| CF-R3E-01 | Independent Trust Anchor | TE-REQ-01/02/05 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-02 | Native PITR | RC-REQ-03/07 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-03 | XID Wraparound | RC-REQ-06 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-04 | Financial Finality | FF-REQ-01/03/04/05 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-05 | Trust Bootstrap | TE-REQ-04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-06 | Recovery State Machine | RC-REQ-01/05 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-07 | Evidence Chain | TE-REQ-02 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-08 | Policy Versioning | TE-REQ-08 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-09 | Evidence Storage | TE-REQ-07 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-10 | Parent Qualification | QR-REQ-02/04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-11 | Tenant Isolation | TI-REQ-01/02/04/06 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-12 | RPO/RTO | RC-REQ-03 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-13 | Recovery Sub-States | RC-REQ-05 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-14 | Backup Encryption | RC-REQ-04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CF-R3E-15 | Full Regression | QR-REQ-02/03/04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-01 | External Verifiable Anchor | TE-REQ-01/02 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-02 | Trust Bootstrap Correction | TE-REQ-04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-03 | PITR Correction | RC-REQ-03/07 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-04 | Durable Business Identity | TI-REQ-02; FF-REQ-01 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-05 | Financial Finality | FF-REQ-03/04/05 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-06 | Evidence Storage | TE-REQ-07 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-07 | Policy Versioning | TE-REQ-08 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-08 | Provider Reconciliation | FF-REQ-06 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-09 | Backup Encryption | RC-REQ-04 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CT-10 | Evidence Accounting | QR-REQ-02/03/07 | S2 B.2 | SOURCE_REQUIRED | Secondary title only; proposed semantic target, not original text verification |
| CL-01 | External monotonically governed latest head | TE-REQ-01/02 | S2 B.1/D | PARTIAL | External head authority and sequence comparison policy need elaboration |
| CL-02 | Restore actively sets holds | RC-REQ-01 | S2 B.1/D | REGISTERED_DESIGN | Explicit activation present; execution NOT_RUN |
| CL-03 | No unauthorized budget increase; operation coverage and independent aggregate check | FF-REQ-01/02/04/05 | S2 B.1/D | PARTIAL | Independent coverage and complete accounting acceptance still pending |
| CL-04 | Inventory and disposition for existing labs | QR-REQ-01; component inventory | S2 B.1/D | PARTIAL | Source list exists; completeness and explicit acceptance pending |
| CL-05 | Independent root, pre-rotation and revocation time | TE-REQ-04 | S2 B.1/D | PARTIAL | Root lifecycle details pending |
| CL-06 | Name canonical-v0; JCS v1 and integer representations | TE-REQ-03 | S2 B.1/D | PARTIAL | Explicit version identifiers and vectors pending |
| CL-07 | Encrypted backup and offline key custody | RC-REQ-04 | S2 B.1/D | REGISTERED_DESIGN | Independent custody evidence NOT_RUN |
| CL-08 | No identity reuse; session invalidation | TI-REQ-02/03/05/07 | S2 B.1/D | PARTIAL | Sequence and complete auth lifecycle inventory pending |
| CL-09 | CI restore and LAB version parity or risk disposition | RC-REQ-03; QR-REQ-05 | S2 B.1/D | PARTIAL | Version parity not established; RR-11 open |
| CL-10 | Manifest field contract with historical policy and recovery coordinates | TE-REQ-02/08; RC-REQ-07 | S2 B.1/D | PARTIAL | Typed schema and policy distinction pending |
| CF-R3D2-01 | Registration and approval separation | QR-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-02 | Historical/current time | TE-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-03 | Four-dimensional finality | FF-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-04 | Operation-level reconciliation | FF-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-05 | External recovery continuity | RC-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-06 | Native version versus production | RC-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-07 | Latest head versus temporal freshness | TE-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-08 | No fixed XID threshold | RC-REQ-06 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-09 | Identity and ownership lifecycle | TI-REQ-04 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-10 | Incomplete/failed states | RC-REQ-05 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CF-R3D2-11 | Test identity versus job result | QR-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-01 | Registration | QR-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-02 | Financial reconciliation | FF-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-03 | Generation | RC-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-04 | Freshness | TE-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-05 | Finality | FF-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-06 | XID | RC-REQ-06 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-07 | Version | RC-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-08 | Identity | TI-REQ-04 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-09 | State machine | RC-REQ-05 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3D2-10 | Test evidence | QR-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-01 | Freshness | TE-REQ-02 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-02 | Trusted current time | TE-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-03 | Finality | FF-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-04 | Budget integrity | FF-REQ-05 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-05 | Recovery LSN binding | RC-REQ-07 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-06 | Root recovery | TE-REQ-04 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-07 | Identity continuity | TI-REQ-04 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-08 | Independent holds | RC-REQ-01 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-09 | Encryption/key availability | RC-REQ-04 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-A-10 | Native resources/version | RC-REQ-03 | S1/R1-C | SOURCE_REQUIRED | Register-derived summary; original author passage not recovered |
| CT-R3E-R1-01 | Head authority and independence | TE-REQ-02/05 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-02 | Independent obligation coverage | FF-REQ-02 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-03 | MATCH not release authority | FF-REQ-04 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-04 | Independent holds before admission | RC-REQ-01 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-05 | Rotation/epoch separation | TE-REQ-04; RC-REQ-02 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-06 | Independent root recovery | TE-REQ-04 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-07 | Business and database identity separation | TI-REQ-02/04 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-08 | Code and harness identity | QR-REQ-02 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-09 | Evidence registration versus immutability | TE-REQ-07; QR-REQ-02 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| CT-R3E-R1-10 | Merge distinct from architecture and operations qualification | QR-REQ-03/06 | S1+S3 | SOURCE_REQUIRED | Owner approved the series at design level; this is a provisional topic association, not recovered original correction wording |
| GAP-01 | Numbered normative requirements and measurable acceptance | QR-REQ-01/03 | S2 C | PARTIAL | Numbering present; testability partial |
| GAP-02 | Latest-head continuity definition | TE-REQ-01/02 | S2 C | PARTIAL | Authority and sequence/freshness policy pending |
| GAP-03 | Complete obligation coverage | FF-REQ-01/02/05 | S2 C | PARTIAL | Coverage acceptance pending |
| GAP-04 | Independent generation and epoch definitions | RC-REQ-02 | S2 C | PARTIAL | Authority, lifecycle and storage policy pending |
| GAP-05 | Restore activates holds | RC-REQ-01 | S2 C | PARTIAL | Registered design; NOT_RUN |
| GAP-06 | Root recovery | TE-REQ-04 | S2 C | PARTIAL | Pre-rotation/revocation lifecycle pending |
| GAP-07 | Recovery transition table | RC-REQ-05 | S2 C | PARTIAL | Transition table and authorities pending |
| GAP-08 | Identity and lifecycle inventory | TI-REQ-01/02/04/07 | S2 C | PARTIAL | Completeness pending |
| GAP-09 | Current-time source and uncertainty | TE-REQ-01/06 | S2 C | PARTIAL | Source/uncertainty policy pending |
| GAP-10 | Historical CT namespace collision | QR-REQ-01 | S2 C | PARTIAL | Distinct namespaces recorded here; originals pending |
| GAP-11 | Owner evidence and merge authorization | QR-REQ-03/06 | S2 C | PARTIAL | Previous approval distinct; #874 not authorized |
| GAP-12 | Parent native targeted workflow evidence | QR-REQ-02/04 | S2 C | PARTIAL | Parent native qualification blocked |
| GAP-13 | Meaning of 300 seconds | TE-REQ-06 | S2 C | PARTIAL | Provisional only; no observed value |
| GAP-14 | Requirement-level reverse traceability | QR-REQ-01 | S2 C | PARTIAL | Mapping here; semantics and source gaps remain |
| RR-01 | Latest-head rollback detection evidence | TE-REQ-02 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-D; no new risk acceptance inferred |
| RR-02 | Obligation coverage evidence | FF-REQ-02/05 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-D; no new risk acceptance inferred |
| RR-03 | Restore hold activation evidence | RC-REQ-01 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-D; no new risk acceptance inferred |
| RR-04 | Independent native parent evidence | QR-REQ-02/04 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-B; no new risk acceptance inferred |
| RR-05 | Root recovery evidence | TE-REQ-04 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-B; no new risk acceptance inferred |
| RR-06 | Encrypted backup evidence | RC-REQ-04 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-C; no new risk acceptance inferred |
| RR-07 | Identity and session continuity | TI-REQ-02/03/04/05/07 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-D; no new risk acceptance inferred |
| RR-08 | Normative contract adequacy | QR-REQ-01/03 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-A-FINAL; no new risk acceptance inferred |
| RR-09 | Preliminary docs interpreted as qualification | QR-REQ-03/06 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: Documentation merge; no new risk acceptance inferred |
| RR-10 | Missing historical source IDs | QR-REQ-01 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-A-FINAL; no new risk acceptance inferred |
| RR-11 | PostgreSQL version parity | RC-REQ-03; QR-REQ-05 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-C; no new risk acceptance inferred |
| RR-12 | Shared failure domain | TE-REQ-05/07 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-B; no new risk acceptance inferred |
| RR-13 | Organizational independence | TE-REQ-05 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: Permanent residual; classification only; no new risk acceptance inferred |
| RR-14 | Provider capabilities | FF-REQ-06 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: R3-E-D; no new risk acceptance inferred |
| RR-15 | Runtime hold readback | RC-REQ-01; QR-REQ-03 | S2 I | OPEN / NOT_RUN | Owner accountable; closure gate: Before any operational decision; no new risk acceptance inferred |

Structural check: 141 unique historical IDs match the enumerated register, comprising 36 OD, 15 CF-R3E, 10 CT (original namespace), 10 CL, 11 CF-R3D2, 10 CT-R3D2, 10 CT-R3E-A, 10 CT-R3E-R1, 14 GAP, 15 RR. No IDs deleted, renamed or conflated. 38 REGISTERED_DESIGN, 22 PARTIAL, 66 SOURCE_REQUIRED, 15 OPEN / NOT_RUN. Counts are dispositions, not qualified controls. Original sources remain required before claims of full historical semantic closure.

## 4. Semantic verification of all 36 existing canonical requirements

The 29 initial requirements and seven residual additions are retained; this review evaluates the actual requirement wording and acceptance criteria, not implementation. A design registration assessment is not a test result. Every row has execution status NOT_RUN.

| Requirement | Semantic assessment | Remaining work |
|---|---|---|
| TE-REQ-01 | PARTIAL | Three predicates distinct; no agreed current-time authority or uncertainty rule. |
| TE-REQ-02 | PARTIAL | Head field inventory exists; authoritative sequence, comparison and custody policy needs a formal interface. |
| TE-REQ-03 | PARTIAL | Explicit canonical-v0/v1 identifiers and unambiguous representation policy and cross-language vectors needed. |
| TE-REQ-04 | PARTIAL | Independent root policy named; root lifecycle, revocation-time and recovery criteria remain undefined. |
| TE-REQ-05 | REGISTERED_DESIGN | Administrative versus organizational classification is explicit; actual independent assessment not executed. |
| TE-REQ-06 | PARTIAL | 300 seconds correctly provisional; define measured quantity, boundary and uncertainty policy. |
| TE-REQ-07 | PARTIAL | Custody intent named; retention, versioning and access accountability need a documented policy. |
| TE-REQ-08 | REGISTERED_DESIGN | Historical and current evaluation separated; policy identity and version format pending. |
| TE-REQ-09 | REGISTERED_DESIGN | Substitution and cost restriction explicit; compatibility evidence absent. |
| FF-REQ-01 | PARTIAL | Operation-level arithmetic example is useful but not sufficient for coverage or deduplication semantics. |
| FF-REQ-02 | PARTIAL | Witness-first and independent coverage explicit; define completeness and accountable coverage boundary. |
| FF-REQ-03 | PARTIAL | C/P/X/R and unknown state named; terms and accepted evidence must be separately defined. |
| FF-REQ-04 | REGISTERED_DESIGN | MATCH alone cannot release authority; finality, current policy and authorization separately required. |
| FF-REQ-05 | PARTIAL | Accounting namespaces preserved; complete field semantics and independent reconciliation acceptance needed. |
| FF-REQ-06 | PARTIAL | Missing capability treated as unknown; provider-neutral capability profile and evidence criteria pending. |
| RC-REQ-01 | REGISTERED_DESIGN | Independent active hold before admission explicit; it is not runtime verification. |
| RC-REQ-02 | PARTIAL | Three identifiers distinguished; lifecycle, authority, storage and relationship definitions pending. |
| RC-REQ-03 | PARTIAL | Native versus logical and production evidence separated; version parity and measured RPO/RTO pending. |
| RC-REQ-04 | PARTIAL | Encryption and key custody distinct; custody, backup and recovery acceptance details pending. |
| RC-REQ-05 | PARTIAL | Incomplete and unknown named; complete state/transition/authority/invariant table pending. |
| RC-REQ-06 | REGISTERED_DESIGN | XID age excluded from financial eligibility; durable business identity evidence pending. |
| RC-REQ-07 | PARTIAL | LSN bound to database/timeline/manifest; typed manifest and measured recovery evidence pending. |
| TI-REQ-01 | PARTIAL | Inventory started; actual identities, tenancy, deletion and token coverage not exhaustive. |
| TI-REQ-02 | PARTIAL | Identity separation present; sequence and public identity continuity criteria not complete. |
| TI-REQ-03 | REGISTERED_DESIGN | Restored obsolete authority explicitly denied by design; no runtime evidence. |
| TI-REQ-04 | PARTIAL | Ownership/deletion evidence beyond orphan detection named; authoritative lifecycle criteria pending. |
| TI-REQ-05 | REGISTERED_DESIGN | Restored session state is not admission; acceptance remains NOT_RUN. |
| TI-REQ-06 | PARTIAL | Linking, deletion, ownership distinct; complete transition policies and inventories pending. |
| TI-REQ-07 | PARTIAL | Inventory requirement explicit; provider/backend/token class and lifecycle evidence incomplete. |
| QR-REQ-01 | PARTIAL | All 141 register IDs enumerated below; original-source coverage is not complete. |
| QR-REQ-02 | PARTIAL | Separate code/harness identity required; test inventories and archive evidence pending. |
| QR-REQ-03 | REGISTERED_DESIGN | No QUALIFIED without execution, no operational inference from docs. |
| QR-REQ-04 | PARTIAL | D2 gates explicit; independent parent evidence still incomplete. |
| QR-REQ-05 | REGISTERED_DESIGN | Risk accountability required; all residual risk dispositions below are open. |
| QR-REQ-06 | REGISTERED_DESIGN | Expected-head and protected checks required; this PR has no owner merge authorization. |
| QR-REQ-07 | REGISTERED_DESIGN | Raw tree comparison required; previous candidate and preview tree verified above, post-merge not applicable. |

### Identity inventory reconciliation

The existing inventory's core-model row is incomplete. At pinned main 0fe59494c29042c4385be85f552ac8d0656ffe5f, apps/core/models.py blob 678e1e233831f21023fa98e21ce2f73eb7547fb9, the source additionally defines Identity, UserIdentity, ArtifactIdentityRole and IdentityHandle. These are identity/owner-association inventory entries for TI-REQ-01/02/04/06. Their presence does not establish tenant isolation, complete lifecycle inventory, deployed behavior or managed authorization. The current component inventory, field mapping and session lifecycle documents remain source inventories, not operational authority.

## 5. Documentation merge gate (not an authorization)

| Gate | State |
|---|---|
| Prior candidate raw tree and merge preview equality | VERIFIED for reviewed SHA only |
| Prior candidate four workflows and job inventory | VERIFIED for reviewed SHA only |
| Repository change scope | VERIFIED documentation only for reviewed SHA |
| Unified 141-ID structural mapping | VERIFIED by set equality against register |
| Original historical source recovery | PARTIAL; 66 IDs SOURCE_REQUIRED |
| Semantic closure of all canonical requirements | PARTIAL; review above |
| Independent native D2-01 through D2-14 | NOT QUALIFIED; no new native evidence |
| New-head SHA/tree, preview, scope, jobs and required checks | PENDING on registration |
| Exact-head owner merge authorization for #874 | NOT GRANTED |
| Merge | NOT AUTHORIZED / NOT EXECUTED |

R3-D-R2 requires independent exact-code and harness-bound native qualification. R3-E-B remains BLOCKED. No deploy, live migration, live restore, paid request or operational key generation was performed.

LIVE_RELEASE_HOLD = PRESERVED (policy; runtime not read)  
FINANCIAL_OPERATIONAL_HOLD = PRESERVED (policy; runtime not read)  
SECURITY_CONTROLS = NO_CHANGE  
FINANCIAL_CONTROLS = NO_CHANGE  
FINAL_OPERATIONAL_DECISION = NO_GO
