# VORNEQ — W1 R10 RL-06 LAB Canary Evidence Addendum

Date: 2026-12-22
Repository: 13640226/VORNEQ
Base main SHA at preparation: 9a476c29a221b30cf81d1fd17616af4ae956a29a
Scope: Additive documentation-only evidence update for RL-06. Historical R9 and frozen attestations are not modified.

## Purpose and boundary

This addendum records the raw GitHub Actions evidence recovered for the SHA-pinned synthetic LAB canary. It updates only the execution-evidence substatus of RL-06. It does not qualify operational authority, close the wider RL-06 review, change any HOLD, or change the Release Gate.

## Run identity — GitHub readback

- Workflow: `.github/workflows/r2r2-wave1-canary-lab.yml`
- Workflow ID: 461027570
- Run ID: 50928574051
- Run attempt: 1
- Run number: 6
- Event: `workflow_dispatch`
- Trigger branch: `main`
- Trigger/head SHA (the workflow-dispatch commit): `9a476c29a221b30cf81d1fd17616af4ae956a29a`
- Job: `inert-canary`
- Job ID: 157214855131
- Job conclusion: `success`
- Run conclusion: `success`
- Run page: https://github.com/13640226/VORNEQ/actions/runs/50928574051
- Raw job logs: https://api.github.com/repos/13640226/VORNEQ/actions/jobs/157214855131/logs
- Artifacts: none returned by the Actions artifacts endpoint for this run.

## Candidate pin and checkout reconciliation

The raw job log records:
- Event guard accepted `GITHUB_REF=refs/heads/main`.
- `CANDIDATE_SHA=809eda0a43a3b537d16d7c983aee48dc0e49323a`.
- The workflow's only accepted dispatch candidate is that exact 40-character SHA.
- Checkout action was pinned to `actions/checkout@11d5960a326750d5838078e36cf38b85af677262`, with `persist-credentials: false`.
- Checkout fetched and detached-checked-out the exact candidate SHA.
- `git rev-parse HEAD` returned `809eda0a43a3b537d16d7c983aee48dc0e49323a`; the workflow's equality assertion passed.

Therefore the run was triggered from main at `9a476c29a221b30cf81d1fd17616af4ae956a29a`, while the code under test was the separately pinned candidate `809eda0a43a3b537d16d7c983aee48dc0e49323a`. These two SHA roles must not be conflated.

## Five accepted design rows — raw result reconciliation

The canonical evidence emitted by `check_canary.py` records all five rows as `LAB_CANARY_PASS`. Each observed `design_row_sha256` exactly matches the corresponding `accepted_design_row_sha256` in `labs/r2r2_wave1/scope.json` at candidate SHA `809eda0...`.

| Execution order | ID | Alias | Checks | Failed | Result | Accepted design-row SHA-256 |
|---:|---|---|---:|---:|---|---|
| 1 | VQ-AUTH-011 | META-01 | 12 | 0 | LAB_CANARY_PASS | `bde8cddb57ff50304c16ee8fa94ff89506f2b01c0b245330652dc630791d347a` |
| 2 | VQ-AUTH-001 | AC-01 | 127 | 0 | LAB_CANARY_PASS | `bfd20cfdc07a972bd7804fc16c2fab5a3974d2ebc124d0ecb2513647e1e5cc07` |
| 3 | VQ-AUTH-002 | AC-02 | 15 | 0 | LAB_CANARY_PASS | `6a8b490ad0e713b0056b3bacb1e7b0aa42668d12959ae169e4b084be9b9a75f9` |
| 4 | VQ-AUTH-003 | AC-03 | 99 | 0 | LAB_CANARY_PASS | `e560e72aa73b8abb7cf101d8f91eb5cb2149b9cc3d97425798f9e86c8c7ade07` |
| 5 | VQ-AUTH-004 | AC-04 | 4 | 0 | LAB_CANARY_PASS | `d1ee1c8afe992418ac7b92c2e49333747c251bab3069ff4d4b4d0d2113c09d3c` |

Total: **257 checks; 257 pass; 0 failed**. META-01 executed first. The evidence records the expected synthetic scope `SYNTHETIC_ISOLATED_CANARY_ONLY`.

The program emitted canonical evidence digest:
`751fc6c94b771aac01fa53c510562754f3afb79fa705cda29b6aaf8ab39dd334`

This digest is transcribed from the raw job log; this addendum does not claim an independent external witness or immutable timestamp for it.

## Isolation and cleanup evidence

The workflow and run log establish the disposable fixture boundary:
- PostgreSQL image pinned to `postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35`.
- The canary script asserts database `w1_canary` and `server_version_num=180007`.
- Database network created with Docker `--internal`; no published database port.
- The script asserts `fsync`, `synchronous_commit`, and `full_page_writes` are on.
- Only six synthetic login roles are exercised; the setup connection is separate from the test actors.
- The workflow includes an `if: always()` cleanup step to remove the disposable database and network; the job reports success, including that cleanup step.
- No Production connection, Production database, deployment, migration, external effect, or real credential is part of this test.

## Scope limits — explicitly preserved

The accepted scope itself excludes actual VORNEQ ACL and authority, signature verification, admission, barriers, real keys, external effects, Production, merge, and deployment. The test uses a disposable synthetic PostgreSQL fixture and does not prove that the real VORNEQ database or runtime has the same properties.

The raw script's AC-04 row explicitly records the bootstrap administrator as outside the threat model. Consequently, this result must not be described as proof of resistance to a local PostgreSQL superuser or as operational authority qualification.

The run log also contains a Node.js 20 deprecation warning for the pinned checkout action. It did not fail this run, but remains a maintenance observation for a future workflow-only review.

## RL-06 status reconciliation

- Previous R9 entry `RL-06: Canary on merge SHA — NOT_EXECUTED` is historically accurate as of that report's cut-off and is superseded only for the execution fact by this addendum.
- `RL06_LAB_CANARY_EXECUTION = VERIFIED_PASS_FOR_PINNED_CANDIDATE_809EDA0`.
- `RL06_ACCEPTED_DESIGN_ROW_MATCH = VERIFIED` (five of five row hashes match).
- `RL06_RAW_CHECK_RESULTS = 257_PASS_0_FAIL`.
- `RL06_INDEPENDENT_REVIEW_AND_WIDER_CLOSURE = PENDING`.
- `RL07_RUNTIME_HOLD_READBACK = NOT_VERIFIED`.
- `OPERATIONAL_QUALIFICATION = NOT_QUALIFIED`.
- `RELEASE_GATE = NO_GO` (unchanged).

All other RL-01 through RL-05 statuses remain unchanged from R9. All live and financial operational HOLDs remain preserved as policy; no runtime readback is asserted.

## Explicit non-authorization

This evidence addendum grants no deployment, migration, Production access, paid execution, secret change, operational activation, authority qualification, release approval, or permission to change or remove any HOLD. The Release Gate remains `NO_GO`.

## Source references

- Run: https://github.com/13640226/VORNEQ/actions/runs/50928574051
- Job logs: https://api.github.com/repos/13640226/VORNEQ/actions/jobs/157214855131/logs
- Workflow on main: https://github.com/13640226/VORNEQ/blob/main/.github/workflows/r2r2-wave1-canary-lab.yml
- Candidate canary script: https://github.com/13640226/VORNEQ/blob/809eda0a43a3b537d16d7c983aee48dc0e49323a/labs/r2r2_wave1/check_canary.py
- Candidate scope: https://github.com/13640226/VORNEQ/blob/809eda0a43a3b537d16d7c983aee48dc0e49323a/labs/r2r2_wave1/scope.json
- Prior R9 reconciliation (historical, unchanged): https://github.com/13640226/VORNEQ/blob/main/docs/audits/w1-fix01-r2/c06/W1-STATUS-RECONCILIATION-R9.md
