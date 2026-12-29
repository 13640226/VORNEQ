# VORNEQ — Deployment Drift Reconciliation R5
## Mandatory Deployment Authority V1 — Formal Specification & Threat Model

**Document ID:** VORNEQ-DEPLOY-DRIFT-RECONCILIATION-R5-SPEC-V1  
**Date:** 2026-12-29  
**Status:** DESIGN_ONLY / PROPOSED / OWNER_REVIEW_PENDING / NOT_IMPLEMENTED / NOT_QUALIFIED  
**Repository:** 13640226/VORNEQ (GitHub repository ID 1353191076)  
**Baseline main:** `c58ae6385838f15a285249bd0606f441fb1c6f52`  
**Tracking:** [#448](https://github.com/13640226/VORNEQ/issues/448), [#934](https://github.com/13640226/VORNEQ/issues/934) (both open at R5 readback).  
**Companions:** [Findings register](DEPLOYMENT_AUTHORITY_R5_FINDINGS_V1.md), [Acceptance contract](DEPLOYMENT_AUTHORITY_R5_ACCEPTANCE_V1.md).

This is a proposed normative contract for review, not an adopted policy or executable authorization. MUST/SHALL specify intended future behavior; they do not represent existing or proven controls. This package was drafted by the AI assistant on the Owner's instruction; it is not an independent review or a signature by the Owner. No R5 control has been implemented or executed. No operational configuration, credentials, workflow, application, database, migration, production traffic or Worker change is in scope. No merge or deploy authorized.

## 1. Evidence boundaries and historical record

Evidence labels: STATIC_SOURCE_FINDING means direct inspection at a stated baseline, not a live test. HISTORICAL_REPORTED_EVIDENCE means prior evidence recorded in a source; it is not a new independent provider readback. DESIGN_INFERENCE and PROPOSED_CONTROL are not proof. NOT_VERIFIED, NOT_EXECUTED and INDEPENDENTLY_VERIFIED are distinct. R5 checked GitHub metadata, the indicated files and the R3 issue records, but did not re-query the live provider or Deployment REST ledger. The R4 adversarial review underlying AR4-01..12 was document-only and not independent.

Historical record (read back from #448 and #934, not newly verified provider facts):
- 2026-12-26 Staging service srv-dbm7dvc9v7es7393g70g; target SHA 75d60bc2aebd4a01e35fa02826d59a5f3ca973ce.
- Render dep-dcnt8a5ckfvc73evm6sg (API, 14:50:16Z, deactivated at historical observation) and dep-dcntb2ks728c73fd52dg (manual, 14:56:10Z, live at historical observation). Both were associated with account usr-da71asm1egvs73f1fehg, but human identity, originating credential/client and distinct one-use consumption remain unverified.
- Two PR #930 comments reference OWNER-AUTH-STAGING-PR930-20261226-01. They do not prove separate valid machine-form grants or one-use consumption.
- R3 reported HTTP 200 / [] for the exact target in GitHub Deployments (staging and all environments); 99 extant staging records, no continuation and no target match. This means absence at readback, not proof no record ever existed.
- Previous controlled Deployment 8847878879, status 25829015683, SHA c999077fd3d563b1d20c6d404c217f1f7b908fdd, correlated Render dep-dcnauql6e07s73fdcdj0 (not cryptographically bound).
- [R3 #448 evidence](https://github.com/13640226/VORNEQ/issues/448#issuecomment-8190279991); [R3 #934 cross-reference](https://github.com/13640226/VORNEQ/issues/934#issuecomment-8190291676). Owner acknowledged historical controlled-path nonconformity only. DRIFT=OPEN; no finding of malicious activity or lack of any historical owner intent. Do not repair history by creating a new deployment, grant or SUCCESS status.

## 2. Policy precedence and identities

R5 corrects an earlier R4 ambiguity: the original #448 Dashboard wording is historical. The later owner-reaffirmed D05 policy is documented by merged [PR #899](https://github.com/13640226/VORNEQ/pull/899) and [the reconciliation document](OWNER_DEC_DEPLOY_PATH_01_RECONCILIATION_20261222.md), present on baseline main. Ordinary deployments remain personally initiated by the Owner through the official GitHub Actions Deploy workflow, with separate valid exact-SHA authorization and all gates. No AI-triggered deploy, direct Dashboard, API or alternate hook workaround. The reconciliation document still labels itself a pending proposal internally; merging the document is not evidence of hosted enforcement. R5 neither rewrites historical wording nor establishes a new execution route. A future transition to the authority requires explicit prospective adoption, precedence resolution and separately authorized implementation, migration and qualification. The existing [external attestation proposal](G4_EXTERNAL_RENDER_DEPLOYMENT_ATTESTATION_CONTRACT_V1_PROPOSAL.md) remains design-only, disabled by default; no exception is activated.

GitHub metadata readback: login "13640226", numeric user ID 199411505, repository ID 1353191076. Do not parse the numeric-looking login as the immutable account ID. The signing key is not established by this metadata or by an assistant posting through the account. Enrollment must bind independently verified human Owner authority, current account ID, public key and key epoch. No credentials or keys are provisioned by R5.

Existing C02, SC_07, GOV_BREACH_01 and unresolved HARD_STOP authority questions remain open; no waiver of other program gates. Production requires separately qualified staging evidence, separate Owner grant, and all independent release/DB/financial/Worker gates. Staging and Production service IDs in baseline source are srv-dbm7dvc9v7es7393g70g and srv-dadn07eq1p3s73eccau0 respectively; future enrollment must read back actual workspace/service mapping and effective permissions, not rely on historical constants.

## 3. Threat model and trust boundaries

Assets: Owner signing authority, immutable candidate provenance, policy and HOLD integrity, one-use ledger, deployment credential, provider receipt, release eligibility, independently controlled operational resources. Threats: repository contributor changing workflow/checks; compromised GitHub workflow; compromised executor; compromised Render credential; privileged Render administrator/root; compromised release spoofing health or using secrets; ledger rollback/corruption; network ambiguity; stolen signing key; stale/split-brain executor. Trust dependencies: hardware/secured Owner key custody, qualified immutable evaluator, transactional storage, independent checkpoint witness, constrained credential broker/dispatch boundary, authenticated provider readback, independent activation gate, trustworthy time, provider and authority infrastructure.

L1 Owner trust root issues/revokes prospective signed grants, never delegates signing capability to the executor. L2 trusted evaluator validates policy/evidence and authorizes reservation, pinned to an approved digest, not a mutable main checkout or candidate executable code. L3 ledger and exclusive dispatch boundary persist intent and consume one grant; only the narrow dispatch boundary may hold provider write capability. L4 read-only verifier independently retrieves source/provider records and reconciles exact identities; it cannot manufacture SUCCESS. L5 activation authority outside application control enforces traffic/credentials/financial/Worker barriers. Separate credentials, service identities, storage namespaces and grants per environment; staging authority must not write Production. Minimize privileges, separate administrative credentials from daily execution, and deny direct access wherever the provider permits. Root/admin, provider infrastructure and collusion remain explicit residual trust assumptions, not solved by signing alone.

## 4. Normative objectives and invariants

P1 mandatory execution authority: every deployment-capable channel must be inventoried and proven blocked or subject to the same authority; otherwise P1 is NOT_QUALIFIED (or DETECT_AND_CONTAIN only if independent containment is actually proven). P2 single-use: at most one committed reservation and one authorized dispatch attempt for a scoped grant. No guarantee of exactly-once provider effects without verified destination semantics. P3 activation: execution, receipt, technical verification, release eligibility and operational activation are distinct. P4 evidence integrity: traceable, retained, independently witnessed events including failures and ambiguous outcomes.

I1 no dispatch without active, prospective, exact-scope signed grant and current gates; no implicit grant from CI, Issue comment, risk acknowledgement, manifest, PR merge or historical event. I2 one unique grant ID/nonce globally within enrolled repository and policy domain; at most one reservation per grant; at most one unresolved attempt per workspace/service, across executor generations. I3 consumed/revoked/expired IDs never return to ACTIVE; grant replay (including across environment or epoch) denied. I4 UNKNOWN is not MISMATCH, NOT_FOUND or FAILED; UNKNOWN cannot produce positive eligibility. I5 no retry/resend after dispatch intent has been committed, including crash before send. I6 no success declaration from HTTP 2xx, GitHub status, application health or SHA prefix alone. I7 active mandatory HOLD or unverifiable required condition denies reservation/dispatch/activation. I8 no historical evidence modification, concealment, retrospective grant or false status. I9 a same-SHA redeploy and rollback default DENY; no reuse. I10 no operation from stale/unqualified policy worker; a local lock is not provider fencing.

## 5. Proposed grant wire contract

Use an unambiguous canonical signed object; proposed profile JSON RFC 8785 canonicalization and Ed25519, subject to security review and explicit adoption. Reject duplicate/unknown fields, malformed UTF-8, ambiguous timestamps, unapproved algorithms and noncanonical identity encodings. Sign a domain-separated byte representation, e.g. fixed ASCII protocol identifier + NUL + canonical payload, not the signature field itself. Key ID, algorithm version, schema version and domain are bound to payload and trust registry; unknown version -> DENY. Do not sign a mutable pointer or inferred SHA. Required fields:

| Field | Rule |
|---|---|
| schema_version, protocol_domain, key_epoch | approved exact versions |
| authorization_id, nonce | independently generated unique identifiers; no reuse |
| owner_key_id, owner_account_id | enrolled key/identity; numeric account ID vs login distinct |
| repository_id, repository_full_name | immutable ID and expected name; mismatch/transfer -> deny/re-enroll |
| environment, provider, workspace_id, service_id | exact enrolled scope, never caller supplied alone |
| commit_sha, tree_sha, artifact_digest | full 40 hex git identities, typed cryptographic artifact digest with exact algorithm; no prefix |
| config_manifest_digest, evidence_manifest_digest | canonical sanitized config and evidence digests, no secret values |
| evaluator_digest, policy_epoch | trusted pinned verifier and current monotonic policy version |
| operation | DEPLOY, REDEPLOY or ROLLBACK; latter two denied absent adopted exception policy |
| issued_at, not_before, expires_at | UTC canonical timestamps; interval and clock skew bounded |
| signature | verified against independent enrolled key with approved version |

Conditional proposals are not active grants. Only independently enrolled, signed, ratified ACTIVE grants can be admitted. Proposed engineering defaults (not operationally approved): grant TTL <= 30 minutes, trusted clock skew <= 5 seconds, gate evidence age <= 60 seconds, monitor interval <= 30 seconds, activation lease <= 60 seconds. R5 does not claim feasibility; measure and approve bounds before qualification, reject unset/expired bounds, use monotonic elapsed time for leases and trusted UTC for signatures. A clock step, unavailable trusted time, stale witness or unbounded propagation freezes new dispatch and denies new/renewed leases. Revocation or HOLD is authoritative at commit order locally; no promise of instantaneous remote cancellation.

A missing/non-attestable artifact digest is NOT_VERIFIED, never a placeholder digest. R5's strict production profile denies activation if the provider cannot bind the approved artifact to the running instance. Source-only provenance may be evaluated only under a separately proposed lower assurance profile with explicit residual risk; it cannot qualify P3 or Production under this specification.

## 6. Atomic admission, intent and state machine

Dedicated isolated authority datastore; no implicit use of application DB, C02 closure, or live migration. Proposed serializable transaction (or proved equivalent) with durable commit/WAL, row locking and uniqueness constraints on grant ID, nonce, attempt ID and per-service unresolved slot. Grant states DRAFT/CONDITIONAL/ACTIVE/CONSUMED/REVOKED/EXPIRED/REJECTED; CONSUMED is irreversible, and later revocations are additional tombstones not state resurrection. Attempt states RESERVED -> DISPATCHING -> PROVIDER_ACCEPTED -> VERIFIED -> RELEASE_ELIGIBLE; terminal or quarantined FAILED/UNKNOWN/MISMATCH; these are not grant states. DISPATCHING is a durable one-shot marker written before any network side-effect. Record a terminal negative even on failure. UNKNOWN holds the service slot until authenticated reconciliation and explicitly authorized recovery. No automatic transfer or resend, not even if a process died prior to actual network send.

Admission algorithm (specification, not code):
1. Read complete authoritative scope, trust registry, policy epoch, Owner revocation, every applicable HOLD, exact main membership, exact official CI run/job attempt identities, current staging qualification if Production, target live identity and service slot. Bind signed evidence snapshot/digests and freshness; any unavailable/conflicting result denies.
2. Within serializable admission transaction verify current local epoch/revocations/HOLD gate version and uniqueness, signed grant, evidence digest/freshness, target and unresolved slot. If eligible, atomically insert attempt/reservation and mark consumed; store intent. Commit, read back and obtain independent checkpoint acknowledgement before external side-effect.
3. At the single credential-bearing dispatch boundary authenticate executor/current generation, revalidate current scope, policy, revocations and HOLD/evidence immediately before durable DISPATCHING marker; refuse changed/unavailable/stale state. The local dispatch marker serializes against local revocation ordering. A remote policy change after local linearization remains a residual external race: no promise of atomicity across systems; stop further activation and treat as incident if contradictory evidence arrives.
4. Send one exact-SHA, exact-service request only with approved destination and transport behavior; no library, proxy, redirect, application, workflow rerun or outbox automatic retry. Avoid forwarding secret tokens to redirected destinations. Verify provider API semantics, response format and request identity before qualification. Record raw response safely, persist receipt, checkpoint. Missing/ambiguous response, failed receipt persistence or lost witness -> UNKNOWN (not safe failure). No broad legacy hook fallback.
5. The verifier independently reads provider receipt and official GitHub record, including complete pages and provenance. GitHub evidence publication is a distinct step; lost/failed publication forbids activation and does not permit a new dispatch. No synthetic SUCCESS. Successful technical reconciliation alone is RELEASE_ELIGIBLE, not live release authority.

Revocation: irreversible append-only tombstones bind grant ID, key epoch and scope; a key or policy epoch invalidation invalidates outstanding grants/leases. Local revocation ordered before reservation/dispatch denies it; after dispatch begins no claim to cancel provider side-effect, but deny activation/renewal, preserve evidence and escalate. Deleting/editing comments cannot undo a tombstone; a new grant is a new ID, never restoration. Emergency denial authority may freeze gates without granting execution authority; exact governance/escalation approved separately.

## 7. External effects, fencing and recovery

Transactional admission does not include Render. Distinguish committed reservation, durable dispatch intent, request attempt, provider side-effect and activation. At most one local reservation does not ensure at most one provider effect. Fencing requires enforcement at the actual write boundary: if a provider or independently controlled credential-bearing gateway cannot reject stale generation/old sessions, local leases alone cannot give safety. No unattended failover in that case; freeze service, isolate old executor and credentials under separately authorized recovery, reconcile both ledgers and ensure old dispatch cannot still arrive before a fresh grant can be considered. If an outstanding network effect cannot be resolved, HOLD persists. No promise that a rotated credential cancels an already accepted request.

Provider recovery cannot safely infer absence from a single missing receipt or time/SHA match. Classify positive receipt, definitive rejection/no side-effect only if justified by provider contract and complete authenticated evidence, or UNKNOWN. An attempt can be archived after review, but its grant remains consumed forever; release of an unresolved slot requires a separately signed recovery decision and evidence of isolation/reconciliation, not another deploy. Default no same-SHA redeploy; any future authorized REDEPLOY/ROLLBACK requires distinct signed operation with exact target, independently qualified safe version, reason and incident linkage, gate compliance and ratified policy. No automatic rollback or migration.

## 8. Provider capability qualification and runtime boundary

Before an implementation proposal is approved, document current account plan, roles/effective permissions, workspace/service bindings, dashboard/API/hook/auto-deploy/PR-preview/Blueprint/service update/restart/rollback/connected application/legacy credential capabilities, audit coverage and provider receipt/idempotency/fencing semantics. Read-only inspection only when authorized; negative live tests require separate disposable infrastructure and Owner authority. No provider capability is asserted from docs or historic configuration alone.

A privileged administrator or provider root may bypass local controls. P1 must remain unqualified where such paths are not technically controlled under the declared threat model. DETECT_AND_CONTAIN is only a separately qualified limited mode, not a substitute for P1. If provider path exclusivity or independent containment cannot be demonstrated, RELEASE_GATE remains NO_GO; assess alternative infrastructure/design before implementation. Do not weaken existing holds or treat provider capability uncertainty as acceptance.

The independent activation authority must mediate all protected traffic and capability use, not merely application self-reported health. Bind independently attested running instance/artifact, service, provider deployment ID, exact SHA, consumed grant, policy epoch and short-lived activation lease. An untrusted application cannot mint its own lease or retain control of the enforcing gateway, database/account credentials, AI-provider or financial tokens, queue/Worker identity. Direct Render URLs, internal service paths, backgrounds, scheduled tasks, cached credentials and established connections must be demonstrably blocked or constrained. Every protected operation requires current independent entitlement; lease expiration/failure denies new or renewed use; in-flight effects and safe drain are residual availability/safety questions requiring an approved incident runbook. Do not stop or quarantine current services on the strength of this design. If credentials cannot be independently revoked/gated or artifact/instance cannot be attested, P3 is not qualified.

## 9. Evidence ledger, monitoring and trust-root recovery

Ledger records append-only stable IDs, sequence, prior hash, canonical event digest, signer, timestamps, exact scopes, outcomes and raw redacted evidence references. Independent witness anchors monotonic repository/policy/service checkpoints outside the authority DB and executor admin domain. Hash chaining alone is not anti-rollback. On startup and before side-effects compare with latest authenticated external checkpoint; stale/missing/inconsistent state freezes dispatch and activation. Recovery from backup must preserve all consumed grants, revoked key/grant tombstones, policy epochs, unresolved attempts and witness monotonicity. Do not rewrite history; restore by evidenced reconciliation or remain held. Protect raw sensitive logs in access-controlled storage; public GitHub contains only nonsecret hashes/IDs and redacted summaries. Retention and key/witness rotation must be specified and tested.

GitHub Deployment and status records are documentary cross-platform evidence, not the single-use authority. Require authorized publisher identity, exact deployment ID, full SHA, service, artifact, attempt/grant linkage, status sequence and independently verified provider receipt. Complete pagination (next links, deduplication, bounded time and consistent snapshot/re-read); null/malformed/partial, duplicate conflicts or stale evidence -> UNKNOWN. A forged SUCCESS, SHA prefix or identical timestamp is insufficient. Verify exact official deployment CI workflow identities/attempts; baseline deploy controller requires 10 contexts (9 matrix + dependencies), not the separate 13-context merge control. Preserve additional governance gates; final policy set explicitly approved, not inferred from a green status.

Monitoring emits independently observable heartbeat with policy epoch, scope and evidence freshness. Missing base URL, errors, expired heartbeat, unavailable pages, corrupt witness or alerts lost trigger independent fail-closed lease/admission logic, not silent skip. Alerts alone are detection, not enforcement. Existing services require a separate safe-continuity policy; no unconditional shutdown from ambiguous remote state without defined safeguards. Key compromise freezes new admissions, invalidates affected epochs/leases and requires independent recovery, re-enrollment and checkpoint validation; do not allow compromised executor to rotate Owner key.

## 10. Decision table and qualification sequence

| Situation | Decision |
|---|---|
| missing/invalid signature, key, policy, grant, exact scope, verified CI or applicable staging evidence | DENY |
| consumed/revoked/expired grant; already-live SHA without ratified separate operation | DENY |
| mandatory HOLD active, unknown gate, bad ledger/witness/time | DENY; no dispatch |
| provider status/receipt absent, ambiguous, stale or mismatched | UNKNOWN/HOLD; no retry or activation |
| unapproved direct deployment, contradictory evidence | INCIDENT / QUARANTINE_REQUIRED (proposed independent containment only) |
| exact identity and reconciled successful receipt with separate valid release decision | RELEASE_ELIGIBLE; activation only under independent current lease and all gates |
| monitoring or revocation propagation unavailable/unbounded | deny new admissions and new/renewed activation |

Stage gates:
- G0 R5 Owner review of documents only. No adoption, merge, implementation or test permission implied.
- G1 Owner prospectively ratifies governance precedence, trust root, target service scopes, threat model and residuals; evaluates provider feasibility, isolated authority DB design and approved bounds/cost envelope. Require evidence before implementation permission.
- G2 separately authorized implementation candidate in isolated branch; no switch of current runtime path, no new privileged workflows/secrets by virtue of this document.
- G3 separate LAB authorization and isolated synthetic tests, then separately approved disposable provider tests; all 35 groups with exact identity and raw evidence. No Production test.
- G4 independent review/evidence readback and qualification; any required test NOT_EXECUTED, FAIL, BLOCKED or missing evidence means corresponding gate NO_GO. C02/SC_07/HARD_STOP and other controls remain separate.
- G5 explicit prospective Owner decision for actual deployment/activation per current governance, only after all applicable holds resolved by competent authority. R5 is not that decision.

Owner decisions pending: D01 confirm future owner-initiated authority and explicit adoption path (current ordinary path remains #899); D02 provider privilege and fallback feasibility; D03 authority storage isolation, witness, key custody and recovery; D04 artifact/activation boundary and continuity/incident handling; D05 policy for redeploy/rollback, bounded freshness and test scope/cost. No permission is inferred from drafting this proposal. Complexity/cost is to be measured with provider/account capabilities before building; do not purchase resources.

## 11. Status and source traceability

R5 source readback at baseline: [deploy.yml](../../.github/workflows/deploy.yml), [deploy_control.py](../../scripts/deploy_control.py), [deploy-watch.yml](../../.github/workflows/deploy-watch.yml), [existing audit](../audits/ops09a-20261204/DEPLOY_WATCH_CODE_AUDIT.md). Source findings and design inferences are distinguished in the companion register. Earlier R4 source assessment and R3 reports are not independent acceptance tests. No current live provider configuration was read in R5.

```text
R5_DESIGN=PROPOSED_OWNER_REVIEW_PENDING
R5_IMPLEMENTATION_GO=NO
MANDATORY_DEPLOYMENT_AUTHORITY=NOT_QUALIFIED
DUPLICATE_PREVENTION=NOT_VERIFIED
FAIL_CLOSED_ENFORCEMENT=NOT_VERIFIED
RUNTIME_ACTIVATION_GATE=NOT_IMPLEMENTED
DRIFT=OPEN
RETROACTIVE_AUTHORIZATION=NOT_GRANTED
LIVE_RELEASE_HOLD=PRESERVED
FINANCIAL_OPERATIONAL_HOLD=PRESERVED
ARCHITECTURE_FREEZE=HOLD
RELEASE_GATE=NO_GO
DEPLOY_GO=NO
MERGE_GO=NO
DATABASE_GO=NO
MIGRATION_GO=NO
LAB_AUTHORIZATION=NOT_GRANTED
```

Proposal != approval != execution authorization != verified evidence.
