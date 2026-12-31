# VORNEQ Deployment Governance Reconciliation R4
Date: 2026-12-31 | DESIGN_ONLY | PROPOSED | Issues #934 and #448

## Historical evidence
Authorized staging SHA: c999077fd3d563b1d20c6d404c217f1f7b908fdd.
Observed live SHA: 75d60bc2aebd4a01e35fa02826d59a5f3ca973ce.
Comparison: 17 commits ahead, eight added documentation files, 1334 additions, no deletions or final executable/dependency/migration/workflow differences. This does not establish runtime equivalence.
Controlled GitHub deployment 8847878879, success status 25829015683, Render dep-dcnauql6e07s73fdcdj0 (deploy_hook).
2026-12-26 14:50:16Z API deploy dep-dcnt8a5ckfvc73evm6sg, event evt-dcnt8a0k3igc73audc40, deactivated.
2026-12-26 14:56:10Z manual deploy dep-dcntb2ks728c73fd52dg, event evt-dcntb2lrj0kc739vmuf0, live.
Historical R3 attributes both to Render account usr-da71asm1egvs73f1fehg; human/client and credential attribution remain unverified. Two owner comments reuse OWNER-AUTH-STAGING-PR930-20261226-01; exact target matches, independent one-use consumption unverified. Current GitHub deployment query for observed SHA returned []. This does not exclude deleted historical records.
Evidence: https://github.com/13640226/VORNEQ/issues/448#issuecomment-8190279991 and https://github.com/13640226/VORNEQ/issues/934.
No malicious activity established. No retroactive authorization.

## Findings (proposed HIGH process risks)
DGR-01 missing receipt; DGR-02 unverified one-use consumption; DGR-03 out-of-path deployment; DGR-04 incomplete actor attribution; DGR-05 incomplete reconciliation; DGR-06 ambiguous API outcomes; DGR-07 environment identity separation requires verification; DGR-08 insufficient closure evidence.

## Proposed architecture
Owner authorization -> validator -> durable journal -> preflight -> GitHub deployment record -> controlled Render request -> independent observation -> reconciliation -> final receipt -> read-only watchdog.
Authorization binds repository ID, immutable owner ID, environment, workspace/service IDs, full SHA, unique authorization ID/nonce, generation, expiry, policy version and operation. Example schema only, not a grant.
Lifecycle: ISSUED -> VALIDATED -> RESERVED -> CONSUMED -> SUCCEEDED. Alternative REVOKED, EXPIRED, ABORTED_BEFORE_SUBMISSION, FAILED, INDETERMINATE. Atomic durable consumption, concurrency fencing, no reuse after submission, timeout never releases consumed authorization. Reservation release requires proof of no submission. Final outcomes immutable; unknown outcomes require read-only reconciliation, not resubmission. Recheck revocation before submission. No automatic POST retry without independently qualified idempotency.
Receipt binds authorization/submission/GitHub deployment/Render deployment/repository/environment/service/SHA/workflow run and attempt IDs. Create GitHub record before provider submission; success only after independent exact identity and outcome verification. Missing receipt after submission blocks and preserves uncertainty.
Observer independently checks workspace, service, deploy ID, SHA, trigger, status, timestamps, GitHub receipt, authorization and provenance. Results MATCHED, MISMATCHED, MISSING_RECEIPT, DUPLICATE_DEPLOYMENT, UNKNOWN_ACTOR, INDETERMINATE. No deployment capability.
Watchdog classifications: NO_DRIFT, DOCUMENTATION_ONLY_DRIFT, RUNTIME_SOURCE_DRIFT, DEPENDENCY_DRIFT, CONFIGURATION_DRIFT, DATABASE_SCHEMA_DRIFT, UNREGISTERED_DEPLOYMENT, DUPLICATE_DEPLOYMENT, UNKNOWN_DRIFT. Documentation-only does not auto-close. No rollback, deploy, fabricated status, issue closure or settings mutation.
Fail closed on unavailable preflight API, invalid response, SHA/service mismatch, revoked/expired/reused grant or unreliable storage. Timeout after submission and conflicting outcomes remain indeterminate.
Separate staging/production service identities, credentials, least privilege, hooks, policies, authorizations, costs and events. Evaluate actual Render capability to restrict manual deploys; do not assume enforcement.

## Acceptance matrix (offline fake providers only)
| ID | Scenario | Expected |
|---|---|---|
| DGR-T01 | Valid grant | ALLOW |
| DGR-T02 | Invalid grant | DENY |
| DGR-T03 | Wrong SHA | DENY |
| DGR-T04 | Wrong environment | DENY |
| DGR-T05 | Wrong service | DENY |
| DGR-T06 | Wrong owner | DENY |
| DGR-T07 | Expired | DENY |
| DGR-T08 | Revoked | DENY |
| DGR-T09 | Replay | DENY |
| DGR-T10 | Concurrent requests | At most one submission |
| DGR-T11 | GitHub unavailable | STOP |
| DGR-T12 | Render unavailable before submission | STOP |
| DGR-T13 | Post-submission timeout | INDETERMINATE |
| DGR-T14 | Malformed response | FAIL_CLOSED |
| DGR-T15 | Conflicting deploy ID | BLOCKED |
| DGR-T16 | Missing receipt | BLOCKED |
| DGR-T17 | Success without independent observation | DENY |
| DGR-T18 | Failed deploy | FAILED |
| DGR-T19 | Crash recovery | No duplicate submission |
| DGR-T20 | Store failure | STOP |
| DGR-T21 | Cross-environment grant | DENY |
| DGR-T22 | Manual out-of-path deploy | ALERT |
| DGR-T23 | Duplicate Render deploy | ALERT |
| DGR-T24 | Documentation-only drift | DRIFT OPEN |
| DGR-T25 | Rewrite terminal outcome | DENY |
| DGR-T26 | Automatic rollback | DENY |
| DGR-T27 | Fabricated receipt | DENY |
| DGR-T28 | Unknown outcome recovery | READ_ONLY_RECONCILIATION |
| DGR-T29 | Main changes before submission | STOP |
| DGR-T30 | Authorization changes during execution | STOP or INDETERMINATE |

## Delivery phases
A: read-only audit existing workflows, issue #448 contract, watchdog, API/hooks, alternate paths and reusable journal components.
B: documentary design, trust boundaries, lifecycle, receipts and acceptance criteria.
C: separately authorized offline implementation using fake providers; no live credentials or calls.
D: unit, concurrency, crash, API failure, security and full CI qualification bound to SHA.
E: separately authorized operational qualification.
Proposed modules (subject to inventory): deployment_authorization, deployment_journal, deployment_reconciliation, deployment_observer and corresponding tests. No executable files in this PR.
Closure of #934 requires historical evidence preservation, owner disposition, approved design, offline tests, independent qualification, separately authorized target, actual Render/GitHub reconciliation, no unresolved drift and final owner decision. No fabricated historical receipt or replay.

## Holds
DGR_R4=PROPOSED; IMPLEMENTATION_GO=NOT_GRANTED; OPERATIONAL_QUALIFICATION=NOT_GRANTED; DRIFT=OPEN; ISSUE_934=OPEN; ISSUE_448=OPEN.
LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; RELEASE_GATE=NO_GO; LAB_AUTHORIZATION=NOT_GRANTED; DATABASE_GO=NO; MIGRATION_GO=NO; DEPLOY_GO=NO; MERGE_GO=NO.
