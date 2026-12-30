# Merge Authorization GitHub Integration V2.2

**Status: DESIGN ONLY; read-only baseline observation is not an enforcement qualification.**

## Baseline observed on 2026-12-26

Repository: `13640226/VORNEQ`; default branch: `main`; main SHA: `75d60bc2aebd4a01e35fa02826d59a5f3ca973ce`. PR #930 is merged; its head was `e7daf3d3783147e1646a9339d8bf1ababe8fbbde`. Ruleset `VORNEQ-MAIN-PROTECTION-V1`, ID `28308775`, is active and targets `refs/heads/main`.

This is a historical observation. Main has since moved (dc02ac2e053389e4508ab6a0df149e022651af78 at branch creation), and the ruleset was not re-read for this candidate.

The ruleset API returned 13 required status-check contexts, all with `integration_id=15368`:
- test (3.11), test (3.12), test (3.14)
- test-postgres (3.11), test-postgres (3.12), test-postgres (3.14)
- test-postgres-18 (3.11), test-postgres-18 (3.12), test-postgres-18 (3.14)
- dependencies
- merge-authorization
- worker-dependencies (3.14)
- worker-hosted-integration (3.14)

## Classification

The exact ruleset payload and its integration_id values are OBSERVED. The integration's human/app identity, whether this fully satisfies the intended app_id restriction, and runtime enforcement semantics remain UNKNOWN pending independent identity resolution and a controlled, authorized verification protocol. Do not convert an integration_id observation into an app_id qualification claim.

A separate branch-protection endpoint read returned HTTP 403 (resource not accessible by integration). Consequently, branch-protection configuration is NOT independently verified by this review. No ruleset or branch-protection settings were changed.

## Proposed verification protocol

1. Obtain authorized GitHub Admin evidence for the ruleset and any branch-protection overlap.
2. Resolve integration ID 15368 to its canonical GitHub App identity using an authoritative GitHub surface.
3. Verify required check context plus app/integration binding and strictness from the exact ruleset SHA/readback.
4. Verify bypass actors and enforcement mode.
5. Record request/response timestamps, API version, actor, ruleset ID, digest and independent reviewer.
6. If any field is unavailable or ambiguous, classification remains UNKNOWN and merge authorization remains disabled.

## Runtime integration requirements

Re-read PR head/base, target branch, ruleset and required-check state at evaluation and immediately before CONSUME. Bind evidence to exact SHAs. Reject changed head, stale base under Queue-OFF policy, missing check, wrong integration, pending/failing check, unavailable API, or mismatch. GitHub API observations are not proof that the proposed external ledger or cryptographic protocol is implemented.

## Additional fail-closed integration cases (design requirements)

- Closed PR: reject if PR state is not OPEN both during evaluation and final pre-submit readback; no merge API request may be issued for a closed PR (MA-T74).
- Pagination completeness: every paginated status/check response must be exhausted and internally consistent. Missing/duplicate cursor, incomplete page, API truncation or inconsistent totals means evidence is incomplete and no consume is permitted (MA-T75).
- Malformed authorization envelope/header: reject ambiguous or malformed framing deterministically; no permissive fallback parser (MA-T76).
- Delayed stale SUCCESS: bind each result to evaluator run identity, exact generation, exact head/base and freshness; reject results from superseded evaluator runs or changed policy/target (MA-T77).
- Ledger read consistency: authorization/consume decisions must use the authoritative primary/linearizable ledger read path; stale replica evidence is never acceptable (MA-T78).
- API 403, permission loss, app identity UNKNOWN, or incomplete branch/ruleset evidence remains UNKNOWN/fail-closed; do not infer enforcement from partial integration metadata.


## Base-SHA precondition limitation (official API contract)

The REST endpoint PUT /repos/{owner}/{repo}/pulls/{pull_number}/merge documents a request-body sha parameter that must match the PR head SHA; it does not expose a documented base-SHA precondition. The asynchronous merge endpoint also defines sha as the PR head SHA precondition. Therefore:

1. The integration MUST re-read the PR immediately before submission and compare the current base SHA with the base SHA bound into the consumed authorization.
2. If the base changed before this readback, do not submit (MA-T81).
3. If the base changes after this readback but before GitHub accepts the request, the interval remains a residual; no atomic base-SHA guarantee is claimed (MA-T83 / RR-14).
4. The sha API field protects the head precondition only. It must not be described as a base-SHA compare-and-swap.

Official reference: https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request (asynchronous merge endpoint section on the same page).
