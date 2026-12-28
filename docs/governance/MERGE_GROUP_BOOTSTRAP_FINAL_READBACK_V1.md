# Merge Group Bootstrap and Final Readback — V1

## Status

Proposed implementation in an independent Draft PR. This document does not authorize Ready, merge, deployment, migration, or LAB execution.

## Source and bootstrap contract

- Branch base: `dc02ac2e053389e4508ab6a0df149e022651af78` (main at branch creation).
- The workflow listens for `merge_group: checks_requested`.
- The merge-group job checks out only `main`, with sparse checkout limited to:
  - `scripts/merge_authorization.py`
  - `scripts/merge_authorization_merge_group.py`
- The PR head is never checked out or executed by this privileged evaluator.
- GitHub's `merge_group` webhook does not enumerate member PRs. The evaluator parses the target PR number from the queue `head_ref`, then resolves all queue entries through that PR's GraphQL `mergeQueueEntry.mergeQueue.entries` connection, including pagination and all entries up to the target position.
- Missing GraphQL access, incomplete pagination, unknown queue-entry state, or `solo` entries fail closed. The query reads the `MergeQueueEntry.state` field on both the target entry and every queue node. Only `AWAITING_CHECKS`, `QUEUED`, and `MERGEABLE` are accepted; missing, unknown, `LOCKED`, and `UNMERGEABLE` states are denied. The target entry state must remain stable across GraphQL pagination, must agree with the target node state, and is included for every member in the final queue-membership signature. The token must be able to read the repository's merge-queue GraphQL fields; this permission must be qualified before activation.
- This is a bootstrap change: the merge-group job cannot be considered operational until this workflow and both evaluator files are present on main. CI on this PR is not evidence of a real merge_group event.

## Owner authorization binding

The owner comment contract is:

`OWNER-AUTH-MERGE <AUTH-ID> PR #<number> @ <40-hex head sha> BASE @ <40-hex base sha>`

Both SHAs must match the live PR metadata. A later owner revoke comment invalidates the authorization. The old head-only authorization form is intentionally rejected by the new evaluator.

## Final readback

For each merge-group member, the evaluator:
1. Validates the event, group SHA, main base ref, base SHA, and queue head ref.
2. Resolves the exact queue members and all preceding entries through the target PR using GraphQL; validates complete ordered positions.
3. Reads live PR state, head SHA, base SHA, and draft status.
4. Checks exact owner authorization.
5. Re-reads each PR and authorization.
6. Fetches the complete open-PR inventory and repeats unique-head validation for every member.
7. Re-reads each PR and authorization again before returning success.
8. Publishes success only on the synthetic merge-group head SHA.

The ordinary PR evaluator also repeats the unique-head inventory check and owner authorization check at its final gate.

Any malformed response, missing pagination, API error, stale SHA, changed base, draft/closed PR, duplicate head, or missing/revoked authorization must fail closed.

## Known non-atomic limitation

The GitHub commit-status API is SHA-scoped and does not provide an atomic transaction spanning PR inventory readback and status publication. Repeating uniqueness and metadata checks narrows the race window but does not mathematically eliminate a change occurring after the last read and before the status POST. This PR must not be described as providing an atomic PR-specific lock. A stronger control would require a GitHub-native merge-queue enforcement design or an independently verified mechanism that binds the final gate to the merge-group synthetic SHA and queue membership.

## Test and evidence requirements

- Unit tests use mocked GitHub API responses only. `scripts/ci_offline_tests.sh` explicitly invokes the three governance test modules under `config/`; they are not assumed to be found by default Django app discovery.
- Required cases include duplicate member IDs, shared head SHA, changed head/base, draft/closed member, malformed inventory, API failure, owner revoke at final gate, non-main base, queue-entry state allow/deny, target/node state consistency, and multi-page GraphQL pagination.
- The ordinary PR evaluator's final-uniqueness test asserts two actual inventory reads and verifies that a duplicate appearing only in the final readback denies authorization.
- CI success on the PR head is necessary but insufficient.
- After this change is merged through a separately authorized process, a real GitHub merge_group event must be observed and its synthetic SHA, workflow run, job logs, and required status read back.
- No merge, deployment, migration, production mutation, or LAB execution is part of this proposal.

## Relationship to PR #940

PR #940 contains an overlapping compatibility correction for legacy tests that still called the former head-only authorization signature. This PR independently updates those fixtures because the new base-bound authorization contract requires it. Reviewers must compare the overlap and establish the correct merge order; neither PR's existence nor passing CI authorizes merging the other.

## Governance

Keep the PR Draft until the complete CI, 13 required checks, adversarial diff review, and explicit owner decision are complete. Preserve all standing LIVE, FINANCIAL, ARCHITECTURE, RELEASE, and LAB holds.
