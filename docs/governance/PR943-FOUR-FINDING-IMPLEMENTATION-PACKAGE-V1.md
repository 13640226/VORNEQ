# PR #943 — Four-Finding Corrective Implementation Package V1

**Date:** 2026-12-29  
**Repository:** 13640226/VORNEQ  
**PR:** #943  
**Branch:** `fix/mae-owner-revoke-multigroup-v1`  
**Observed base SHA:** `c58ae6385838f15a285249bd0606f441fb1c6f52`  
**Observed pre-package head SHA:** `34b029d2d2b35cd70dc43a79be929af40fcc0511`  
**Classification:** IMPLEMENTATION PACKAGE / NOT VERIFIED  
**Execution boundary:** PR branch only. No main mutation, merge, deployment, migration execution, LAB, paid service, or Ruleset change.

---

## 0. Purpose and current disposition

This package converts the existing H-01 / M-03 / S-06 / S-04 design requirements into an implementation sequence, source-file map, test matrix, and evidence contract.

It does **not** claim that any of the four findings is fixed. It does not replace the owner-accepted design addenda. It does not authorize production database access, production migration, GitHub Ruleset mutation, or deployment.

The current PR source still uses mutable/deletable issue comments as the authorization lifecycle source. The current workflow checks out the evaluator using the mutable ref `main`. The current evaluator fails its Actions job on API errors, but an initial PR GET failure occurs before a trusted target SHA is available for commit-status publication. A failing workflow run is not proof that the exact required status/check on the PR head was invalidated.

## 1. H-01 — Authorization lifecycle must not be comment-authoritative

### Required implementation

1. Treat `issue_comment:created` only as an authenticated command-intake event. `edited` and `deleted` events are audit-only and cannot create, rewrite, or remove lifecycle state.
2. Persist accepted AUTHORIZE and REVOKE events in a dedicated governance authorization ledger, separate from the financial AI usage ledger.
3. Bind every event to repository immutable ID, PR number, authorization ID, head SHA, base SHA, immutable actor ID, actor login snapshot, source event/comment ID, payload digest, idempotency key, ingestion timestamp, and committed sequence.
4. Derive lifecycle state from the ordered durable event history. A source comment is never queried as the authoritative current state after durable intake.
5. A revoke creates a monotonic tombstone for the exact authorization ID and scope. Comment edits/deletions cannot reverse it. Re-authorization requires a new authorization ID and a new authenticated owner event.
6. Ambiguous order, missing history, source-event conflict, failed persistence, or unavailable ledger means DENY.

### Candidate source boundaries

- `scripts/merge_authorization.py`: remove comment-derived ALLOW as the authoritative decision path; call a narrow ledger interface and fail closed on missing/unqualified storage.
- New governance-ledger module: transaction boundary, event validation, idempotent append, ordered state projection, and integrity verification.
- Tests: lifecycle, actor identity, scope isolation, source edit/delete, replay, concurrency, and persistence-failure cases.

### Storage decision is deliberately constrained

Do not reuse `apps/ai_ledger` as the authorization ledger: it is the financial AI usage ledger and has a different purpose and authority boundary. Do not select a hosted/paid service. Before selecting a physical storage adapter, inspect the existing database ownership/roles, transaction semantics, backup/restore controls, and independent checkpoint options. The PR may contain a schema/migration proposal and disposable test fixtures only; no migration is to be executed against Staging or Production.

## 2. M-03 — Required Check freshness and failure publication

### Selected mechanism

The Owner's previously selected mechanism is **Option A — Required Check Run with trusted GitHub App identity**.

### Required implementation

1. Define a per-trigger target-SHA source:
   - `pull_request_target`: event head SHA, validated against a live PR read.
   - `issue_comment`: resolve PR number and current head/base via GitHub API; never guess a SHA.
   - `merge_group`: validate event synthetic head SHA against `GITHUB_SHA`, and validate the event base SHA and queue membership.
2. If a trustworthy target SHA exists, attempt failure publication against that exact SHA. If no trustworthy SHA exists, fail the workflow and emit an explicit observable evaluation failure; do not claim a commit status was published.
3. Do not publish success until all required API reads, ledger checks, provenance writes, final PR/head/base re-read, and exact Check Run readback succeed.
4. A status/check write timeout, API denial, malformed response, partial pagination, or readback mismatch is an evaluation failure.
5. Demonstrate that an older success cannot satisfy the gate after a newer failed or missing evaluation.
6. Keep separate evidence states: `WORKFLOW_FAILED`, `FAILURE_PUBLICATION_ATTEMPTED`, `FAILURE_PUBLICATION_VERIFIED`, and `GATE_BLOCKED`.

### External enforcement dependency

The live Ruleset currently has a separately configured required context named `merge-authorization`; the workflow's `merge-authorization-evaluator` Check Run is not automatically equivalent to that Commit Status context. Option A is not qualified until the exact required check name and trusted App identity are read back from the Ruleset and stale-success behavior is proven. This package does not change the Ruleset. If the current Ruleset cannot enforce the selected App-bound Check Run, M-03 remains NOT QUALIFIED pending a separately authorized Ruleset decision.

## 3. S-06 — Durable append-only revocation ledger

### Required implementation contract

The ledger must store immutable authorization/revocation events with:

- repository ID, PR number, authorization ID, head SHA, base SHA;
- event type and unique event ID/idempotency key;
- owner immutable account ID and login snapshot;
- source event/comment ID and payload digest;
- monotonic committed sequence and integrity digest;
- created/ingested timestamps and schema/version metadata.

Required properties:

1. Append-only history enforced by database/storage ACL, not application convention alone.
2. Revoke tombstone is monotonic for one authorization ID.
3. Duplicate delivery is idempotent.
4. Reordered delivery cannot resurrect a revoked authorization.
5. Evaluator identity cannot UPDATE or DELETE historical events.
6. Ledger outage, integrity failure, sequence gap, stale replica, or checkpoint uncertainty means DENY.
7. Restore to a pre-revocation backup is detected by a separately governed monotonic checkpoint; ALLOW is blocked until reconciliation succeeds.
8. Backup/restore, failover, concurrent writes, and lost-response retries are covered by tests.

### Non-negotiable boundary

A hash chain alone does not detect rollback to an older internally valid backup. A separately governed checkpoint and its administrative/identity independence must be demonstrated. If that cannot be established without a new service or paid cost, S-06 remains NOT QUALIFIED; do not weaken the requirement or silently substitute the financial Ledger.

No production migration, ACL change, database role change, checkpoint deployment, or live storage write is included in this package.

## 4. S-04 — Immutable evaluator provenance

### Selected implementation direction

Use the trusted PR base commit as the immutable evaluator revision for PR evaluation; use the validated event base SHA for merge-group evaluation. For `issue_comment`, resolve the PR's current base SHA from the GitHub API before checkout. Do not use PR head code.

### Required workflow changes

1. Resolve the event-specific trusted evaluator SHA before checkout.
2. Validate it as a full 40-character commit SHA and verify repository identity.
3. Checkout evaluator source at that exact SHA, not `main`, a branch name, or a tag.
4. Verify `git rev-parse HEAD` equals the declared evaluator SHA.
5. Pass the evaluator SHA into the evaluator process and include it in structured evaluation provenance.
6. Bind the decision to repository ID, PR number, head SHA, base SHA, evaluator SHA, event type, workflow run ID, attempt number, and Check Run ID.
7. Re-read PR head/base/state immediately before success publication. A changed head or base invalidates the attempt.
8. Invalid, missing, unavailable, or untrusted evaluator SHA means DENY; no fallback to `main`.

The workflow definition itself must continue to execute only from the trusted base context. No PR-controlled workflow or evaluator code may be executed.

## 5. Required test matrix

| Finding | Required negative / fault-injection tests |
|---|---|
| H-01 | Edit/delete source comment after intake; forged owner login; wrong immutable actor ID; cross-PR and cross-SHA revoke; missing Created event; conflicting source payload; persistence outage |
| M-03 | Initial PR GET timeout/401/403/404/429/5xx; malformed or missing SHA; issue_comment lookup failure; status/check POST timeout; final readback failure; old success followed by failed evaluation; partial pagination |
| S-06 | Duplicate/reordered events; revoke-before-authorize; concurrent authorize/revoke; UPDATE/DELETE under evaluator DB identity; corrupt/missing sequence; stale replica; restore before latest revoke; checkpoint unavailable |
| S-04 | Mutable main moves after dispatch; invalid/missing/untrusted pin; repository mismatch; checkout SHA mismatch; PR head/base race; source/blob mismatch; provenance write/readback failure |

Cross-control tests must include:
- valid authorization + unavailable ledger => DENY;
- valid authorization + untrusted evaluator SHA => DENY;
- revoke present + checkpoint mismatch => DENY;
- provenance write failure => no success publication;
- old successful check + newer failed evaluation => gate blocked;
- base/head mutation during evaluation => no success for stale inputs.

## 6. Exact evidence required before closure

For each candidate SHA, retain:

1. source diff and file/blob SHA readback;
2. test command, environment, exit code, and complete test output;
3. negative/fault-injection results, not just happy-path tests;
4. database schema and native ACL evidence from the actual storage engine;
5. backup/restore and independent checkpoint reconciliation evidence;
6. exact evaluator SHA, repository ID, PR/head/base SHA, workflow run ID, attempt, App identity, Check Run ID, and result readback;
7. exact Ruleset required-check name and App identity readback;
8. independent adversarial review.

A CI green result is not proof of storage ACL, restore integrity, GitHub App enforcement, or live gate freshness.

## 7. Implementation order and stop conditions

| Stage | Work | Stop condition |
|---|---|---|
| 0 | Freeze current baseline and map current DB/storage authority | Unknown DB owner, role, or independent checkpoint |
| 1 | Define governance-ledger adapter contract and schema proposal | Any need for production migration or new paid service |
| 2 | Implement H-01/S-06 adapter and isolated disposable DB tests | ACL cannot prove append-only or restore rollback detection |
| 3 | Implement M-03 trigger SHA/failure/readback contract | Required App-bound Check Run cannot be enforced without Ruleset change |
| 4 | Pin S-04 evaluator to immutable event base SHA and record provenance | Trust source/repository identity cannot be verified |
| 5 | Run all exact-head CI and negative tests; independent review | Any required test missing, skipped without disposition, or failing |

Do not mark an item VERIFIED when a stop condition is reached. Use `OPEN`, `DESIGN_ONLY`, `IMPLEMENTED_NOT_VERIFIED`, or `CLOSED_WITH_LIMITATIONS` precisely.

## 8. S-04 source implementation candidate (not yet verified)

A first PR-branch-only S-04 implementation candidate has now been committed:

- Workflow pinning and checkout verification: `427b4c02bf56b23b1927a507c4fa3038b153f65c`.
- PR evaluator rejects a missing or mismatched evaluator/base SHA and records the selected SHA in its log: `42d6a50aa9517e12e6ebebfd097addb598d71ccd`.
- Merge-group evaluator validates the immutable evaluator SHA against the event base SHA: `4897daebdd235de7e3bba60df3ec8be411c7b9b9`.
- PR evaluator tests for missing/mismatched pins: `6be8638caf81edb2f3607083880ab5b9e0b46a69` and fixture correction `8e492617d7a2f63855b1639f2af23d98a0126ba7`.

This is `IMPLEMENTED_NOT_VERIFIED`, not a closed finding. Exact-head CI, workflow execution for PR/issue_comment/merge_group, trusted App provenance readback, and adversarial review remain required. No Ruleset change has been made. The workflow currently resolves issue_comment base SHA by a live PR API read before checkout; if that read fails, the job fails closed before checkout.

## 9. Current state and explicit non-claims

- H-01: OPEN — comments remain authoritative in current code.
- M-03: OPEN — Option A selected, but required App-bound Check enforcement and stale-success invalidation are not live-qualified.
- S-06: OPEN — no durable append-only governance tombstone ledger is implemented or ACL-qualified.
- S-04: IMPLEMENTED_NOT_VERIFIED — candidate now pins evaluator checkout to event base SHA and checks the checkout; exact-head CI/live provenance proof remains outstanding.
- PR #943: OPEN / UNMERGED. The live PR metadata read at package preparation reported `draft=false`; no PR state change is made by this package.
- Main, Ruleset, database, Staging, Production, and deployment state: NOT MODIFIED.
- No tests are claimed as run by this package.
- No finding is closed; no merge or deployment authorization is implied.

**Final classification:** `CORRECTIVE_IMPLEMENTATION_PACKAGE_V1 — S-04 IMPLEMENTED_NOT_VERIFIED; H-01/M-03/S-06 OPEN; NO FINDING VERIFIED`.
