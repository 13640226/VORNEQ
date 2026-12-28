# VORNEQ Integration Policy — proposed RECOVERY-01A refinement (INV-10)

Status: DRAFT_FOR_OWNER_REVIEW. Complements docs/operations/MAIN_RELEASE_GATE_AND_PROTECTION_PROPOSAL.md and existing owner governance; does not supersede them or create a new gate. 

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

## Single-phase PR rule
Default one coherent logical feature/contract or evidence closure per PR. Pin base, head, tree, scope, dependency links, acceptance criteria, risk class, test identity and rollback boundary. Stacked PRs are not competing merges.

## Multi-phase exception
Require explicit owner authorization bound to exact candidate SHA, rationale, phase-to-commit/path/evidence map, independent integration and full CI. Proposed scope marker OWNER-AUTH-MULTI-PHASE-<ID> @ <SHA> supplements but never replaces actual merge-authorization status/owner comment. Historical #853 integrated B1–B6 + Finance Core; exception, not default pattern. A multi-phase merge is not inherently irrevertible; selective revert requires dependency review, tests and new authorized PR. No retrospective rewrite.

## Revertibility
Demonstrate code rollback/revert rehearsal in disposable environment, schema compatibility, data preservation, explicit rollback boundary and measured time. Five minutes is a proposed objective for eligible code-only changes, not a universal guarantee. Irreversible migrations and external effects need independent recovery plan/authority. No history rewriting or unreviewed deployment rollback.

## Test coverage
No silent reduction of coverage. Track exact test identities, skips, failures and equivalence; raw test counts alone are insufficient. Removal/deduplication requires documented equivalent or stronger coverage in same PR, owner review and no masking. Preserve mandatory matrix and fail-closed negative cases.

## Runtime drift
Document expected release divergence when observed, refresh within 24h or before deployment (whichever earlier); record source vs running SHA, timestamp, reason or UNKNOWN, and sync plan. Age alone is not permission to deploy. Worker identity may be distinct by architecture. Use existing parity mechanism. Preserve staging-first, owner deploy and release HOLD.

## Owner authorization binding
Existing active ruleset 28308775 requires PR, strict up-to-date base, 13 checks/statuses and no bypass. Actual owner comment OWNER-AUTH-MERGE <AUTH-ID> PR #<number> @ <40-hex-head> BASE @ <40-hex-base> plus successful merge-authorization, not evaluator result alone. Recheck exact head/base and all required contexts before merge. Head or base change invalidates old authorization. Merge Group evaluation runs only from trusted main, resolves member PRs via the GraphQL merge-queue entries connection (the webhook itself does not enumerate members), and repeats PR metadata, authorization, and unique-head checks at the final gate; GitHub's SHA-scoped status API still leaves a non-atomic read-to-status window. Missing queue GraphQL access or incomplete membership data must fail closed. Separate deployment, live migration, paid processing and risk acceptance. This document proposes governance; no policy/ruleset/workflow changes in 01A.
