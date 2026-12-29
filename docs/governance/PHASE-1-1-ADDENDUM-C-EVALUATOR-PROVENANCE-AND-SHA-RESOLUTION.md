# VORNEQ PHASE 1.1 — ADDENDUM C
## Evaluator Provenance and SHA Resolution

- Classification: READ-ONLY SOURCE REVIEW / DOCUMENTATION RECORD
- Review date: 2026-12-28
- Corrective documentary readback: 2026-12-29 (PR #945; C945-01 through C945-05)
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

**Blob identity readback (2026-12-28):** GitHub Contents API returned the following blob SHA values at both refs. Each path's blob SHA matched across the two commits:

| Path | Blob SHA at 5012bb1 | Blob SHA at c58ae63 | Result |
|---|---|---|---|
| `.github/workflows/merge-authorization.yml` | `58b7db47e7b7fde818d84b0637b7784450e1129c` | `58b7db47e7b7fde818d84b0637b7784450e1129c` | IDENTICAL |
| `scripts/merge_authorization.py` | `6a78108beb7669edaacb3dbb2293149654787a61` | `6a78108beb7669edaacb3dbb2293149654787a61` | IDENTICAL |

This establishes identical Git blob identity for these two paths at the two reviewed refs; it does not establish immutable provenance for future workflow runs, because the workflow still checks out the mutable `main` ref.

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

### 2.4 PR #942 owner-comment and account-identity readback

A separate read-only readback of PR #942's issue comments and repository metadata produced the following records. All three comments were authored by GitHub login `13640226`; each comment object returned numeric user ID `199411505`. The repository metadata identifies owner login `13640226` with numeric owner ID `199411505`. Thus the comment author account matches the repository-owner account in the retrieved API data. `13640226` is the login, not the numeric GitHub user ID.

| Comment ID | Created / updated (UTC) | Authorization ID | PR head SHA | Bound base SHA |
|---|---|---|---|---|
| `8142702972` | `07:20:43 / 07:20:43` | `VORNEQ-OWNER-MERGE-942-20261228` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `dc02ac2e053389e4508ab6a0df149e022651af78` |
| `8143150975` | `07:40:29 / 07:40:29` | `VORNEQ-OWNER-MERGE-942-20261228-BASE5012` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `5012bb1ead8916335a978a37846e5d86ecd42ace` |
| `8143168858` | `07:41:15 / 07:41:15` | `VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `5012bb1ead8916335a978a37846e5d86ecd42ace` |

Exact comment bodies returned by the API:

```text
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228 PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ dc02ac2e053389e4508ab6a0df149e022651af78
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228-BASE5012 PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ 5012bb1ead8916335a978a37846e5d86ecd42ace
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ 5012bb1ead8916335a978a37846e5d86ecd42ace
```

For each returned comment object, `updated_at` equaled `created_at`; the API readback therefore showed no edit timestamp on these three extant comments. This is not a complete audit of deleted comments or historical edit/deletion events, and it does not make comments immutable. The first authorization comment binds a different base SHA from the two later comments; the latter two bind base `5012bb1e`. Do not collapse these into one unchanged authorization record.

The three records support attribution and SHA-binding traceability. They do not remove the mutable-comment risk, prove historical Ruleset enforcement, or establish that a status could not be overwritten or re-posted by another authorized status writer.

### 2.5 Corrective readback — historical authorization-selection discrepancy (C945-05; OPEN)

On 2026-12-29, GitHub REST run/job/status metadata and the decoded evaluator job logs were retrieved directly. Each run's checkout log reported commit `5012bb1ead8916335a978a37846e5d86ecd42ace`, and the evaluated target was PR #942 head `4679805d90a34adafe0b36a8083d87b9a621bea0`.

| Evaluator run / job | Status time (UTC, 2026-12-28) | Authorization ID reported by both log and status |
|---|---|---|
| [52246979673](https://github.com/13640226/VORNEQ/actions/runs/52246979673) / 161569192045 | 07:20:53 | `VORNEQ-OWNER-MERGE-942-20261228` |
| [52249821158](https://github.com/13640226/VORNEQ/actions/runs/52249821158) / 161578239444 | 07:40:40 | `VORNEQ-OWNER-MERGE-942-20261228` |
| [52249932521](https://github.com/13640226/VORNEQ/actions/runs/52249932521) / 161578594842 | 07:41:25 | `VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH` |

The middle run began at 07:40:32 UTC, after the extant comment at 07:40:29 UTC (ID `8143150975`) naming `VORNEQ-OWNER-MERGE-942-20261228-BASE5012`. Nevertheless, its evaluator log and status both reported the initial authorization ID, which is bound in its extant comment to base `dc02ac2e053389e4508ab6a0df149e022651af78`, rather than the later comment's base `5012bb1ead8916335a978a37846e5d86ecd42ace`. Checkout identity of the evaluator does not establish the PR base SHA returned by each historical API read. The run and status times correlate, but no captured per-read historical PR base/comment snapshot or complete Audit Log is available here.

**Disposition:** C945-05 = OPEN / HISTORICAL AUTHORIZATION-SELECTION DISCREPANCY; root cause NOT_ESTABLISHED. Do not infer the base at the time of either API read, a stale/fresh comment selection, an unauthorized merge, or retroactive legitimacy from this discrepancy. N-20 remains traceability only; H-01 and H-02 remain OPEN. Seek the exact historical PR base and comment inventory/readback evidence and event provenance if retained; if not recoverable, record the evidentiary limitation. No replay, status mutation, or negative enforcement test is authorized by this corrective record.

## 3. Finding dispositions

| Finding | Disposition in this addendum | Rationale / remaining boundary |
|---|---|---|
| N-20 | TRACEABILITY CORRELATED; AUTHORIZATION-SELECTION DISCREPANCY OPEN; LEGITIMACY NOT ESTABLISHED | The three SUCCESS posts were correlated to distinct `issue_comment` workflow runs and evaluator logs. The middle reported authorization differs from the later extant comment (see §2.5); the root cause and historical PR base/comment readbacks are not established. This is a trace path, not proof of legitimacy or absence of edits. |
| N-26 | PARTIALLY RESOLVED | The SHA-resolution mechanism is clear: PR identity is resolved through the event and API; target SHA is the PR's current head SHA. Revalidation exists, but the final status write is not atomic and the TOCTOU race remains. |
| N-27 | IMPLEMENTATION CONFIRMED; DESIGN LIMITATION REMAINS | The evaluator is loaded from mutable `main`. The two reviewed source files' retrieved contents were identical at the historical run ref and the reviewed main baseline. This does not provide immutable evaluator provenance. |
| N-31 | CONFIGURATION CLARIFIED | A single workflow declares `pull_request_target`, `issue_comment`, and `merge_group`. The issue-comment path resolves the PR using the issue number and API readback. This clarifies trigger relationship but does not prove enforcement. |
| N-28 | PARTIALLY RESOLVED | Exact bodies, comment IDs, author account, created/updated timestamps, and head/base bindings for three extant authorization comments were read back. No edit timestamp is shown, but deleted-comment and complete historical edit/deletion evidence remains unavailable; the mutable-comment risk stays open. |
| N-29 | RESOLVED WITH PRECISION | Comment author login `13640226` and numeric user ID `199411505` match the repository owner login and numeric owner ID returned by GitHub. `13640226` is the login, not the numeric user ID. This confirms account identity in API metadata, not human account control or historical audit provenance. |
| N-16 | OPEN — HIGH | The required Commit Status remains a mutable status surface. Source correlation does not make the status append-only or immutable. |
| H-01 | OPEN | Audit Log evidence was not available in this review; durable authorization/revocation lifecycle evidence is not established. |
| H-02 | OPEN — CONTROLLING | The source readback does not establish that the Ruleset was actively and effectively enforcing the relevant required context at the historical PR #942 merge time. |
| N-08 | OPEN | No negative enforcement test was performed or authorized. |
| N-10 | OPEN | The absence of required human reviews / CODEOWNER enforcement remains a separate governance and technical-enforcement question. Any owner-direct policy is not proof of GitHub technical enforcement. |

N-29 is resolved only to the narrow account-identity extent stated above. C945-05 remains OPEN as an observed historical authorization-selection discrepancy, not an established enforcement violation. No other finding is closed by this addendum. Existing finding IDs and severity classifications are retained; this record must not be used to silently downgrade any open item.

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
5. Independent evidence of human account control or historical Audit Log provenance beyond the matching GitHub login and numeric user ID.
6. Audit Log evidence for Ruleset enforcement at the historical merge time.
7. Runtime negative proof that an unauthorized or spoofed status cannot satisfy the required context.
8. End-to-end enforcement of the Merge Authorization gate.
9. Closure of H-01, H-02, N-08, N-16, N-28, or any other still-open finding.

## 5. Required follow-up evidence (read-only first)

The following evidence gaps remain. Their listing is not authorization to perform a control-changing or adversarial test.

1. **Completed for the three extant comments only:** exact bodies, IDs, authors, created/updated timestamps and head/base bindings were re-read on 2026-12-29 (see §2.4). Complete edit/deletion history remains NOT_VERIFIED; current objects cannot establish immutable history.
2. **Completed for API account metadata only:** GitHub login `13640226` and numeric user ID `199411505` match the repository owner's metadata and all three extant comment authors. N-29 is resolved only at that narrow account-identity scope, not as human-control or Audit Log proof.
3. **Completed for the two exact reviewed refs:** both source paths' Git blob SHAs and retrieved contents were re-read and matched across the historical and baseline revisions (see §2). This does not pin future workflow execution.
4. **Open:** obtain authorized Audit Log / Ruleset evidence relevant to the historical PR #942 merge. If unavailable, H-01 and H-02 remain open.
5. Keep any negative anti-spoof, race, or enforcement test separate and subject to its own explicit authorization and controlled design.
6. **Open (C945-05):** reconcile the three historical evaluator log/status records with the exact base SHA and comment inventory returned at the relevant historical API reads; document any irreducible missing evidence. No causal inference or retrospective authorization.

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
