# MAIN-GATE-01 ? Release gate and proposed main protection

Status: proposal for repository settings; code change for the official deployment
gate. No live branch protection or ruleset change is made by this PR.
Baseline: main c8fe7a0c93034c56e868d0314fa993e533d5f1bf, PG18-01.

## Deployment gate (effective only after authorized merge)

Both preflight and trigger-time revalidation must require the following ten
successful jobs on the exact requested SHA, contained in main:

- test (3.11)
- test (3.12)
- test (3.14)
- test-postgres (3.11)
- test-postgres (3.12)
- test-postgres (3.14)
- test-postgres-18 (3.11)
- test-postgres-18 (3.12)
- test-postgres-18 (3.14)
- dependencies (Security Audit)

The controller reads official Actions workflow runs by the exact workflow file
(ci.yml and security.yml), main branch, exact SHA, and event. CI requires push;
Security Audit requires a push record and evaluates the latest push or scheduled
run for the same SHA. It requires the latest run number and complete successful
attempt, then verifies each job's SHA, run ID and attempt. A newer pending/failed
run, missing/duplicate job, wrong identity, missing workflow, incomplete API
response or API failure denies. Re-run all jobs if a partial rerun cannot
provide complete evidence. No arbitrary check with a matching name substitutes
for an official workflow. The deploy workflow requests actions: read instead
of checks: read; no write permission is added. Existing owner, staging,
one-use authorization, identity, hook and trigger-time checks are unchanged.

Historical SHAs without the full matrix become ineligible for deployment.
Existing running services are not changed by this gate. A rollback must use a
reviewed new main commit with compatible schema, fresh full CI and fresh owner
deploy authorization. No bypass or synthetic success is introduced.

This is a snapshot-based gate, not an atomic lock spanning GitHub and Render;
a change after the final API read remains a residual race.

## Proposed branch protection (NOT applied)

Use one active ruleset targeting exactly refs/heads/main, or equivalent classic
branch protection, not both without evaluating their combined behavior.

- Require a pull request before merging. Required approvals: 0 (owner's
  explicit SHA-bound authorization remains required; no new mandatory reviewer).
- Require the ten named checks listed above and the commit status
  merge-authorization. Do not substitute merge-authorization-evaluator:
  the evaluator job can succeed when its published commit status denies.
- Restrict each required check/status to its verified GitHub App source where
  GitHub permits; verify the actual source for merge-authorization, not a guess.
- Require branches to be up to date before merging (proposed). If the PR head
  changes, rerun checks and issue a new SHA-bound owner authorization.
- Block force pushes and deletion. No routine bypass list; enforce for admins
  where supported. Do not set a rule that forbids all updates and also prevents
  legitimate PR merges. Keep allowed merge strategies compatible with repository
  settings and existing controlled merge flow.
- Do not require merge queue, independent approvals or unrelated checks without
  separate owner decisions. Do not change Actions permissions or environments
  in live repository settings as part of this proposal.

## Separate activation and validation

1. After this PR is merged and all ten main jobs are green, inventory existing
   protection, inherited rulesets, effective permissions and open PRs read-only.
   A false protected field or empty repo ruleset list is not proof of no inherited
   organization-level policy.
2. Verify check names and sources on a real recent PR; verify that GitHub accepts
   the required status context. Preserve the current settings as a rollback
   record without secrets. Obtain separate owner authorization for activation.
3. Rehearse in a disposable repository or isolated branch: deny direct pushes,
   force pushes, deletion, missing/failed/pending checks, missing/edited/revoked
   owner comment, stale SHA and draft PR; allow authorized, up-to-date green PR.
4. Only then activate on main using owner-authorized repository settings.
   Verify effective enforcement, including admin behavior. Do not bypass the
   gate to recover a failure; document and obtain separate owner authorization
   for any rollback of settings.

## Residual limitations

The current merge-authorization status is SHA-scoped and asynchronously
evaluated; it is not a PR-specific atomic authorization transaction. Duplicate
head and retarget mitigations do not eliminate the stale-success race.
Continue exact-head owner checks immediately before merge; no claim of
eliminating this residual risk. Branch protection cannot prevent an authorized
administrator from changing the protection itself. Protect settings access,
audit changes, and address atomic merge authorization in a separate phase.

Workflow names and status source restrictions should be rechecked whenever CI
jobs are renamed or added. This proposal does not activate a live rule.
