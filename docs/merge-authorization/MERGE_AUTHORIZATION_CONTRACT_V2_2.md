# Merge Authorization Contract V2.2

**Status: DESIGN PROPOSAL — NOT IMPLEMENTED — NOT QUALIFIED**

## 1. Purpose and non-goals

This document specifies proposed owner-bound, SHA-bound authorization for a single GitHub pull-request merge. It is not executable policy, code, or proof that GitHub currently enforces the described controls. V2.2 addresses the supplied V2.1 findings C-01, C-05 and SR-01 at design level only. C-01 remains UNKNOWN_PENDING_EVIDENCE until GitHub App identity and app-specific enforcement are independently verified; documentation does not resolve or close it. It does not close C02 or SC_07.

## 2. Authorization target

An authorization binds, at minimum: canonical repository identity; PR number; immutable PR head SHA; observed base SHA; target branch; owner identity; generation; issued-at and expiry; nonce/idempotency key; allowed merge method; policy version; and the cryptographic key identifier. Any material target or policy change invalidates the authorization.

A base change before consumption requires re-evaluation and, under the current Queue-OFF proposal, a new authorization. The interval between final readback and GitHub acceptance is an unquantified external-boundary residual. No duration in milliseconds is measured, bounded, or guaranteed; no Owner risk-acceptance decision is recorded. Use GitHub's expected-head/precondition facilities where available and fail closed on mismatch.

## 3. Authorization lifecycle

Only an explicit Owner action may issue an authorization. An authorization is single-use. The system must not infer authorization from a PR comment, label, successful CI, reviewer approval, or an earlier authorization.

- `ACTIVE`: eligible for evaluation while unexpired and not superseded/revoked.
- `CONSUMED`: the atomic, durable single-use claim for one merge attempt. V2.2 has no separate `RESERVED` authorization state and no authorization-reservation TTL. The term “reserved” elsewhere means only that the single-use authorization has been consumed/claimed; it does not denote a pre-consume state.
- `MERGED`: terminal success state.
- `MERGE_FAILED`: terminal failed-attempt state.
- `REVOKED`, `EXPIRED`, `SUPERSEDED`, `QUARANTINED`, `RECOVERY_CLOSED`: non-consumable states. `RECOVERY_CLOSED` is terminal and records an Owner-authorized administrative closure of a quarantined attempt; it never restores the old authorization to ACTIVE or CONSUMED.

A retry after `MERGE_FAILED` is prohibited on the same authorization. The Owner must issue a new authorization with generation incremented. See the state-machine and concurrency documents for precedence, idempotency identity and terminality.

The durable commit of `CONSUMED` is the linearization point and the only atomic single-use claim (not a transition from a separate RESERVED state): a revocation committed before it blocks consumption; a later revocation is a cancellation request/audit event and cannot be represented as guaranteed cancellation of a GitHub API call already in flight. The worker must check for cancellation immediately before submission, reconcile ambiguous outcomes without blind replay, and preserve the documented external-boundary residual risk.

## 4. Fail-closed requirements

Missing, stale, ambiguous, conflicting, unverifiable, or unavailable evidence means no authorization. Anchor publishing disabled/unavailable means authorization is disabled. A failed pre-CONSUME anchor check blocks consumption. After CONSUME commits, a second external anchor covering the exact post-CONSUME ledger tip (including the CONSUME event) is mandatory before any GitHub merge API request. If that anchor cannot be verified, no GitHub request may be sent; quarantine the consumed authorization and never replay it. A verifier timeout is not a pass.

## 5. GitHub evidence classification

Ruleset evidence is classified as OBSERVED only to the exact API fields returned. The observed ruleset contains 13 required status-check contexts, each with `integration_id=15368`. The app identity and app-specific enforcement claim remain UNKNOWN until the integration identity and enforcement semantics are independently established. Do not label the app_id constraint VERIFIED based only on the presence of integration_id.

## 6. Qualification

`QUALIFIED` requires all mandatory controls to be verified against a fixed candidate SHA using traceable evidence and the applicable acceptance decisions, with no OPEN_CRITICAL finding. The Owner has waived the independent-human-review requirement for this V2.2 proposal only. This waiver does not waive independent verification of evidence, any mandatory control, or any separate governance gate. OPEN_CRITICAL is never equivalent to closed, waived, accepted, or qualified. V2.2 remains NOT_QUALIFIED until required evidence and acceptance criteria pass.

## 7. Governance

C-01..C-07 and SR-01..SR-18 dispositions are maintained only in `MERGE_AUTHORIZATION_C_SR_RESOLUTION_MATRIX_V2_2.md`; this contract does not maintain a competing status summary.

Documentation-only proposal. `LIVE_RELEASE_HOLD=PRESERVED`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`; `MERGE_GO=NO`; `DEPLOY_GO=NO`; `MIGRATION_GO=NO`. No implementation, tests, merge or deployment is authorized.

## 8. Explicit absence of a RESERVED state

V2.2 intentionally has no authorization state named `RESERVED`, no authorization reservation TTL, and no “release then re-reserve” transition. The authorization is either `ACTIVE` and eligible for guarded consumption, or durably `CONSUMED` and unavailable for replay. A gate lease used to serialize ledger/anchor publication is a separate concurrency primitive: lease expiry aborts that attempt and fencing prevents the expired holder from continuing; it does not create or release an authorization reservation. See MA-T80.


## 9. Base-SHA verification boundary

The signed authorization binds the observed base SHA. After CONSUME and before any GitHub merge request, the worker MUST perform a fresh PR readback of the immutable repository numeric ID, PR number, PR state, exact PR head SHA, exact PR base SHA, target branch, policy version, LIVE_RELEASE_HOLD state, authorization generation, current fencing token, and pending cancellation/revocation state. The current base SHA MUST byte-for-byte equal the base SHA bound into the consumed authorization. Any missing, stale, ambiguous or mismatched field means no GitHub request; preserve durable mismatch evidence, quarantine/reconcile, and never replay that authorization (MA-T81).

The GitHub REST “Merge a pull request” endpoint documents a request-body sha parameter that must match the pull request head SHA. It does not document a base-SHA precondition. The asynchronous merge endpoint likewise documents sha as the PR head precondition. Therefore this contract does not claim an atomic GitHub-side base-SHA guard. A base change after the final readback but before GitHub accepts the request remains an explicit residual (MA-T83 / RR-14); neither T81 nor database fencing closes that interval. See the official GitHub REST documentation: https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request.
