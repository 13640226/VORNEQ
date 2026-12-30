# PR #943 — P0 H-01 / S-06 / M-03 candidate V2

Date: 2026-12-30. Parent: `61f9554271985bbe6c125b15173df4be2af57475`.
Observed main: `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`.

**CANDIDATE ONLY / MOCKED_TESTED / NOT OPERATIONALLY QUALIFIED.** No merge, main change, ruleset change, live revoke marker, owner credential use, external storage, DB/migration, LAB, paid service or deployment is authorized or performed by this package. PR remains Draft. Existing workflow YAML and CI invocation are unchanged.

## 1. Parent CI final readback

Exact parent head query: CI 52666633405 SUCCESS (12 successful jobs, one skipped Chat Recovery R3D/R3E); Security Audit 52666633308 SUCCESS; Global Quality Verification 52666633333 SUCCESS; Backup Restore Rehearsal 52666633422 SUCCESS; Worker R3D2 52666633317 SKIPPED. Merge Authorization 52666629842 SUCCESS executes the evaluator from main, not the candidate; combined commit status `merge-authorization=failure`.

Raw logs for jobs 162987752917, 162987752916, 162987752942 and 162987753010 (matrix entries which failed on the parent before the owner fixture correction) show 4471 Django tests each, OK with 424, 38, 31 and 31 skips respectively. Each also reports 125 governance regression tests. Those are runs on the prior candidate, not on the new patch. Dependency job 162987768434: Python and Worker each no known vulnerabilities, one ignored, CVE-2026-137940 exception active until 2027-01-31; File Intake no known vulnerabilities. No vulnerability-removal claim.

## 2. S-06 candidate SHA-wide writer, paired with existing reader

The existing read layer rejects any case-insensitive marker, regardless of state or recorder. A new structured denial carries exact SHA, numeric status ID and recorder classification. The candidate `record_sha_revocation` method is NOT invoked by any workflow, CLI, or evaluator entrypoint. It verifies the authenticated API account (immutable owner ID 199411505 plus login and type), fixed repository ID/owner, GitHub API host and exact existing full commit SHA before considering an append. An already observed marker is terminal and returned without another POST; unauthorized or unknown recorder classification is **not** an owner write receipt. A new marker uses a failure status on the explicit SHA and verifies the returned context/state/record ID/owner, then re-reads history and requires that exact marker. No ambiguous POST is acknowledged, no guessed target is used, no automatic retry after uncertain write; retrying with verified history is idempotent in the observed-marker case.

The candidate writer must never be driven by a mutable PR comment, an unverified caller, or an Actions service identity. It is not a live operational command. The source does not establish GitHub status retention, deletion resistance, simultaneous-writer atomicity, context limits, complete history under server faults, trigger delivery, or ownership ACL enforcement in production. S-06 v1.1 SHA-wide deny is distinct from authorization-ID tombstones: permanent SHA revocation overrides any scoped authorization on that SHA. Legacy comment cancellation is NOT permanent SHA revocation.

## 3. H-01/S-06 reference lifecycle model

`scripts/merge_authorization_ledger_model.py` is a pure offline reference, not the live authoritative store. It validates exact repository/PR/authorization/head/base scope; immutable owner ID; event ID and source digest; strict contiguous sequence with canonical hash-chain digest; independently supplied latest anchor; globally non-reusable authorization IDs; monotonic revoke including revoke before authorize; idempotent exact replay and rejection of conflicting event replay. A stale snapshot with a newer anchor is rejected. A distinct new authorization cannot erase a prior tombstone and any permanent SHA denial/unknown overrides active scoped eligibility. No mutable comment is consulted to derive model state.

`plan_append` returns a proposed next snapshot/anchor only, never a durable receipt. Its source-authenticated flag and anchor are **trusted caller inputs**, not independently verified by the model. The same stale snapshot plus stale anchor can still pass; a real external latest anchor, authenticated intake, atomic CAS/fencing, storage ACL, reconciliation, recovery and replay queue are mandatory. No actual storage adapter or live evaluator integration exists; the present executable evaluator still uses comment authority and cannot guarantee durable authorization-ID revocation across events. The extra pre/post status readbacks reduce a race but do not cure H-01. No storage architecture is chosen under the Architecture Freeze.

## 4. M-03 candidate partial mitigation

After exact runtime/target validation, the evaluator writes and verifies a pending legacy status before lengthy authorization reads. If pending POST or readback fails, no new success is attempted. Each status publication validates its exact response ID/context/state/description/attempt URL, then verifies the latest matching context for the exact SHA via the combined endpoint; absent/ambiguous/mismatching status is unconfirmed. Combined status is used only for latest publication confirmation, never to prove absence of a SHA revocation marker. The app-bound required-check source is unchanged. For pull_request_target only, exact historical event SHA (event and verified run PR association) permits failure-only signaling even if live PR GET fails; never treats that event SHA as the current head for success. For issue_comment, unresolved or invalid live target yields explicit no-verified-target log and failing job, never a guessed status. For merge_group, verified synthetic SHA permits pending and failure. Failure POST/readback uncertainty logs a separate unconfirmed marker and returns failing job. Required status source and freshness are not qualified merely by job failure.

PR path now rejects a changed authorization identity at the final gate, and rechecks exact PR/state and owner comments after success; group path rejects changed authorization identity at repeated reads. Both retain S-06 readback. A non-boolean or absent Draft flag is denied. These reads are non-atomic: loss of an event, failure before target resolution, simultaneous runs, success-to-failure interval and failed failure writes can still leave an older success. **An independent gate enforcing bounded freshness/authorization generation and latest event/anchor watermark is still required.** That gate must evaluate on exact head/base/repository/PR and approved evaluator identity; unknown clock, unavailable event/watermark, stale attempt or missing anchor deny. No TTL value, clock service or gate migration has been selected. Required Check migration (including app identity and AND policy with the existing context, never a temporary weakening) needs a separate owner-approved design and Ruleset change, plus proof of platform behavior. No live migration is authorized here.

## 5. Synthetic evidence

148 distinct tests on each of Python 3.12.16 and Python 3.13 (local cleared environment, Python audit hook denying socket and subprocess events; no full Django suite, no live API, no LAB). Existing explicit CI labels include the new model tests. Tests cover exact owner marker write/readback and idempotent observation, wrong recorder/repo/commit/API host, malformed or missing marker history, ambiguous POST and different/missing readback; scope reuse, replay, stale restoration, gap/tamper/order, revoke-before-authorize and unverified intake; pending before evaluation, pending failure, wrong/missing/duplicate/latest status, POST/readback errors, changed authorization ID and deleted/revoked comment after success, and historical event failure-only versus unresolved issue_comment. New-head CI must be separately read back after commit. Local mocks are not live GitHub enforcement evidence.

## 6. Required next qualification / unresolved

- H-01: REFERENCE_MODEL_MOCKED_TESTED / AUTHORITATIVE_INTEGRATION_ABSENT / OPEN.
- S-06: CANDIDATE_READER_AND_OWNER_WRITER_MOCKED_TESTED / RETENTION_AND_TRIGGER_UNVERIFIED / OPEN. Owner writer is dormant, no live credential/test.
- M-03: CANDIDATE_PENDING_AND_READBACK_MOCKED_TESTED / INDEPENDENT_FRESHNESS_GATE_ABSENT / OPEN.
- S-04: candidate evaluator provenance not independently runtime-verified.
- S-01/S-03/S-05; RR-14/RR-15; C02 and SC_07: unresolved. No closure claims.

Before any merge: owner decision on policy layers and architecture, independent trusted intake/anchor design and approved implementation, independent freshness/gate evidence, exact current main integration/readback, full CI and raw security results on final SHA, Required Checks and SHA-bound owner decision. Do not infer operational authorization from this candidate.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
