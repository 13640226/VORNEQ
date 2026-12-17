# R3-E-A-V2-R1-G — proposed residual semantic elaboration and source gate

**DOCUMENTATION DESIGN PROPOSAL / NOT_RUN / NO_GO.** This is an additive normative design proposal for the 24 PARTIAL requirements in R1-F, not an accepted operational policy or an implementation. It retains all 36 existing requirement IDs and all 141 historical IDs. No original text is reconstructed. The prior qualified workflow readback is recorded separately in [evidence/dd5a349d65a734d8af6754d4d0786b95485ced42.md](evidence/dd5a349d65a734d8af6754d4d0786b95485ced42.md). That readback binds only R1-F, not this new commit.

## 1. Original source recovery status

Original-passage recovery remains incomplete. The R1-F individual matrix remains the authoritative source-disposition snapshot, with 66 SOURCE_REQUIRED entries. Additional scoped searches on 2026-12-17 produced:

- Saved-file title/content search for the CF and CT identifiers and R3-E-A stage names: no matching original source document was returned; unrelated fuzzy matches were excluded.
- Conversation-context retrieval: a reported possible locator for an owner-supplied DeepSeek review on 2026-12-17 at 02:00:47 UTC and a later reference to DeepSeek/Claude review material at 02:14:17 UTC. These are reported locators, not recovered passages. A targeted retrieval of the former timestamp returned no matching conversation. Exact original text cannot be verified from these responses.
- The Claude artifact URL supplied by the owner was not retrievable via the web source. The supplied review text previously included in the conversation remains S2, not an independently retrieved artifact.
- R1-F repository and issue searches returned no original CF or CT passages. The main preliminary contracts are repository sources for design intent, not substitutes for original author passages.

| Namespace | Missing original passages | Disposition |
|---|---:|---|
| CF-R3E-01–15 | 15 | SOURCE_REQUIRED |
| CF-R3D2-01–11 | 11 | SOURCE_REQUIRED |
| CT-01–10 | 10 | SOURCE_REQUIRED |
| CT-R3D2-01–10 | 10 | SOURCE_REQUIRED |
| CT-R3E-A-01–10 | 10 | SOURCE_REQUIRED |
| CT-R3E-R1-01–10 | 10 | SOURCE_REQUIRED |
| Total | 66 | SOURCE_REQUIRED |

Next source action requires the owner's original exports, pasted messages, or accessible source document references containing each actual numbered passage, with author/date and provenance. Register source passages only after readback and ID matching; do not treat topic labels, summary evidence or author/date claims as original text. Do not close the source gate merely because all IDs have structural mappings.

## 2. Source-bound design interpretation

The proposals below elaborate the prior candidate dd5a349d65a734d8af6754d4d0786b95485ced42, the R1-F semantic matrix (blob 48abed3732b56d0c1bacbdeade9689272db1e108), and the four preliminary parent contracts from main 0fe59494c29042c4385be85f552ac8d0656ffe5f:

| Preliminary contract | Source blob |
|---|---|
| R3E_TRUST_AND_EVIDENCE_CONTRACT.md | `92c6f547bffba804822cd6f1888cd34cbd10c330` |
| R3E_FINANCIAL_FINALITY_CONTRACT.md | `b936201849c0731e872e90280bca902a310126b0` |
| R3E_RECOVERY_CONTRACT.md | `b6042e627060108497f68684d1b368e56b0752cf` |
| R3E_TENANT_AND_IDENTITY_CONTRACT.md | `c79829c0fb2fe525907e1b871611a24cacc924b9` |

Existing OD decisions are preserved. New precise wording, acceptance criteria, interpretations and unselected policy parameters are proposals requiring review; they do not amend owner authorization. In particular no new operational keys, provider requests, service selections, implementation changes, live migration/restore or workflows are authorized. All execution status remains NOT_RUN.

## 3. Residual canonical proposals (24/24)

### TE-REQ-01

**Proposed requirement.** Historical attestation, authenticated current-time assessment and latest-head continuity MUST each be reported as a separate predicate. Time evidence MUST identify source, observation and bounded uncertainty; unknown uncertainty MUST remain UNKNOWN. No timestamp alone establishes current authority.

**Acceptance evidence.** Review evidence shows separate outcomes and source/uncertainty metadata for every predicate. An absent time assessment leaves qualification unresolved.

**Remaining decision or evidence.** Current-time authority and its uncertainty policy remain to be approved; no service selected.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TE-REQ-02

**Proposed requirement.** A head record MUST identify its scope, chain, epoch, sequence, manifest digest, predecessor and issuance metadata. Evidence MUST identify the independently governed authority and the continuity assessment. A missing, conflicting or unconfirmed continuity result MUST retain HOLD; no local state alone is authority.

**Acceptance evidence.** Documented schema, authority/custody assessment and independent continuity result are present for a LAB evidence record; missing or conflicting assessments are marked unresolved.

**Remaining decision or evidence.** Selection and qualification of authority remain open; no operational anchor provision.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TE-REQ-03

**Proposed requirement.** Preserve historical canonical-v0 as a distinct format identifier; proposed canonical-v1 uses the existing defined JCS approach with exact integer values represented as decimal strings. The version and representation policy MUST identify what was serialized, and older evidence MUST NOT be silently reserialized.

**Acceptance evidence.** Version-specific archived byte vectors and independently produced canonical digest results agree before format qualification.

**Remaining decision or evidence.** Actual vectors and compatible format inventory remain NOT_RUN; no format migration.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TE-REQ-04

**Proposed requirement.** Root lifecycle policy MUST distinguish ordinary rotation, root replacement, compromise revocation and trust-epoch restart. It MUST document independent recovery authority, intended advance succession arrangements and effective revocation-time semantics. Historical validation MUST NOT be treated as current acceptance.

**Acceptance evidence.** An approved lifecycle policy and evidence inventory separately document historic validity, current decision and recovery authority. Missing independent recovery evidence remains unresolved.

**Remaining decision or evidence.** Root lifecycle and custody policy approval and LAB evidence outstanding; no keys created.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TE-REQ-06

**Proposed requirement.** The proposed 300-second criterion is a LAB-only temporal freshness budget. Define it as a bound on elapsed time between the authenticated observation and the evaluated issuance time, taking documented time uncertainty into account; boundary/uncertainty ambiguity is unresolved. It MUST NOT establish head continuity or count as observed performance.

**Acceptance evidence.** A review record identifies both time observations, units, uncertainty, applicable provisional limit and a separate continuity result.

**Remaining decision or evidence.** This interpretation is a proposal, not owner-approved policy or a measured service guarantee.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TE-REQ-07

**Proposed requirement.** A provider-neutral evidence record MUST identify evidence ID, version, provenance, scope, digest, custody domain, retention disposition and access accountability. Separate historical evidence preservation from new qualification; append-only policy alone MUST NOT be equated with immutability.

**Acceptance evidence.** Inventory associates evidence with source, accountable custodian, retention and verification result; missing provenance or custody assessment prevents qualification.

**Remaining decision or evidence.** Retention periods, storage providers and actual independence require approval; no external storage created.

Status: PROPOSED_ELABORATION / NOT_RUN.

### FF-REQ-01

**Proposed requirement.** Reconciliation MUST account for obligations by durable operation identity and budget scope. Evidence for the same obligation MUST be reconciled without double counting; distinct obligations MUST not be collapsed into a single aggregate maximum. Missing or conflicting attribution remains uncertain. An aggregate counter is supplementary.

**Acceptance evidence.** A synthetic accounting worksheet distinguishes same-operation records from distinct operations and preserves all unresolved obligations; its totals and per-operation attribution agree with documented accounting semantics.

**Remaining decision or evidence.** Worksheet execution and independent completeness evidence NOT_RUN.

Status: PROPOSED_ELABORATION / NOT_RUN.

### FF-REQ-02

**Proposed requirement.** Qualification MUST define the accountable boundary of cost-bearing paths and demonstrate independent coverage of documented authorized intents and their reconciliation records. Each identified path MUST have evidence or explicit unknown status; a missing path MUST NOT be treated as zero cost.

**Acceptance evidence.** A reviewed inventory accounts for every in-scope cost-bearing path and lists evidence or unresolved disposition per path; the reviewer can reconcile coverage totals with the independently documented boundary.

**Remaining decision or evidence.** Provider coverage inventory and actual evidence not executed; no new authority or paid requests.

Status: PROPOSED_ELABORATION / NOT_RUN.

### FF-REQ-03

**Proposed requirement.** Use the parent-defined dimensions C=committed, P=protected, X=external outcome, R=reconciled, with separate evidence and temporal/authority/reversibility metadata. X distinguishes executed, not executed, unknown and not applicable. Missing dimensions MUST remain unknown; no automatic retry or inferred timestamps.

**Acceptance evidence.** A record contains each dimension and evidence/disposition independently; unknown external outcome remains unresolved and grants no operational authority.

**Remaining decision or evidence.** Exact service-specific evidence types require reviewed mappings, not inferred provider acknowledgements.

Status: PROPOSED_ELABORATION / NOT_RUN.

### FF-REQ-05

**Proposed requirement.** Existing reserved, finalized, uncertain and safety-reserve meanings MUST be preserved within their actual ledger namespaces. Restored availability MUST NOT be accepted without a documented operation-level reconciliation and independent counter check; neither calculation grants authority.

**Acceptance evidence.** A synthetic review worksheet identifies pre/post values by namespace, unresolved amounts, per-operation attribution and independent comparison. No unexplained increase is accepted.

**Remaining decision or evidence.** Complete ledger field mapping and observed reconciliation remain separate native evidence.

Status: PROPOSED_ELABORATION / NOT_RUN.

### FF-REQ-06

**Proposed requirement.** Provider capability profiles MUST distinguish documented support, documented absence and unknown for operation identity, outcome lookup, historical usage and reconciliation evidence. Profile records MUST identify provider, version/source, scope and observation date; absent capability evidence implies UNKNOWN only.

**Acceptance evidence.** Each in-scope profile lists evidence for each capability and distinguishes unknown from unsupported; an unknown outcome is not assigned confirmation from a profile alone.

**Remaining decision or evidence.** Provider profiles not yet qualified; no provider call or financial activity.

Status: PROPOSED_ELABORATION / NOT_RUN.

### RC-REQ-02

**Proposed requirement.** Recovery generation identifies a restore lineage; barrier generation identifies admission restriction history; trust epoch identifies the trust-root lifecycle. The three MUST remain distinct, have explicit accountable authority and continuity evidence, and MUST NOT be inferred from each other or restored local state alone.

**Acceptance evidence.** A reviewed manifest inventory records all three identifiers and their separate evidence provenance, lifecycle and authority decisions; unresolved continuity retains HOLD.

**Remaining decision or evidence.** Authority and storage choices deferred to design approval; no native restore executed.

Status: PROPOSED_ELABORATION / NOT_RUN.

### RC-REQ-03

**Proposed requirement.** Recovery evidence MUST classify logical recovery, physical PITR and production qualification separately, record exact PostgreSQL version, target identity, durability configuration, environment and measured values. For the targeted LAB, PG18.7 is required by existing design; PG16 evidence remains informational. RPO is recorded as observed loss relative to declared target, RTO as measured elapsed recovery and verification durations with boundary definitions.

**Acceptance evidence.** A native LAB evidence record identifies exact versions and measurements with units and explicitly separates preparation, recovery and verification; no unmeasured RPO/RTO claim.

**Remaining decision or evidence.** Native test parity and measurements remain NOT_RUN; no workflow change.

Status: PROPOSED_ELABORATION / NOT_RUN.

### RC-REQ-04

**Proposed requirement.** Backup encryption assurance and recoverable independent key custody assurance MUST be evaluated separately. Evidence MUST identify backup scope, approved custody/retention policy, accountable roles and recovery verification result without including secret material. Missing either assurance prevents qualification.

**Acceptance evidence.** A reviewed synthetic evidence record has separate encryption and custody dispositions, backup provenance and recovery outcome; no secret values are included.

**Remaining decision or evidence.** Provider/key lifecycle decisions and actual backup/recovery qualification pending; no operational keys.

Status: PROPOSED_ELABORATION / NOT_RUN.

### RC-REQ-05

**Proposed requirement.** Recovery records MUST distinguish PENDING, RUNNING, INCOMPLETE, VERIFIED and FAILED. PENDING means no execution established; RUNNING means execution underway; INCOMPLETE means required evidence or outcome remains unresolved; VERIFIED means all declared recovery predicates verified for the exact target; FAILED means an observed failure. A new review/attempt MUST preserve the preceding record. No state transition itself releases HOLD.

**Acceptance evidence.** A transition review table covers each state, declared entry evidence, accountable review and invariant that holds remain active. Missing required predicates never yield VERIFIED.

**Remaining decision or evidence.** State vocabulary is design-only; transition authority and native test evidence require approval.

Status: PROPOSED_ELABORATION / NOT_RUN.

### RC-REQ-07

**Proposed requirement.** Recovery evidence MUST identify database identity, timeline, declared recovery target, observed position, manifest digest and recovery generation. The record MUST distinguish requested target from observed outcome; position alone is insufficient to establish equivalence.

**Acceptance evidence.** A review record includes those typed/documented fields and separately records target consistency, manifest provenance and observed recovery status. Unresolved target identity stays unqualified.

**Remaining decision or evidence.** Manifest schema/interface and native observations remain pending; no restore performed.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TI-REQ-01

**Proposed requirement.** Inventory actual identity relations, ownership scopes, account linking, session/token classes, deletion semantics and internal/public identifiers with exact source reference and applicability. Every in-scope entry MUST identify lifecycle and authority or explicit unknown; do not infer tenancy solely from an owner field.

**Acceptance evidence.** Inventory review enumerates source scope and evidenced inclusion/exclusion, with each lifecycle field accounted for. Explicit unknown entries prevent completeness claims.

**Remaining decision or evidence.** R1-F core identity correction retained; exhaustive inventory not claimed.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TI-REQ-02

**Proposed requirement.** Separate durable business/public identity from internal database keys and sequences. Continuity assessment MUST document prior and restored identity scope, relationship provenance and collision/reuse policy; unresolved identity conflicts prevent qualification.

**Acceptance evidence.** A design review record distinguishes durable identities from internal keys and documents how uniqueness/continuity will be evidenced for each inventory class; no unverified identity can acquire new authority.

**Remaining decision or evidence.** Sequence-specific policy, schema inventory and native evidence pending.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TI-REQ-04

**Proposed requirement.** Ownership and deletion continuity MUST be evaluated against authoritative lifecycle evidence, not referential integrity alone. Record relationship scope, lifecycle disposition and evidence of unresolved ownership/deletion conflicts; incomplete lifecycle assessment retains HOLD.

**Acceptance evidence.** A reviewed lifecycle inventory distinguishes active, transferred, deleted and unresolved associations and records the applicable authority/evidence for each; unresolved cases remain unqualified.

**Remaining decision or evidence.** Authority/source selection and complete lifecycle review pending.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TI-REQ-06

**Proposed requirement.** Account linking, deletion and ownership transitions MUST have separate lifecycle records and approval/evidence requirements. A restored data record alone MUST NOT establish present permission or revive deleted/revoked authority; ambiguities remain unresolved.

**Acceptance evidence.** A document review enumerates applicable lifecycle transitions, scope, accountable decision, evidence and unresolved outcome by inventory class. No transition is assumed from restored state alone.

**Remaining decision or evidence.** Actual implementation inventory and lifecycle evidence pending.

Status: PROPOSED_ELABORATION / NOT_RUN.

### TI-REQ-07

**Proposed requirement.** The inventory MUST identify configured session storage/termination, expiry policy, logout semantics, credential/token classes and relevant account-linking policy with source/version and runtime evidence status. Do not equate configuration discovery with deployed behavior.

**Acceptance evidence.** For each discovered class, a source-based row includes lifecycle, authority, expiry/termination, applicability and evidence gaps. Unknowns block completeness.

**Remaining decision or evidence.** Complete runtime and source inventory remains pending, no live session access.

Status: PROPOSED_ELABORATION / NOT_RUN.

### QR-REQ-01

**Proposed requirement.** Every historical ID MUST have stable namespace, source identity/location/date, disposition, requirement association and residual action. Missing original text MUST retain SOURCE_REQUIRED; title, summary and a reported source locator do not constitute original passage verification.

**Acceptance evidence.** Set equality against 141 IDs, uniqueness and per-ID disposition are checked; original-text closure requires actual passages and provenance or separate explicit owner acceptance of provisional registration.

**Remaining decision or evidence.** 66 original passages remain missing; neither structural coverage nor new design wording closes them.

Status: PROPOSED_ELABORATION / NOT_RUN.

### QR-REQ-02

**Proposed requirement.** Qualification evidence MUST distinguish candidate code SHA/tree, harness identity, execution context, run/attempt/job identity and individual test inventory/outcomes including skips and reasons. Source and artifact/evidence references MUST be attributable; job success alone cannot establish test identity.

**Acceptance evidence.** A record contains all identities, enumerated tests and status/reasons; mismatch or missing identity remains unqualified. Evidence about one candidate must be registered separately from that candidate.

**Remaining decision or evidence.** Prior GitHub job results verified; per-test inventory and actual checkout/harness evidence pending.

Status: PROPOSED_ELABORATION / NOT_RUN.

### QR-REQ-04

**Proposed requirement.** Each independent D2-01 through D2-14 parent gate MUST retain its own evidence requirement, exact parent identity, result, reviewer and blocking applicability. Predecessor results MAY be recorded separately but not promoted into native D2 execution; D2-14 deferral, if approved, is limited to the documented scope.

**Acceptance evidence.** A gate register has one disposition and evidence reference per D2 ID; missing required gates block R3-E-B and no final operational decision changes.

**Remaining decision or evidence.** Independent parent qualification not performed; D2-14 disposition remains subject to approved scope.

Status: PROPOSED_ELABORATION / NOT_RUN.

## 4. Recovery-state review boundaries (RC-REQ-05)

This is a documentation review model, not an implementation or operational authorization.

| Recorded state | Required review disposition | Hold invariant |
|---|---|---|
| PENDING | No accepted execution yet; target/scope documented | Active |
| RUNNING | Identified execution in progress; evidence incomplete | Active |
| INCOMPLETE | Missing predicate, observation or unresolved outcome | Active |
| VERIFIED | All declared recovery predicates verified for this target and separately reviewed | Active |
| FAILED | Observed failure recorded without erasing prior evidence | Active |

A subsequent attempt or correction is a separate attributable record. No inferred success, automatic operational admission, or automatic release follows from any row. Financial, governance, tenant and trust predicates retain separate dispositions.

## 5. Design acceptance and residual disposition

All 24 R1-F PARTIAL IDs have a proposed elaboration and a reviewable acceptance-evidence criterion in this addendum. The other 12 already registered design requirements remain unchanged. This is coverage of the proposed documentation wording, not confirmation of semantic closure by the owner or a claim that the outstanding source, inventory, authority selection, measurement, implementation or execution gaps are resolved. No test is marked PASS by this document.

The R1-F 15 residual risks remain open; the 66 SOURCE_REQUIRED rows are unchanged. Do not collapse independent design, source, execution, merge and operational decisions into a single PASS.

## 6. Documentation merge readiness

| Gate | State at R1-G registration |
|---|---|
| R1-F exact candidate/preview raw tree equality | VERIFIED for R1-F |
| R1-F four workflow results and 15 job conclusions | VERIFIED for R1-F; 14 success, one expected skip |
| All 141 historical IDs retained and unique | VERIFIED at R1-F |
| Original source recovery | BLOCKED: 66 source passages not retrieved |
| Residual design elaboration coverage | 24/24 PROPOSED_ELABORATION; acceptance pending |
| All 36 execution requirements | NOT_RUN |
| New R1-G SHA/tree/preview and required check results | PENDING on registration |
| Ruleset | Active, 13 required contexts, zero bypass, including merge-authorization |
| Exact-head owner merge authorization for #874 | NOT_GRANTED |
| Independent R3-D-R2 qualification | INCOMPLETE |
| Documentation merge readiness | BLOCKED pending source/semantic disposition, exact new-head checks and separate owner authority |

Alternative preliminary documentation registration (if the owner later explicitly elects it) must disclose every remaining source and design gap, bind exact head and tree, satisfy the existing required repository checks, and have no qualification effect. Prior authorization for PR #873 is not transferable. No merge executed.

LIVE_RELEASE_HOLD = PRESERVED (policy; runtime not read)  
FINANCIAL_OPERATIONAL_HOLD = PRESERVED (policy; runtime not read)  
SECURITY_CONTROLS = NO_CHANGE  
FINANCIAL_CONTROLS = NO_CHANGE  
R3-E-B = BLOCKED  
FINAL_OPERATIONAL_DECISION = NO_GO
