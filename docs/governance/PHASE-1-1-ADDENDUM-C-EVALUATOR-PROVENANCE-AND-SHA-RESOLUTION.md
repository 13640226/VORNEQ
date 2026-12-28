# VORNEQ PHASE 1.1 — ADDENDUM C
## Evaluator Provenance and SHA Resolution

- Classification: READ-ONLY SOURCE REVIEW / DOCUMENTATION RECORD
- Review date: 2026-12-28
- Repository: `13640226/VORNEQ`
- Baseline branch: `main`
- Baseline commit observed: `c58ae6385838f15a285249bd0606f441fb1c6f52`
- Historical evaluator-run `head_sha` observed: `5012bb1ead8916335a978a37846e5d86ecd42ace`
- PR under historical examination: #942
- Scope: source provenance, event-to-PR SHA resolution, and status publication race analysis only.

> This addendum records a read-only examination. It does not change or qualify the Merge Authorization architecture, prove end-to-end Ruleset enforcement, or authorize any operational action.

---

## 1. Executive conclusion

The historical evaluator provenance path is now materially clearer. The workflow and evaluator source were retrieved at both commit `5012bb1ead8916335a978a37846e5d86ecd42ace` and baseline `c58ae6385838f15a285249bd0606f441fb1c6f52`. The retrieved contents of:

- `.github/workflows/merge-authorization.yml`
- `scripts/merge_authorization.py`

were identical across those two refs in the readback performed for this review.

The workflow checks out evaluator code from the mutable `main` branch, with `persist-credentials: false`; it does not check out or execute PR code. The evaluator derives the target PR from the event payload / issue number and GitHub API readback, then obtains the PR's current `head.sha` and `base.sha`. It does not use the workflow run's `github.sha` as the target PR status SHA.

The evaluator performs multiple reads and checks current PR head, base, branch, state, draft status, and comments before publishing. However, the final SHA-scoped status write is not atomic with the preceding authorization/comment reads. A time-of-check/time-of-use (TOCTOU) race therefore remains.

The evidence narrows the provenance and SHA-resolution questions but does not close the controlling enforcement uncertainties. In particular, H-01 and H-02 remain open; the workflow's mutable-main trust model remains a design limitation; and no negative enforcement test or Audit Log evidence is established by this addendum.

**Overall decision remains: PHASE_1 = FAIL; RELEASE_GATE = NO_GO; MERGE_AUTHORIZATION = NOT_QUALIFIED.**

## 2. Evidence reviewed

The read-only comparison covered the following source paths at both refs:

| Path | Historical ref | Baseline ref | Readback result |
|---|---|---|---|
| `.github/workflows/merge-authorization.yml` | `5012bb1ead8916335a978a37846e5d86ecd42ace` | `c58ae6385838f15a285249bd0606f441fb1c6f52` | Retrieved contents identical |
| `scripts/merge_authorization.py` | `5012bb1ead8916335a978a37846e5d86ecd42ace` | `c58ae6385838f15a285249bd0606f441fb1c6f52` | Retrieved contents identical |

**Hash qualification:** this review compared the retrieved file contents. A separate comparison of Git blob SHA values was not recorded as part of this evidence set. Therefore, do not describe the result as an independently verified blob-hash equality.

### 2.1 Workflow configuration observed

- One workflow file declares three event triggers: `pull_request_target`, `issue_comment`, and `merge_group`.
- Workflow-level permissions are empty (`permissions: {}`).
- The evaluator job declares `contents: read`, `pull-requests: read`, and `statuses: write`.
- The workflow checks out `main` for evaluator source and sets `persist-credentials: false`.
- The examined evaluator job uses the GitHub-provided token; no additional dedicated secret injection was observed in that job's reviewed configuration.
- The workflow does not check out or execute code from the PR head.

These observations describe the retrieved source configuration. They do not prove that the configured workflow was enforced by the Ruleset at the time of the historical merge.

### 2.2 Event and SHA resolution observed

The evaluator resolves the PR number using the event's `pull_request.number` or `issue.number`, then calls the GitHub API to retrieve the PR. It extracts the PR's current `head.sha` and `base.sha` and uses the PR head SHA as the target for the status publication.

For the three historical `issue_comment` runs associated with the SUCCESS status posts at 07:20:53, 07:40:40, and 07:41:25 UTC, the workflow-run `head_sha` was:

`5012bb1ead8916335a978a37846e5d86ecd42ace`

The status posts were targeted at PR #942 head:

`4679805d90a34adafe0b36a8083d87b9a621bea0`

This distinction is consistent with the evaluator resolving the PR head through the API rather than treating the issue-comment workflow run's own `head_sha` as the target status SHA.

### 2.3 Revalidation and remaining race

The evaluator re-reads relevant PR information and comments before publishing its status. The reviewed logic checks the current PR head and base SHA, branch, state, draft status, and authorization comments. This provides a freshness/revalidation layer.

However, the final status publication is a separate GitHub API operation. The comment/PR reads and the status write do not form one atomic transaction. A revocation, edit, deletion, or relevant PR state change can occur in the interval between the last read and status publication.

Consequently:
- the implementation narrows the race window but does not eliminate TOCTOU;
- no atomic compare-and-publish guarantee is established;
- a SHA-scoped status is not, by itself, an immutable authorization lifecycle record; and
- no claim of race-free revocation or durable authorization history is justified.

## 3. Finding dispositions

| Finding | Disposition in this addendum | Rationale / remaining boundary |
|---|---|---|
| N-20 | TRACEABILITY SUBSTANTIALLY RESOLVED; LEGITIMACY NOT ESTABLISHED | The three SUCCESS posts were correlated to distinct `issue_comment` workflow runs. This establishes a trace path, not that the underlying owner authorization was legitimate or unedited. |
| N-26 | PARTIALLY RESOLVED | The SHA-resolution mechanism is clear: PR identity is resolved through the event and API; target SHA is the PR's current head SHA. Revalidation exists, but the final status write is not atomic and the TOCTOU race remains. |
| N-27 | IMPLEMENTATION CONFIRMED; DESIGN LIMITATION REMAINS | The evaluator is loaded from mutable `main`. The two reviewed source files' retrieved contents were identical at the historical run ref and the reviewed main baseline. This does not provide immutable evaluator provenance. |
| N-31 | CONFIGURATION CLARIFIED | A single workflow declares `pull_request_target`, `issue_comment`, and `merge_group`. The issue-comment path resolves the PR using the issue number and API readback. This clarifies trigger relationship but does not prove enforcement. |
| N-28 | OPEN | The exact owner authorization comment body, timestamp, actor, edit state, and binding to PR head/base were not established in this source comparison. |
| N-29 | OPEN | The historical actor ID `13640226` was not independently cross-confirmed against the repository-owner identity in this addendum. |
| N-16 | OPEN — HIGH | The required Commit Status remains a mutable status surface. Source correlation does not make the status append-only or immutable. |
| H-01 | OPEN | Audit Log evidence was not available in this review; durable authorization/revocation lifecycle evidence is not established. |
| H-02 | OPEN — CONTROLLING | The source readback does not establish that the Ruleset was actively and effectively enforcing the relevant required context at the historical PR #942 merge time. |
| N-08 | OPEN | No negative enforcement test was performed or authorized. |
| N-10 | OPEN | The absence of required human reviews / CODEOWNER enforcement remains a separate governance and technical-enforcement question. Any owner-direct policy is not proof of GitHub technical enforcement. |

No finding is closed solely by this addendum. Existing finding IDs and severity classifications are retained; this record must not be used to silently downgrade any open item.

## 4. What this evidence establishes — and does not establish

### Established within the reviewed evidence boundary

1. The evaluator source was obtained from `main` by the workflow.
2. The workflow did not check out or execute PR code in the examined evaluator job.
3. The workflow supports the three reviewed event triggers.
4. The evaluator resolves the PR head SHA through GitHub API readback rather than relying on the issue-comment run's own `head_sha`.
5. Revalidation of PR metadata and comments occurs before status publication.
6. The final status write is not atomic with those reads.
7. Retrieved contents of the two reviewed source files were identical at the two compared refs.

### Not established

1. Immutable or cryptographically pinned evaluator provenance.
2. Atomic authorization validation and status publication.
3. Append-only, tamper-evident authorization/revocation history.
4. Exact legitimacy and edit/deletion history of the owner authorization comment.
5. Independent confirmation that actor ID `13640226` is the repository owner identity.
6. Audit Log evidence for Ruleset enforcement at the historical merge time.
7. Runtime negative proof that an unauthorized or spoofed status cannot satisfy the required context.
8. End-to-end enforcement of the Merge Authorization gate.
9. Closure of H-01, H-02, N-08, N-16, N-28, N-29, or any other open finding.

## 5. Required follow-up evidence (read-only first)

The following evidence gaps remain. Their listing is not authorization to perform a control-changing or adversarial test.

1. Retrieve the exact PR #942 authorization comment and record its full body, author identity, creation/update timestamps, and PR head/base binding. If the API does not expose edit history, explicitly record that limitation rather than infer an unedited state.
2. Independently resolve GitHub user ID `13640226` and compare the returned account identity with the repository owner identity.
3. If exact source identity is needed, retrieve the Git blob SHA metadata for both paths at both refs and compare those values; do not infer blob-hash equality from textual readback.
4. Obtain authorized Audit Log / Ruleset evidence relevant to the historical PR #942 merge. If unavailable, H-01 and H-02 remain open.
5. Keep any negative anti-spoof, race, or enforcement test separate and subject to its own explicit authorization and controlled design.

## 6. Governance and execution boundary

This addendum is a documentation record only.

- `LIVE_RELEASE_HOLD = PRESERVED`
- `FINANCIAL_OPERATIONAL_HOLD = PRESERVED`
- `ARCHITECTURE_FREEZE = HOLD`
- `RELEASE_GATE = NO_GO`
- `PHASE_1 = FAIL`
- `MERGE_AUTHORIZATION = NOT_QUALIFIED`
- `MERGE_GO = NO`
- `DEPLOY_GO = NO`
- `MIGRATION_GO = NO`
- `LAB_AUTHORIZATION = NOT_GRANTED`

No source implementation, workflow, Ruleset, branch protection, storage, ACL, database, secret, Render setting, or production configuration is changed or authorized by this document. No manual test, negative enforcement test, LAB action, paid test, migration, merge, deployment, or release is authorized or performed by this addendum.

A documentation commit and a Draft PR are not merge authorization, execution authorization, technical qualification, risk acceptance, or proof of enforcement. The PR must remain open and Draft pending separate review and evidence. No automatic closure of findings is implied.

---

**Final disposition:** Addendum C records a materially improved explanation of evaluator provenance and PR SHA resolution, while preserving the unresolved TOCTOU, mutable-main, mutable-status, owner-comment, identity, and Ruleset-enforcement gaps. The controlling gate remains **NO_GO**.
