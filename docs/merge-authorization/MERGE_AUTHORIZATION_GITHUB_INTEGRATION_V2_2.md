# Merge Authorization GitHub Integration V2.2

**Status: DESIGN ONLY; read-only baseline observation is not an enforcement qualification.**

## Baseline observed on 2026-12-26

Repository: `13640226/VORNEQ`; default branch: `main`; main SHA: `75d60bc2aebd4a01e35fa02826d59a5f3ca973ce`. PR #930 is merged; its head was `e7daf3d3783147e1646a9339d8bf1ababe8fbbde`. Ruleset `VORNEQ-MAIN-PROTECTION-V1`, ID `28308775`, is active and targets `refs/heads/main`.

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
