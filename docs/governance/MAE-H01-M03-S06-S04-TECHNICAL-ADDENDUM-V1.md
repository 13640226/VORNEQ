# VORNEQ MAE Technical Addendum — H-01, M-03, S-06, S-04

**Date:** 2026-12-28  
**Status:** DESIGN_ONLY — proposed acceptance contract; not implementation evidence  
**Scope:** PR #943, Merge Authorization Evaluator (MAE)  
**Reviewed base:** `c58ae6385838f15a285249bd0606f441fb1c6f52`  
**Reviewed pre-addendum head:** `0189b55d1f10b0fcccba85c53709dd80cdb2f066`

## 0. Governance and non-claims

This document specifies required design and verification work. It does not implement any of H-01, M-03, S-06, or S-04 and does not qualify the MAE architecture.

- `DESIGN_ONLY != VERIFIED`; a requirement written here is not a passed control.
- No merge, deployment, migration, LAB execution, paid service, or repository-settings change is authorized.
- Existing Release, Financial, Architecture, and LAB holds remain unchanged.
- All authorization decisions must remain fail-closed. A missing, ambiguous, stale, unavailable, or inconsistent source of truth must never produce ALLOW.
- Reported evidence, CI success, unit-test success, and live enforcement are separate claims.

## 1. H-01 — Comment-backed authorization/revocation lifecycle

### Current finding

The evaluator currently derives both authorization and revocation from mutable/deletable issue comments. The current revoke regex extension only accepts an optional annotation; it does not provide durable revocation, tamper evidence, or deletion resistance. The current decision loop also does not require revoke comments to be unedited in the same way it validates authorization comments.

### Required corrective design

Replace comments as the authoritative lifecycle store with a durable, append-only authorization event ledger. Comments may remain a human-readable command/intake surface, but must not be the only source of truth.

Minimum event model:
- immutable event ID and monotonic sequence (or equivalent transactional ordering);
- repository ID, PR number, exact head SHA, exact base SHA, authorization ID;
- event type (AUTHORIZE / REVOKE), authenticated actor identity, actor ID, event timestamp, ingestion timestamp;
- source event/comment ID and payload digest for audit correlation;
- idempotency key and integrity protection;
- explicit lifecycle state derived from ordered events, never inferred from the latest mutable comment alone.

A revoke must create a durable tombstone bound to the exact authorization scope. Deleting/editing the originating GitHub comment must not erase or reverse the recorded revoke. Re-authorization, if policy permits it, must be a new explicit event with a new authorization ID and exact SHA binding; it must not delete or rewrite the prior tombstone.

The ledger's write permissions, retention, backup/restore, concurrency behavior, and administrative break-glass path must be separately specified. Do not select a paid or external storage service without explicit owner approval. Do not weaken existing database durability settings.

### Acceptance criteria

1. An accepted revoke creates a durable record atomically and is idempotent on replay.
2. The record is scoped to repository + PR + authorization ID + head/base SHA; cross-PR and cross-SHA revocation is impossible.
3. Editing or deleting the source comment, replaying the webhook, reordering delivery, or restarting the evaluator cannot restore a revoked authorization.
4. Concurrent authorize/revoke events resolve deterministically under a documented ordering rule; ambiguous ordering denies.
5. Ledger read/write failure, integrity failure, missing sequence, or unavailable history yields DENY and an observable operational error.
6. Re-authorization requires a new owner-authenticated event and cannot mutate prior audit records.
7. Audit history can be independently read back and reconciled with source event IDs and integrity digests.

### Negative tests

- Delete the revoke comment after ingestion: authorization remains revoked.
- Edit the revoke comment body or timestamp after ingestion: stored revoke remains effective; no mutation of the ledger.
- Replay the same revoke webhook repeatedly: exactly one logical revoke event.
- Deliver revoke before authorize, then deliver authorize later with stale event time: documented ordering applies; no accidental resurrection.
- Deliver two conflicting events with equal/untrusted ordering metadata: DENY.
- Revoke PR A while evaluating PR B or a different SHA: PR B/SHA remains unaffected.
- Corrupt or remove a ledger event / digest / sequence: evaluator denies.
- Simulate concurrent authorize and revoke transactions: final state follows transaction/sequence policy and is repeatable.

### API and storage failure tests

- GitHub webhook/API unavailable before event intake: no authorization is granted; event is retried or placed in a durable, observable intake backlog.
- Ledger unavailable during revoke write: revoke is not acknowledged as accepted; evaluator remains DENY until durable commit is confirmed.
- Ledger unavailable during evaluation: DENY; never fall back to comments as an ALLOW source.
- Timeout after commit but before response: retry is idempotent and does not create contradictory state.
- Backup restore to a prior snapshot: reconciliation detects missing later revocations and blocks ALLOW until ledger integrity/currency is re-established.

### Required evidence

- Approved schema and lifecycle/state-transition specification.
- Permission/ACL evidence proving evaluator cannot rewrite or delete historical revoke records.
- Transaction and idempotency tests, including concurrency tests.
- Negative-test logs for deletion, edit, replay, reorder, corruption, and outage cases.
- Backup/restore and post-restore reconciliation evidence.
- Read-only live verification of durable records and their exact repository/PR/SHA scope.
- Independent review of the threat model and implementation evidence before this control is declared VERIFIED.

## 2. M-03 — Failure status publication when GitHub API fails

### Current finding

The PR evaluator obtains the PR object before it knows the head SHA. If that first API read fails, the exception path has no target SHA on which to publish a failure commit status. A failed workflow run is observable but does not prove that the required status context on the relevant commit was changed to failure. A stale success may therefore remain visible until another successful evaluation updates it.

### Required corrective design

Define a per-event target-SHA resolution strategy for every trigger, with explicit event-specific guarantees:
- For `pull_request_target`, validate the event's PR number and event-provided head SHA against a live PR read before any ALLOW.
- For `issue_comment`, do not assume the payload contains a trustworthy head SHA. Resolve it through the GitHub API; if resolution fails, record a durable evaluation failure/alert and ensure the merge gate has an independent freshness mechanism that cannot accept stale success.
- For `merge_group`, use the event's synthetic group head SHA only after validating its format and equality with `GITHUB_SHA`.

A status write is best-effort signaling, not the sole freshness guarantee. Define a bounded freshness/attempt policy and ensure merge authorization cannot consume an old success after an evaluation failure or missing event. Do not publish a success unless all required reads and final readbacks succeed. Any status-write failure must be surfaced as an evaluator failure and alertable condition.

Do not use a guessed SHA, base SHA, branch name, or cached SHA as a substitute for the event's actual target SHA.

### Acceptance criteria

1. Every supported trigger has a documented, validated target-SHA source and a defined failure behavior.
2. No API failure, timeout, malformed response, permission error, or pagination failure can result in ALLOW.
3. If a trustworthy target SHA is available, the evaluator attempts to publish failure to that exact SHA; write failure is itself surfaced.
4. If no trustworthy SHA can be resolved, the evaluator emits an explicit failed evaluation and a durable/observable alert; it does not claim that a commit failure status was published.
5. A prior success cannot satisfy the gate indefinitely after a later event's evaluation failed or was not completed; freshness/required-check semantics must be demonstrated.
6. Success is written only after final PR/head/base/authorization readback and all required checks.
7. Status publication errors are not swallowed as successful completion.

### Negative tests

- Initial PR GET fails before any PR metadata is returned.
- PR GET succeeds but omits head SHA, returns malformed SHA, or returns a SHA inconsistent with the event.
- issue_comment payload has no PR head SHA and the follow-up GET fails.
- API returns 401/403/404/429/5xx, timeout, truncated JSON, or malformed JSON.
- Final readback fails after an earlier valid authorization read.
- Commit-status POST fails, times out after server-side acceptance, or returns a permission error.
- A previous success exists and a later evaluation cannot resolve the current SHA: gate must not accept the stale success as current authorization.
- Retry after an ambiguous status-write timeout: behavior is idempotent and does not report unverified publication.

### API failure matrix

Test independently for PR GET, issue-comment GET/pagination, open-PR inventory GET/pagination, GraphQL queue reads, and commit-status POST. For each endpoint exercise timeout, rate limit, permission denial, server error, malformed payload, and partial pagination. Record whether an exact SHA was known, whether failure status was attempted, whether it was confirmed, and whether the gate remained blocked.

### Required evidence

- Event-by-event SHA provenance matrix.
- Tests and logs for all failure classes and event types.
- Live run evidence for PR, issue_comment, and merge_group paths.
- Commit status API readback proving the exact SHA/context/state after success and failure scenarios.
- Demonstration that stale success cannot pass after a failed or missing newer evaluation.
- Alert/retry/dead-letter evidence for cases where no trustworthy SHA can be resolved.
- Explicit separation of “workflow failed,” “failure status attempted,” and “failure status verified.”

## 3. S-06 — Durable Revocation specification

### Required outcome

S-06 is the security property that an accepted owner revocation remains effective across comment mutation/deletion, webhook replay, process restart, evaluator replacement, and storage recovery. H-01 identifies the current implementation gap; S-06 defines the durable control contract.

### Required corrective design

Implement a durable, append-only revocation ledger with immutable tombstones. Each tombstone must identify:
- repository identity;
- PR number;
- authorization ID;
- authorized head SHA and base SHA;
- revoking owner identity (stable account ID plus login snapshot);
- unique event ID / idempotency key;
- trusted event and commit sequence;
- creation/ingestion timestamps;
- source event reference and integrity digest.

Revocation state must be monotonic: once revoked, the same authorization ID cannot transition back to active. A new authorization must use a new authorization ID and be independently approved. The evaluator must read the authoritative ledger and deny if it cannot prove the ledger is current and complete.

The design must define retention, backup, restore, integrity checking, access controls, key management if signatures are used, and a recovery procedure that does not silently roll back revocations.

### Acceptance criteria

1. Revocation is monotonic for a given authorization ID.
2. Tombstones survive source comment deletion/edit, webhook replay, process restart, and evaluator redeployment.
3. Duplicate revoke requests are idempotent and auditable.
4. Ledger history is append-only for the evaluator identity; unauthorized update/delete is denied by storage ACLs, not merely application convention.
5. Backup/restore cannot silently lose a revoke; restore requires sequence/digest reconciliation and blocks evaluation until complete.
6. Ledger unavailability or uncertainty yields DENY.
7. A new authorization after revocation is a distinct event and cannot erase the prior revoke.
8. The revocation record is bound to the exact repository/PR/authorization/head/base scope.

### Negative tests

- Attempt UPDATE/DELETE of a tombstone using the evaluator's normal database identity: denied by database/storage ACL.
- Replay an old authorization after a later revoke: denied.
- Reuse the revoked authorization ID with a different SHA: denied.
- Restore a backup predating the latest revoke: system detects stale sequence and blocks ALLOW.
- Drop, reorder, duplicate, or tamper with ledger events: integrity check fails closed.
- Remove GitHub source comments after successful ingestion: tombstone remains effective.
- Use an actor with matching display name but wrong immutable account ID: revoke is rejected.
- Simulate clock skew and equal timestamps: monotonic sequence, not wall-clock timestamp alone, determines order.

### API and persistence failure tests

- GitHub event fetch unavailable: revoke remains pending/unaccepted and is visibly retried; no false acknowledgment.
- Durable write fails or transaction aborts: do not acknowledge revocation as committed; fail closed.
- Commit succeeds but response is lost: idempotent retry returns the existing event.
- Read replica/cache is stale: evaluator must use a consistency mode that proves current revocation state or deny.
- Backup/restore, storage failover, and partial recovery: no ALLOW until integrity and sequence reconciliation complete.

### Required evidence

- S-06 versioned specification and approved threat model.
- Database schema/migration plan (design only until separately authorized).
- ACL proof for append-only behavior and denial of UPDATE/DELETE.
- Transaction isolation, idempotency, ordering, and concurrency test results.
- Tamper/replay/clock-skew/backup-restore test evidence.
- Live readback of tombstone and audit metadata.
- Recovery runbook and evidence that restoration cannot erase a revoke.
- Independent security review and owner acceptance before VERIFIED classification.

## 4. S-04 — SHA-bound evaluator selection and execution

### Current finding

The workflow checks out the evaluator from `main`. This avoids executing PR-controlled evaluator code, but does not by itself prove which immutable evaluator revision is intended for a particular PR/base SHA. The evaluator source can move as main advances, and a mutable branch name is not an immutable version binding.

### Required corrective design

Define an immutable evaluator provenance contract. The workflow must select evaluator code by an explicit, validated immutable commit SHA under a documented trust policy, and record the selected evaluator SHA alongside the evaluated PR head SHA, base SHA, event type, workflow run ID, and resulting status.

The trust policy must answer:
- Which trusted commit is authoritative for a given PR evaluation: protected base commit, approved control release, or another explicitly governed immutable revision?
- How is the selected commit validated as belonging to the trusted repository and approved ancestry?
- What happens when the PR base changes while evaluation is running?
- How are emergency evaluator fixes rolled out without creating ambiguous mixed-version decisions?

Never execute evaluator code from the PR head. Do not silently fall back from an invalid immutable SHA to `main` or another moving ref.

### Acceptance criteria

1. Every evaluation records an immutable evaluator commit SHA and verifies the checked-out source matches it.
2. Evaluator SHA selection follows a documented trust policy and cannot be influenced by untrusted PR content.
3. The decision record binds evaluator SHA + repository ID + PR number + head SHA + base SHA + event/run identity.
4. If the selected evaluator SHA is missing, malformed, unavailable, or outside the trust policy, evaluation denies.
5. Base/head changes during evaluation invalidate the attempt and require a new evaluation under the defined policy.
6. No mutable branch/tag is the final provenance identifier.
7. Workflow provenance and source blob hashes are available for readback.

### Negative tests

- Change main after event dispatch but before checkout: selected immutable evaluator SHA remains the one specified by policy.
- Supply malformed, missing, untrusted, or unrelated evaluator SHA: DENY; no fallback to main.
- Attempt to set evaluator ref through PR-controlled files, comments, or workflow inputs: ignored/rejected.
- PR head changes during evaluation: no success is published for stale inputs.
- PR base SHA changes during evaluation: no success is published for stale inputs.
- Checkout resolves to a commit different from the declared evaluator SHA: DENY.
- Evaluator dependency/source file differs from approved manifest: integrity verification fails.
- Run two concurrent evaluations with different approved evaluator revisions: each decision records its own immutable provenance and cannot overwrite the other's audit record ambiguously.

### API and source retrieval failure tests

- Git fetch/checkout of the pinned SHA fails or returns incomplete content.
- GitHub API cannot verify commit ancestry or repository identity.
- Workflow token lacks read access to the pinned commit.
- Commit metadata or tree/blob readback is unavailable or inconsistent.
- Provenance artifact upload/readback fails.
- A retry occurs after the trusted branch advances: retry uses the same pinned SHA or explicitly creates a new evaluation identity; it must not silently switch versions.

### Required evidence

- Approved evaluator-version selection policy.
- Workflow source showing immutable SHA checkout and validation.
- Run logs with evaluator SHA, PR head SHA, base SHA, run ID, and event type.
- Commit/tree/blob readback proving the checked-out evaluator matches the declared revision.
- Negative-test results for mutable-ref movement, invalid pin, untrusted source, and base/head race.
- Artifact integrity and provenance readback.
- Security review confirming PR code cannot influence evaluator selection or execution.

## 5. Cross-control integration and release gates

The four controls are related but not interchangeable:
- H-01 is the current implementation finding around comment-based lifecycle.
- S-06 is the durable revocation security property and its acceptance contract.
- M-03 is failure-status and stale-success handling across API failures.
- S-04 is immutable evaluator provenance and SHA binding.

Before any control is declared VERIFIED:
1. Each acceptance criterion must map to at least one automated test and one evidence artifact where applicable.
2. All negative and API-failure tests must pass on the exact candidate SHA.
3. Live GitHub readback must confirm status contexts and evaluator provenance.
4. Storage/ACL and recovery claims require direct evidence, not application-level assertions.
5. A reviewer must distinguish test success from live control enforcement.
6. The owner must separately authorize any implementation, migration, settings change, merge, or deployment.

## 6. Current classification

| Item | Classification | Reason |
|---|---|---|
| H-01 | OPEN — NOT VERIFIED | Mutable/deletable comments remain authoritative |
| M-03 | OPEN — NOT VERIFIED | Initial API failure may occur before target SHA is known |
| S-06 | DESIGN REQUIRED — NOT IMPLEMENTED | No durable append-only revoke ledger/tombstone |
| S-04 | OPEN — NOT VERIFIED | Workflow checks out evaluator from mutable `main` |
| PR #943 | DRAFT — NOT MERGE AUTHORIZED | Limited code changes do not close architecture findings |

## 7. Evidence ledger for this addendum

This addendum is a design artifact only. It does not claim that any test described above has been run. Existing CI results previously read for pre-addendum Head `0189b55d1f10b0fcccba85c53709dd80cdb2f066` must not be attributed to a subsequent commit that adds this document. The new Head must receive its own CI/Security readback.

**Final status:** `DESIGN_ONLY`; H-01, M-03, S-06, and S-04 remain open; no merge/deploy/migration/LAB authorization.
