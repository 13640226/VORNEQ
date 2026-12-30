# VORNEQ Phase 1.1 — Addendum D
## Audit Log, Authorization / Revocation History, and Historical Ruleset Enforcement

**Historical observation date:** 2026-12-28
**Corrective review:** 2026-12-30; synchronized baseline `1b0be6836961ef8db665b58d5ff9cc49810361ba`  
**Review type:** READ_ONLY evidence reconciliation; documentation registration only  
**Repository:** `13640226/VORNEQ`  
**Historical base (2026-12-28):** `main` at `c58ae6385838f15a285249bd0606f441fb1c6f52`  
**Ruleset under review:** `28308775` — `VORNEQ-MAIN-PROTECTION-V1`  
**Related PRs:** #942, #943, #945  
**Classification:** PARTIAL EVIDENCE — HISTORICAL ENFORCEMENT NOT PROVEN

---

## 0. Executive disposition

This addendum records the historical 2026-12-28 read-only examination of GitHub repository metadata, PR #942 issue comments and timeline events, PR #942 commit statuses, workflow-run metadata, the Ruleset observed on 2026-12-28 JSON, the 2026-12-28 `main` branch-protection readback, the S-06 v1.1 specification, and PR #943's historical proposal/code diff.

The available evidence establishes:
- PR #942 was merged at `2026-12-28T07:41:40Z` with merge commit `c58ae6385838f15a285249bd0606f441fb1c6f52`.
- Three extant owner-authored authorization comments and four extant `merge-authorization` commit statuses are visible through the GitHub REST API.
- Three successful `issue_comment` workflow runs can be correlated with the three successful status publications on PR #942's head SHA.
- The Ruleset read on 2026-12-28 was `active`, targets `refs/heads/main`, requires 13 status contexts, and has no bypass actors.
- The branch-protection endpoint observed on 2026-12-28 simultaneously reports `protected=true`, while its legacy protection object has `enabled=false` and no required status checks.
- The S-06 v1.1 document on main explicitly classifies itself as `DESIGN_ONLY`, leaves critical assumptions unverified, and marks T46–T53 `NOT_EXECUTED`.
- At the historical review, PR #943 was open and unmerged; its description said H-01, M-03, S-06 and S-04 remain unresolved. Its historical patch changed the revoke-comment parser and tests but does not add a durable append-only revocation ledger.

The available evidence does **not** establish:
- a complete or authoritative historical GitHub Audit Log for Ruleset creation, edits, enforcement-mode changes, bypass changes, or administrative actors;
- an immutable, complete history of comment edits/deletions;
- an append-only, deletion-resistant authorization/revocation ledger;
- that the Ruleset was continuously enforcing the same policy at the exact time PR #942 merged;
- that the merge path rejected every bypass or alternative merge route at that historical moment.

Therefore:
`H-01 = OPEN / UNVERIFIED`  
`H-02 = OPEN / UNVERIFIED`  
`S-06 = OPEN / NOT_VERIFIED`  
`HISTORICAL_RULESET_ENFORCEMENT = NOT_PROVEN`  
`PHASE_1 = FAIL`

This is not a declaration of misconduct or proof that the PR #942 merge bypassed controls. It is an evidence sufficiency finding.

## 1. Evidence sources and retrieval boundary

Read-only sources retrieved during the historical 2026-12-28 review:

1. `GET /repos/13640226/VORNEQ/pulls/942` and PR #942 issue timeline.
2. `GET /repos/13640226/VORNEQ/issues/942/comments?per_page=100`.
3. `GET /repos/13640226/VORNEQ/pulls/942/comments?per_page=100` and `GET /repos/13640226/VORNEQ/pulls/942/reviews?per_page=100`.
4. `GET /repos/13640226/VORNEQ/statuses/4679805d90a34adafe0b36a8083d87b9a621bea0`.
5. `GET /repos/13640226/VORNEQ/actions/runs` and the three identified workflow-run records.
6. `GET /repos/13640226/VORNEQ/rulesets/28308775`.
7. `GET /repos/13640226/VORNEQ/branches/main`.
8. Main-branch files:
   - `docs/governance/S06_revocation_spec_v1.1_2026-12-28.md`
   - `docs/governance/OWNER_FULL_DEVELOPMENT_REOPENING_AUTHORIZATION_V1.md`
   - `.github/workflows/merge-authorization.yml`
   - `scripts/merge_authorization.py`
9. PR #943 metadata and per-file patch.

### Audit Log access limitation

An attempt to retrieve the organization/repository Audit Log endpoints was rejected by the connected GitHub retrieval layer as an endpoint outside its allowed public-repository read surface. No GitHub Audit Log payload was returned. This is a connector/tooling boundary, **not** a GitHub API 403/404 and **not** evidence that GitHub denied the repository owner access.

The repository owner is represented as a personal account in the repository metadata, not as an organization. No authorized organization/enterprise Audit Log connection or administrator-scope export was available in this evidence session. Accordingly, no Audit Log event, retention window, or historical Ruleset change is asserted here.

## 2. PR #942 authorization comment records

The issue-comments endpoint returned exactly three extant comments in the retrieved page. All three are authored by GitHub login `13640226`, numeric user ID `199411505`, with `author_association=OWNER`. Repository metadata identifies the owner with the same login and numeric ID.

| Comment ID | Created / updated UTC | Authorization ID | Head SHA | Base SHA |
|---|---|---|---|---|
| `8142702972` | 07:20:43 / 07:20:43 | `VORNEQ-OWNER-MERGE-942-20261228` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `dc02ac2e053389e4508ab6a0df149e022651af78` |
| `8143150975` | 07:40:29 / 07:40:29 | `VORNEQ-OWNER-MERGE-942-20261228-BASE5012` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `5012bb1ead8916335a978a37846e5d86ecd42ace` |
| `8143168858` | 07:41:15 / 07:41:15 | `VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH` | `4679805d90a34adafe0b36a8083d87b9a621bea0` | `5012bb1ead8916335a978a37846e5d86ecd42ace` |

Exact bodies returned:

```text
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228 PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ dc02ac2e053389e4508ab6a0df149e022651af78
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228-BASE5012 PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ 5012bb1ead8916335a978a37846e5d86ecd42ace
OWNER-AUTH-MERGE VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH PR #942 @ 4679805d90a34adafe0b36a8083d87b9a621bea0 BASE @ 5012bb1ead8916335a978a37846e5d86ecd42ace
```

For these three extant objects, `updated_at == created_at`. This only shows that the returned objects have no later update timestamp. It does not prove that no earlier comment was edited/deleted, that no comments are missing from the returned page, or that a historical Audit Log contains no such events.

The first authorization comment binds base SHA `dc02ac2`; the later two bind `5012bb1e`. They are not one unchanged authorization record. The two later comments are separate comment objects with distinct authorization IDs.

The PR review-comments endpoint and PR reviews endpoint returned empty arrays. This confirms no inline review comments or submitted PR reviews were returned by those endpoints; it does not substitute for the issue-comment or Audit Log history.

## 3. PR #942 status publication timeline

The statuses endpoint for PR head `4679805d90a34adafe0b36a8083d87b9a621bea0` returned four status objects in the `merge-authorization` context:

| UTC | Status ID | State | Description |
|---|---:|---|---|
| 07:20:27 | `62682866340` | FAILURE | `no valid owner authorization for 4679805d90a3` |
| 07:20:53 | `62682885050` | SUCCESS | `authorized by VORNEQ-OWNER-MERGE-942-20261228` |
| 07:40:40 | `62683789513` | SUCCESS | `authorized by VORNEQ-OWNER-MERGE-942-20261228` |
| 07:41:25 | `62683825128` | SUCCESS | `authorized by VORNEQ-OWNER-MERGE-942-20261228-BASE5012-REFRESH` |

All four records identify `github-actions[bot]` as the status creator. The status payload includes an avatar URL associated with integration number 15368; the returned status objects do not themselves expose a complete immutable provenance record for the workflow run or the evaluator source.

The state returned on 2026-12-28 by the statuses endpoint is `success`; the endpoint also returned the four status objects above. This is an observable mutable status history, not an append-only authorization ledger.

## 4. Workflow-run correlation and PR merge event

Three workflow-run records were independently retrieved:

| Run ID | Event | Run head SHA | Created UTC | Updated UTC | Conclusion |
|---|---|---|---|---|---|
| `52246979673` | `issue_comment` | `5012bb1ead8916335a978a37846e5d86ecd42ace` | 07:20:46 | 07:20:56 | SUCCESS |
| `52249821158` | `issue_comment` | `5012bb1ead8916335a978a37846e5d86ecd42ace` | 07:40:32 | 07:40:43 | SUCCESS |
| `52249932521` | `issue_comment` | `5012bb1ead8916335a978a37846e5d86ecd42ace` | 07:41:18 | 07:41:28 | SUCCESS |

Their actor and triggering actor fields both returned `13640226`. Their timestamps align with the three successful status publications in §3. The workflow run's `head_sha` is the main/evaluator ref `5012bb1e`, while the status target is the PR head `4679805d`. This confirms the run-to-status correlation already described in Addendum B; it does not by itself prove the legitimacy of the authorization decision or historical Ruleset enforcement.

The PR #942 issue timeline returned:
- `ready_for_review` at `06:10:43Z`;
- `referenced` at `07:20:14Z`, associated with PR head `4679805d...`;
- `merged` at `07:41:40Z`, actor login `13640226`, numeric ID `199411505`, merge commit `c58ae638...`;
- `closed` at `07:41:40Z`.

On 2026-12-28 the main branch endpoint resolved to merge commit `c58ae638...`; its commit has two parents, `5012bb1e...` and `4679805d...`. These facts establish the recorded merge and its commit ancestry. They do not prove which Ruleset policy was effective at the exact merge instant.

## 5. Ruleset observed on 2026-12-28 and branch-protection readback

The 2026-12-28 GET response for Ruleset `28308775` returned:

- name: `VORNEQ-MAIN-PROTECTION-V1`;
- enforcement: `active`;
- target: `branch`;
- include: `refs/heads/main`;
- exclude: `[]`;
- bypass actors: `[]`;
- four rule types: `deletion`, `non_fast_forward`, `pull_request`, `required_status_checks`;
- required status checks: 13, each bound to integration ID `15368`;
- strict required status checks: `true`;
- `required_approving_review_count=0`;
- `require_code_owner_review=false`;
- `require_last_push_approval=false`;
- `required_review_thread_resolution=false`.

The 2026-12-28 branch endpoint returned:
- `protected=true`;
- `protection.enabled=false`;
- legacy `required_status_checks.enforcement_level=off`;
- legacy `contexts=[]`, `checks=[]`.

This is a configuration snapshot from 2026-12-28. It is consistent with the active Ruleset being the visible configured merge control while the legacy branch-protection object has no required checks. It is not a snapshot of the exact merge instant and does not show whether the Ruleset was active, unchanged, or effectively applied at 07:41:40Z.

No Ruleset history or audit-log events were returned in this review. The observed `active` value must not be retroactively projected onto the historical merge.

## 6. Revocation lifecycle: specification versus implementation

### 6.1 Main-branch S-06 specification

On the historical main baseline, the file `docs/governance/S06_revocation_spec_v1.1_2026-12-28.md` was present at blob `d80552a8a465e29ca93fe5a6dbc5aa0d832df1a4`. Its own header classifies it as `DESIGN_ONLY`, proposed and awaiting review.

The proposal defines a durable revocation signal using a `merge-authorization/revoke` commit-status context. It explicitly lists as unverified assumptions:
- deletion and edit resistance of statuses;
- status retention;
- status-cap behavior;
- triggering the `status` event using the owner token;
- Draft reliably blocking merge.

Its T46–T53 test matrix is explicitly `NOT_EXECUTED`. T51 specifically anticipates failure if a writer can fill the main status context with success, and says S-06 does not solve that weakness without S-01.

Therefore publication of S-06 v1.1 is not proof of implementation, durable revocation, or enforcement.

### 6.2 main observed on 2026-12-28 implementation

The main observed on 2026-12-28 workflow `.github/workflows/merge-authorization.yml` at blob `58b7db47e7b7fde818d84b0637b7784450e1129c` still:
- triggers on `pull_request_target`, `issue_comment` created/edited/deleted, and `merge_group`;
- checks out `scripts/merge_authorization.py` from mutable `main`;
- grants the evaluator job `statuses: write`;
- publishes the `merge-authorization` commit status.

The main observed on 2026-12-28 script `scripts/merge_authorization.py` at blob `6a78108beb7669edaacb3dbb2293149654787a61` still describes and parses `OWNER-AUTH-REVOKE PR #<number>` as an issue-comment command. No append-only authorization/revocation database or immutable event ledger is evidenced by this source readback.

### 6.3 PR #943 proposal and code delta

At the historical observation PR #943 was `OPEN`, `NOT MERGED`, and its head was `34b029d2d2b35cd70dc43a79be929af40fcc0511`, based on main `c58ae638...`. Its description explicitly retains H-01, M-03, S-06, and S-04 as unresolved.

The historical patch at `34b029d2d2b35cd70dc43a79be929af40fcc0511`:
- permits a trailing annotation on the revoke comment regex;
- adds tests for annotated revocation and PR scoping;
- changes several evaluator deny paths to fail the Actions job;
- describes a proposed Actions check-run as the authoritative required check, with the commit status as supplemental telemetry.

That historical patch did not add an append-only revocation ledger, a deletion-resistant tombstone store, independent audit anchoring, or verified historical Ruleset enforcement. At the historical observation PR #943 was not merged; its changes were not part of the reviewed main. Its own description classifies the technical addendum as `DESIGN_ONLY` and says these findings remain unresolved.

### 6.4 Historical revocation result

The retrieved PR #942 issue comments contain three authorization comments and no revocation comment. The retrieved PR #943 issue timeline contains a `ready_for_review` event; its issue-comment collection returned no comments. No Audit Log history was available to establish deleted comments or revocation actions elsewhere.

No durable revocation event, immutable tombstone, or historical revocation record was found in the evidence set. This means `REVOCATION_HISTORY = NOT_ESTABLISHED`, not that no revocation ever occurred.

## 7. Finding register and disposition

| ID | Addendum D disposition | Evidence / remaining gap |
|---|---|---|
| H-01 | OPEN / UNVERIFIED | Extant comments are readable; complete edit/delete history and durable ledger are not established. |
| H-02 | OPEN / UNVERIFIED | Ruleset observed on 2026-12-28 snapshot is available; historical Ruleset audit events and enforcement continuity are not. |
| S-06 | OPEN / NOT_VERIFIED | Published design only; T46–T53 NOT_EXECUTED; main observed on 2026-12-28 still uses comments. |
| F-01 | OPEN / CRITICAL | Authorization comments remain mutable/deletable input. |
| F-03 / S-04 | OPEN / HIGH | Workflow observed on 2026-12-28 checks out evaluator from mutable main. |
| N-10 | OPEN / HIGH | Ruleset observed on 2026-12-28 requires zero human approvals. |
| N-16 | OPEN / HIGH | Commit Status can be re-posted; four status objects are visible for the same context and SHA. |
| N-20 | TRACEABILITY CORRELATED; C945-05 OPEN | Three successful issue_comment runs correlate with three success statuses; legitimacy remains separate. |
| N-26 | PARTIALLY RESOLVED | Run SHA and status target SHA are both visible; immutable evaluator provenance is not established. |
| N-28 | PARTIALLY RESOLVED | Three extant comment bodies and timestamps retrieved; no complete historical edit/delete log. |
| N-29 | RESOLVED WITH PRECISION | Login and numeric owner ID match repository metadata; this does not prove human account control. |
| N-31 | PARTIALLY RESOLVED | Trigger and run event types are visible; historical enforcement and full event provenance remain unproven. |

No other finding is closed by this addendum.

## 8. Required evidence to close H-01 / H-02 / S-06

### H-01 / authorization and revocation history
1. Obtain an authorized Audit Log export or equivalent administrator-scope evidence covering the relevant date range and repository.
2. Correlate comment IDs `8142702972`, `8143150975`, `8143168858` with create/edit/delete events, actor, timestamps, and source event IDs.
3. Identify any authorization/revocation comments or status events omitted from the historically retrieved collections.
4. Independently inspect the actual durable store, if implemented, including schema, privileges, append-only enforcement, retention, backup/restore and tamper evidence.
5. Execute no destructive or adversarial test without a separate explicit authorization and isolated test design.

### H-02 / historical Ruleset enforcement
1. Obtain Audit Log records for Ruleset `28308775` creation and every subsequent edit, enforcement-mode change, target/condition change, bypass actor change, and deletion/recreation event.
2. Establish the exact effective Ruleset version at `2026-12-28T07:41:40Z`.
3. Correlate the historical policy with PR #942's merge event, required contexts, check/status identity and the exact merge operation.
4. Establish whether any bypass actor or alternate merge path was effective at that time.
5. Obtain an authorized administrator readback; a repository-level point-in-time GET is not a substitute for historical administrative evidence.

### S-06 / durable revocation
1. Demonstrate that the authoritative revocation record is append-only and cannot be deleted or rewritten by the evaluator or ordinary repository writers.
2. Verify identity, event ordering, idempotency, exact repository/PR/SHA scope, status-cap behavior and retention.
3. Execute T46–T53 only in an explicitly authorized isolated environment, with raw evidence and exact candidate SHA.
4. Independently reconcile the durable ledger with source events and restore checkpoints.
5. Obtain independent adversarial review before any VERIFIED classification.

## 9. Explicit non-actions and governance boundary

This addendum records evidence only. During the historical evidence collection, no:
- Audit Log configuration or retention change;
- Ruleset, branch protection, workflow, evaluator, status or permission change;
- comment creation, edit or deletion;
- revocation status publication;
- migration, database or storage mutation;
- test, negative enforcement test, LAB execution, paid test, merge, deployment or release.

PR #945 subsequently merged at 2026-12-29T23:14:05Z into `1b0be6836961ef8db665b58d5ff9cc49810361ba`. PR #946 remains Draft; no further merge is authorized.

## 10. Final classification

```text
AUDIT_LOG_HISTORY = NOT_AVAILABLE_IN_THIS_REVIEW
AUDIT_LOG_BLOCKER = CONNECTOR_ALLOWLIST / AUTHORIZED_ADMIN_EXPORT_REQUIRED
PR_942_COMMENT_HISTORY = PARTIAL_EXTANT_OBJECTS_ONLY
PR_942_STATUS_HISTORY = FOUR_STATUS_OBJECTS_RETRIEVED
PR_942_RUN_CORRELATION = THREE_SUCCESSFUL_ISSUE_COMMENT_RUNS_CORRELATED
HISTORICAL_RULESET_SNAPSHOT_2026_12_28 = ACTIVE / 13_REQUIRED_CONTEXTS / ZERO_BYPASS_ACTORS
HISTORICAL_RULESET_ENFORCEMENT = NOT_PROVEN
REVOCATION_HISTORY = NOT_ESTABLISHED
S06 = OPEN / NOT_VERIFIED
H01 = OPEN / UNVERIFIED
H02 = OPEN / UNVERIFIED
PHASE_1 = FAIL
RELEASE_GATE = NO_GO
MERGE_AUTHORIZATION = NOT_QUALIFIED
EXECUTION_AUTHORIZATION = NOT_GRANTED
DEPLOY_AUTHORIZATION = NOT_GRANTED
LAB_AUTHORIZATION = NOT_GRANTED
LIVE_RELEASE_HOLD = PRESERVED
FINANCIAL_OPERATIONAL_HOLD = PRESERVED
ARCHITECTURE_FREEZE = HOLD
```

**Conclusion:** GitHub's state observed on 2026-12-28 and PR #942's extant objects provide useful traceability, but they do not supply the missing historical Audit Log or prove historical Ruleset enforcement. S-06 remains a design specification rather than a verified durable revocation control. Preserve all holds and keep PR #946 Draft.


## 11. Corrective reconciliation — D946-01 through D946-08 (2026-12-30)

- D946-01: synchronize with main `1b0be6836961ef8db665b58d5ff9cc49810361ba`, retaining historical baseline and branch ancestry.
- D946-02: PR #945 merged; post-merge CI 52634737487 and Security Audit 52634736939 succeeded; no operational qualification.
- D946-03 / D946-05: Addendum C §2.5 (C945-05 OPEN): the 07:40:40 status and evaluator log reported the initial authorization bound to dc02ac2 despite the extant 07:40:29 comment bound to 5012bb1e. Historical per-read base and comment snapshots unavailable; root cause and legitimacy NOT_ESTABLISHED. N-20 traceability correlation only, not closure or proof of misconduct.
- D946-04: PR #943 observed head `e4200e0bba7b849fe1443f2de087d4390feee125`, OPEN/DRAFT; description retains H-01, M-03, S-06 and S-04 open. Earlier patch observations are historical, not verification of this head.
- D946-06: preceding Ruleset, branch protection, source and status snapshots are historical observations from 2026-12-28, not fresh administrative evidence. No fresh Audit Log or Ruleset readback claimed.
- D946-07: original head `a5337e2b36e467ea58726c4f63a231bb993076d5` CI 52387492886 and Security Audit 52387492678 SUCCESS; security log reports one ignored CVE-2026-137940, exception until 2027-01-31. Fresh exact-head checks required.
- D946-08: S-06 design publication, implementation and operational qualification are separate gates. No durable ledger verified; T46–T53 NOT_EXECUTED. Separate authorization and isolated evidence required before operational tests. All findings and HOLDs preserved; DATABASE_GO=NO; MIGRATION_GO=NO; DEPLOY_GO=NO; MERGE_GO=NO.
