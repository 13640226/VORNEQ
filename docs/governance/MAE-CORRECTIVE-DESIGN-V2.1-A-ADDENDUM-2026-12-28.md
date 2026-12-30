# VORNEQ-MAE-CORRECTIVE-DESIGN-V2.1-A
## Required Correction Addendum

**Date:** 2026-12-28  
**Parent design:** VORNEQ-MAE-CORRECTIVE-DESIGN-V2.1  
**Repository:** 13640226/VORNEQ  
**PR:** #943  
**Reviewed baseline (reported):** main/base `c58ae6385838f15a285249bd0606f441fb1c6f52`; PR head before this document `b258c30a221bff92bd37e9a49fb7183bc8d7bca4`  
**Status:** DESIGN_ONLY — OWNER ACCEPTED; NOT SOURCE-VERIFIED; NOT IMPLEMENTATION AUTHORIZATION

---

## 0. Governance and non-claims

The Owner has accepted this design addendum for registration as a governance artifact. This acceptance applies only to the design document.

This document does not:
- implement H-01, M-03, S-06, S-04, C-01, or H-02;
- qualify any storage, database ACL, checkpoint, GitHub Ruleset, Workflow, or evaluator;
- claim that any test in this document has been executed;
- authorize Storage/ACL audit, migration, LAB execution, Ruleset or Workflow changes, paid services, merge, or deployment.

`DESIGN_ACCEPTED != SOURCE_VERIFIED`; `CI_SUCCESS != ARCHITECTURE_APPROVAL`; `PR_DRAFT != MERGE_AUTHORIZATION`.

## 1. RCV2.1-1 — Independent Freshness Mechanism decision

Two independent Owner decisions are required:

- **OD-03a — Freshness Mechanism:** select the primary Gate enforcement mechanism.
- **OD-03b — Freshness TTL:** set the maximum acceptable age of an evaluation after the mechanism and threat model are understood.

TTL selection alone does not establish a Gate mechanism.

### Option A — Required Check Run

Use a check run with a defined GitHub App identity and a result attributable to the current evaluation as a required Ruleset check.

Prerequisites:
- live verification that the applicable Ruleset supports the required check identity and the needed pull-request and merge-queue behavior;
- exact App identity and check-name binding;
- proof that an earlier successful check cannot satisfy a later failed or missing evaluation;
- proof that the check is produced by the trusted evaluator and cannot be spoofed by an untrusted actor;
- readback of the exact check run, SHA, App identity, and conclusion.

Limitations: an Evaluation ID placed in a description, external ID, or URL is not by itself a freshness enforcement mechanism. A required check name alone does not prove trusted evaluator provenance.

Effort/cost: unknown; likely lower than introducing a separately hosted broker if existing GitHub capabilities suffice. No cost is approved.

### Option B — Independent Gate Broker

Use a separately governed component that reads qualified Ledger state and trusted Evaluator results and supplies the actual required Gate result.

Prerequisites:
- define whether this is a GitHub App or external service;
- establish its trust anchor, identity, permissions, availability objectives, and credential lifecycle;
- ensure its output is actually enforced as a Required Check in the merge path;
- prove fail-closed behavior on broker, Ledger, API, or network failure;
- verify pull-request and merge-queue integration.

Limitations: a broker outside the actual merge enforcement path is only monitoring. External hosting may add cost, latency, and operational dependencies. A broker outage must block merge rather than preserve an old success.

Effort/cost: medium to high and unknown pending architecture and no-cost feasibility assessment. No paid service is approved.

### Option C — Scheduled Re-evaluation

Periodic reevaluation is supplementary only. It does not independently close stale-success risk: schedule delivery or API failure can leave an earlier success visible. Option C alone is unacceptable as the primary Gate.

### Selection criteria and decision

Compare enforceability in the live Ruleset, identity binding, stale-success invalidation, merge-queue support, failure behavior, latency, operational burden, and cost. No option is pre-approved.

`OD-03a = OWNER_DECISION_REQUIRED`  
`OD-03b = OWNER_DECISION_REQUIRED`  
Until the chosen mechanism is implemented and its live behavior proven: `M03_FRESHNESS = NOT_QUALIFIED`.

## 2. RCV2.1-2 — Restore reconciliation timing

Before every evaluation that could produce ALLOW, the evaluator must establish that the Ledger is current and consistent with an independently governed checkpoint.

Required evaluation sequence:
1. Read the current independent checkpoint and its generation/version.
2. Read the Ledger's last sequence and digest.
3. Verify the integrity chain from the trusted checkpoint through the Ledger state used by this evaluation.
4. Verify that the snapshot used for the decision has not become invalid due to concurrent restore, failover, or checkpoint change.
5. If any read, integrity check, or consistency proof fails, return DENY.

A startup-only or event-only reconciliation is insufficient because a restore may occur after startup or before the next event.

### Cache restrictions

Caching a checkpoint is permitted only if its generation/version is explicit, its maximum validity is bounded, and invalidation is reliable on restore, checkpoint change, integrity error, timeout, or loss of trust. A cache without proven invalidation cannot support ALLOW. Cache expiry or uncertainty means DENY.

A hash chain alone cannot detect rollback to an older internally valid backup. Detection requires a monotonic checkpoint in a separate trust/administrative domain. If that independence or currentness cannot be proven, `RESTORE_INTEGRITY = NOT_VERIFIED` and S-06 remains NOT QUALIFIED.

Reconciliation on every ALLOW-capable evaluation is the design requirement; performance optimization is subordinate to the integrity guarantee and requires separate evidence.

## 3. RCV2.1-3 — Comment Edit and Delete semantics

Only the original `issue_comment:created` event payload may be interpreted as an authorization or revocation command.

### Edited events

- `issue_comment:edited` is an audit event only and creates no Authorization or Revoke state transition.
- An edit does not replace, rewrite, or invalidate the original Created event.
- The original Created payload and digest remain authoritative for that source event.
- A changed body under the same source comment/event identity must not be interpreted as a new authorization.
- If the original Created event has not been durably ingested, an Edited event cannot substitute for it.
- A conflict between an already-ingested original payload and a later payload attributed to the same source identity is recorded as an event conflict and results in DENY for the affected evaluation.

### Deleted events

- `issue_comment:deleted` is audit-only.
- Deletion cannot remove or reverse an already persisted Authorization or Revoke.
- Deletion cannot be used to infer that no Revoke existed.
- If the original Created event is missing, Delete does not repair or replace it; the affected state remains indeterminate and Gate decision is DENY.

### Combined Created → Edited → Deleted race

The Created payload must be independently persisted before it can affect authorization state. Edited/Deleted events never create state transitions. If Created delivery or durable ingestion is missing or uncertain, later Edited/Deleted payloads cannot produce ALLOW. This design does not claim GitHub guarantees delivery of every event; missing or unconfirmed intake is fail-closed.

## 4. RCV2.1-4 — Event concurrency and ordering

GitHub Actions `concurrency.group` with `cancel-in-progress: false` may reduce overlapping runs but **does not guarantee FIFO event processing**. It is not a security proof of event ordering.

The authoritative ordering and lifecycle rules must be enforced transactionally in the Ledger, independently of workflow scheduling:

- Every Authorization has a unique immutable `authorization_id`.
- Every Revoke is bound to that exact ID and creates a durable tombstone.
- A Revoke received before its Authorization creates/preserves a tombstone for that ID.
- A later-arriving Authorization with the same ID cannot erase or supersede that tombstone.
- Reauthorization requires a new ID and a new explicit owner-authenticated event.
- Ledger sequence represents registration/commit order, not necessarily real-world event occurrence time.
- Wall-clock timestamps alone do not establish causal order.
- Ambiguous, conflicting, incomplete, or integrity-invalid histories produce DENY.

A per-PR GitHub Actions concurrency group may be added as defense in depth, but correctness must survive out-of-order delivery, parallel execution, retries, and process restarts. `CONCURRENCY_SAFETY = NOT_VERIFIED` until atomicity and race tests pass.

## 5. RCV2.1-5 — Cross-control negative test plan

The following tests are required in addition to each control's individual tests. They are design requirements only and have not been executed.

| Test | Combined failure/scenario | Required result |
|---|---|---|
| CC-T01 | Ledger unavailable during H-01 Authorization intake | DENY; no ALLOW without durable commit |
| CC-T02 | M-03 stale success while S-04 evaluator SHA changes | DENY until current trusted evaluation and provenance are proven |
| CC-T03 | H-01 Revoke exists but S-06 hash-chain/checkpoint validation fails | DENY; never trust invalid Ledger state |
| CC-T04 | S-04 provenance write fails before M-03 status publication | No success publication |
| CC-T05 | Authorization is valid but GitHub Ruleset rejects required Gate result | Merge remains blocked; no claim of Gate acceptance |
| CC-T06 | S-06 restore overlaps an H-01 event in flight | DENY until reconciliation and event durability are established |
| CC-T07 | M-03 TTL expires while a new H-01 Revoke arrives | DENY; Revoke must not be lost because TTL expired |
| CC-T08 | S-04 evaluator SHA is untrusted while H-01 Authorization is valid | DENY; valid Authorization cannot compensate for untrusted Evaluator |

For each test, record exact candidate SHA, event/run identity, initial state, Ledger sequence/digest, evaluator SHA, PR head/base, publication result, readback result, and Gate result. Exit code alone is not sufficient evidence.

## 6. RCV2.1-6 — Workflow Trigger Inventory

The design covers these primary event classes:
- `pull_request_target`
- `issue_comment`
- `merge_group`

The actual trusted Workflow YAML must be inspected before implementation to identify every additional trigger. The following must not be assumed absent:

| Trigger | Required treatment |
|---|---|
| `workflow_dispatch` | Verify actor identity and permissions; manual invocation cannot create or bypass Owner authorization |
| `schedule` | Supplementary reevaluation only; not a freshness Gate |
| `push` | Identify target branches/SHA and effects on prior evaluations |
| `workflow_call` | Restrict trusted callers and validate inputs/permissions |

For every discovered trigger, document payload source, actor identity, target SHA, token permissions, Ledger effects, provenance, status publication, and failure behavior. Unknown or unreviewed triggers are not trusted. Until live Workflow inventory is read back: `TRIGGER_INVENTORY = NOT_VERIFIED`.

## 7. RCV2.1-7 — Status publication and Readback failure

A success status may be published only after required source reads, Ledger checks, evaluator provenance persistence, final PR/head/base validation, and other required checks succeed.

After publication, the evaluator must read back the exact status/check and verify SHA, context/name, App identity, state/conclusion, and expected evaluation association.

If Readback fails, times out, is inconsistent, or cannot establish the expected result:
- Workflow exits non-zero.
- Provenance records `readback_result = FAILED` or `UNKNOWN`.
- No successful publication is claimed.
- Unbounded automatic retry is prohibited.
- Any bounded retry is a separately recorded attempt with an explicit policy.
- Until a confirmed current result exists, Gate decision is DENY.

GitHub Status and Ledger are independent systems; no cross-system atomic transaction or automatic rollback is claimed. A workflow failure is not proof that an old required success has been invalidated. Gate-level stale-success prevention remains an explicit M-03 blocker until proven.

## 8. RCV2.1-8 — Combined Edit/Delete loss scenario

Scenario: Owner creates a Revoke comment; Created processing is delayed; the comment is edited to remove the Revoke text and then deleted; Edited/Deleted executions race with Created.

Required behavior:
- Created payload, if received, is the only command input and must be durably persisted before its state transition is acknowledged.
- Edited/Deleted never create, reverse, or replace a command.
- If Created is already persisted, Revoke remains effective despite later Edit/Delete.
- If Created is not received or durable commit is uncertain, no later event can infer a safe non-revoked state; the affected evaluation is DENY.
- Event retries are idempotent and conflict-detecting.
- Workflow concurrency is defense in depth only; Ledger transaction semantics determine correctness.

## 9. Implementation prerequisites and sequence

No implementation is authorized by this document. If separately authorized in the future, prerequisites should be addressed in this order:

1. Finalize event intake, Created/Edit/Delete semantics, authorization IDs, tombstones, and out-of-order event behavior.
2. Qualify the proposed Ledger and independent checkpoint, including ACL, ownership, retention, restore, and rollback detection.
3. Select and prove the M-03 Gate freshness mechanism against the live Ruleset and Merge Queue behavior.
4. Finalize S-04 immutable evaluator selection and provenance binding.
5. Complete cross-control negative tests on an explicitly authorized candidate SHA.
6. Obtain separate Owner authorization for any implementation, test execution, migration, settings change, merge, or deployment.

A prerequisite review or design acceptance does not automatically authorize the next step.

## 10. Owner Decision Register

| ID | Decision | Options / criteria | Status |
|---|---|---|---|
| OD-03a | Primary Freshness Mechanism | A / B / hybrid; Ruleset enforceability, identity, stale-success behavior, Merge Queue, latency, cost | OWNER_DECISION_REQUIRED |
| OD-03b | Freshness TTL | Set only after mechanism and risk model are defined | OWNER_DECISION_REQUIRED |
| OD-Checkpoint | Independent checkpoint trust domain | Independent write/delete authority, retention, monotonicity, readback, recovery | OWNER_DECISION_REQUIRED |
| OD-Event-Recovery | Recovery for missing event delivery | GitHub recovery capability or separately governed Owner-signed channel | OWNER_DECISION_REQUIRED |
| OD-Concurrency | Event processing model | Atomic Ledger transitions, tombstones, deduplication, out-of-order delivery | OWNER_DECISION_REQUIRED |
| OD-06 | Retention | 365 days is an unapproved candidate only | NOT_APPROVED |
| OD-07 | Backup / RPO / Restore | Daily backup, RPO ≤24h, rehearsal every 90 days are unapproved candidates only | NOT_APPROVED |

No price, paid service, retention policy, RPO, or infrastructure choice is approved by this addendum.

## 11. Acceptance criteria for this addendum

This addendum is a design artifact and may be considered for Design Acceptance only after its content is reviewed as a whole. Design Acceptance does not mean Source Closure or verification.

Before any control can be declared VERIFIED:
- each acceptance criterion maps to reproducible tests and evidence;
- all negative, API-failure, concurrency, restore, and cross-control tests pass on the exact candidate SHA;
- live GitHub readback proves required Gate behavior and currentness;
- Storage/ACL, checkpoint independence, and recovery claims have direct evidence;
- evaluator SHA and provenance are independently readable and integrity-bound;
- reported facts, executed tests, and live enforcement are separately classified.

## 12. Current classification and governance state

```text
V2.1-A                           = DESIGN_ONLY — OWNER ACCEPTED
SOURCE_VERIFICATION              = NOT PERFORMED
IMPLEMENTATION                   = NOT AUTHORIZED
STORAGE_ACL_AUDIT                = NOT AUTHORIZED
RULESET_CHANGE                   = NOT AUTHORIZED
WORKFLOW_CHANGE                  = NOT AUTHORIZED
TEST_EXECUTION                   = NOT AUTHORIZED

H01                              = OPEN / NOT VERIFIED
M03                              = OPEN / NOT VERIFIED
S06                              = NOT IMPLEMENTED
S04                              = NOT VERIFIED
C01                              = OPEN / OUT OF SCOPE
H02                              = OPEN / OUT OF SCOPE
FINDINGS_CLOSED                  = 0

PR_943                           = MUST REMAIN OPEN / DRAFT / NOT MERGED
LIVE_RELEASE_HOLD                = PRESERVED
FINANCIAL_OPERATIONAL_HOLD       = PRESERVED
ARCHITECTURE_FREEZE               = HOLD
RELEASE_GATE                     = NO_GO
LAB_AUTHORIZATION                = NOT_GRANTED
MERGE_GO                         = NO
DEPLOY_GO                        = NO
MIGRATION_GO                     = NO
```

**Final statement:** Owner acceptance applies only to this design artifact. No implementation, verification, finding closure, merge, deployment, migration, LAB execution, Ruleset change, Workflow change, Storage/ACL operation, or new cost is authorized.
