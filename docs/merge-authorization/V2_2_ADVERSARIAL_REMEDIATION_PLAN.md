# VORNEQ — V2.2 Adversarial Remediation Plan

Status: PROPOSAL / DESIGN-ONLY / NOT QUALIFIED  
Source review target: PR #933, head `0451faf99de48174ff203a630c99b89cbd80d3ff`  
Branch base: Main commit `dc02ac2e053389e4508ab6a0df149e022651af78`  
Scope: documentation-only planning; no implementation, test execution, LAB, merge, deployment, migration, or governance-gate closure.

## 1. Purpose and disposition

This plan records the remediation work required after the source-based adversarial review of PR #933. PR #933 remains OPEN and DRAFT and must not be merged as-is. The remediation is intentionally separated from PR #933 and is based on the then-current Main commit recorded above, not on the PR #933 head.

This document is a plan, not evidence that any remediation has been implemented, tested, independently verified, or accepted. Every proposed change must be reviewed against the live repository and exact candidate SHA before any later decision.

## 2. Evidence and terminology rules

The following distinctions are mandatory:

- REPORTED is not VERIFIED.
- DESIGN_ONLY is not IMPLEMENTED or VERIFIED.
- DOCUMENTED is not ENFORCED.
- A design finding mapped to a rule is not necessarily RESOLVED.
- CLOSED_WITH_LIMITATIONS is not RESOLVED.
- CI success is not LAB qualification or governance authorization.
- A successful individual check does not override a failing required aggregate context.
- A GitHub API read is evidence only for the exact resource, identity, permissions, and time of that read.

No result may be labelled PASS unless the relevant test was actually executed against a defined implementation and its evidence was retained.

## 3. Remediation register

### R-01 — Reconcile the complete V2.1-to-V2.2 crosswalk

Finding: DeepSeek F-01.  
Priority: P0.

Required work:

1. Reconcile all 50 V2.1 transcript rows against the final V2.2 matrix, including supplemental cases MA-T73..MA-T80 and any approved additions.
2. Update the row-level mapping, classification, and rationale; do not leave a row marked MISSING_CONFIRMED while claiming it is covered elsewhere. Classify V2.1 rows 10 and 49 as REDEFINED because atomic generation supersession is not a literal DENY of replacement issuance.
3. Ensure the crosswalk identifies the exact V2.2 matrix revision MA-T01..MA-T83 and does not retain stale 72-case framing.
4. Recalculate totals from the actual 50 rows. Preserve provenance limitations: the V2.1 source remains transcript-recovered unless an original repository artifact is independently established.
5. Explicitly identify one-to-many and semantic mappings; a similarly named case is not automatically equivalent.

Acceptance:

- Exactly 50 source rows are present, each with a non-empty classification and explicit V2.2 mapping or reasoned disposition. Rows 10, 46 and 49 are explicitly REDEFINED with rationale; totals are 32 / 11 / 7 / 0 / 0.
- All classification totals sum to 50.
- No row is simultaneously MISSING_CONFIRMED and described as covered.
- Every claimed supplemental mapping points to a case whose preconditions and expected outcome actually test the same security property.
- Provenance and official V2.1 adoption remain UNKNOWN unless supported by independent source evidence.

### R-02 — Disposition MA-T46 without restoring RESERVED by implication

Finding: DeepSeek F-02.  
Priority: P0.

The V2.2 architecture expressly removes the authorization RESERVED state and authorization-reservation TTL. MA-T80 concerns a stream-gate lease and fencing token; it is not semantically equivalent to authorization reservation expiry/re-reserve.

Required work:

1. Classify the V2.1 MA-T46 row as REDEFINED or NOT_APPLICABLE, with an explicit architectural rationale approved in the design.
2. State that the old reservation-expiry behavior is intentionally absent in V2.2; do not claim it is covered by MA-T80.
3. Explain the replacement safety property: ACTIVE authorization can be guardedly consumed once; CONSUMED is durable and cannot be replayed; gate-lease expiry aborts the writer attempt and fencing rejects the stale holder.
4. Remove any unqualified statement that MA-T73..MA-T80 “cover all eight gaps.” Seven supplemental cases may address seven parser/API/ledger/anchor gaps; MA-T46 requires its own explicit redefinition disposition.

Acceptance:

- Crosswalk row 46 is explicitly REDEFINED/NOT_APPLICABLE under the V2.2 design decision, with rationale; this classification is not Owner acceptance of a residual risk.
- No document equates MA-T80 with reservation TTL.
- No document claims all eight original gaps are covered by T73..T80 without qualifying the MA-T46 redefinition.
- No RESERVED authorization state or release/re-reserve transition is reintroduced accidentally.

### R-03 — Bind final pre-submit readback to the exact base SHA

Finding: DeepSeek F-03.  
Priority: P0.

The authorization binds the observed base SHA, but the described final pre-submit readback does not explicitly require a fresh base-SHA equality check after CONSUME and before the GitHub request.

Required work:

1. Add exact repository identity, PR state, head SHA, base SHA, target branch, policy version, hold state, generation/fencing state, and cancellation state to the final readback.
2. Compare the freshly observed base SHA byte-for-byte with the base SHA bound into the consumed authorization.
3. On mismatch, send no GitHub merge request; preserve the consumed authorization as consumed/quarantined and require explicit recovery/new authorization rather than replay.
4. Define the expected-head/precondition behavior separately. Do not imply GitHub provides an atomic base-SHA precondition unless the exact API contract proves it.

New test proposal: MA-T81 — base changes after CONSUME but before GitHub submission. Expected result: no merge request; durable mismatch evidence; consumed authorization is not replayed.

Acceptance:

- Contract, concurrency/recovery, ledger protocol, integration design, and test matrix use the same final-readback field set.
- MA-T81 deterministically proves base A -> CONSUME -> base B -> no GitHub request.
- A source review confirms no path reaches the GitHub merge API after a base mismatch.

### R-04 — Make MA-T48 honest and testable

Finding: DeepSeek F-04.  
Priority: P0.

MA-T48 currently expects detection that two verifier identities share a compromised credential/key-custody root, but no observable detection mechanism is specified.

Required work:

1. Unless a concrete independence-attestation and custody-verification mechanism is specified, classify MA-T48 as NON_EXECUTABLE / RESIDUAL rather than an executable pass/fail test.
2. Do not claim the system can infer shared custody roots from two different verifier identities alone.
3. If an executable test is later proposed, specify the trusted attestation issuer, signed evidence format, key/custody-root identifier, freshness/revocation semantics, failure behavior, and how the test fixture creates and observes a shared root.
4. Keep verifier independence UNKNOWN until the relevant evidence is independently verified.

Acceptance:

- The test matrix does not count MA-T48 as executable unless its mechanism and deterministic fixture are specified.
- No expected result claims detection without an observable input.
- The LAB plan's executable/residual counts are recalculated accordingly.

### R-05 — Correct V2.2 MA-T15 terminology

Finding: DeepSeek F-05.  
Priority: P1.

The V2.2 matrix MA-T15 currently says “Exactly one reservation,” conflicting with the explicit absence of a RESERVED authorization state.

Required work:

- Change the V2.2 MA-T15 expected result to one durable idempotent/CONSUMED outcome, as appropriate to the exact test's preconditions.
- Explicitly state that no RESERVED authorization state is created.
- Use “gate lease” only for the separate stream-serialization primitive.

Acceptance:

- V2.2 MA-T15 does not imply authorization reservation.
- Contract, state machine, ledger, concurrency document, and matrix use consistent terminology.

Identifier warning: “V2.1 MA-T15” in the 50-row crosswalk and “V2.2 matrix MA-T15” are different identifiers in different namespaces. Remediation must always qualify which namespace is meant.

### R-06 — Correct the C-01 disposition claim

Finding: DeepSeek F-06.  
Priority: P1.

The contract says V2.2 “resolves” C-01, while the self-review and acceptance criteria say app identity/app-specific enforcement remains UNKNOWN pending authoritative verification.

Required work:

- Replace “resolves C-01” with wording such as “addresses C-01 at design level by recording app identity/enforcement as UNKNOWN pending independent verification.”
- Do not mark C-01 technically resolved or closed on the strength of documentation alone.

Acceptance:

- No document claims C-01 is resolved/closed while app identity and app-specific enforcement remain UNKNOWN.
- One authoritative resolution matrix records the disposition and evidence required.

### R-07 — Establish one authoritative C/SR resolution matrix

Finding: DeepSeek F-08.  
Priority: P1.

Required work:

1. Create one authoritative matrix covering C-01..C-07 and SR-01..SR-18.
2. For every item record: source finding, current status, V2.2 rule/document mapping, evidence class, remaining dependency, and objective closure criterion.
3. Use controlled statuses, at minimum: ADDRESSED_DESIGN_ONLY, UNKNOWN_PENDING_EVIDENCE, OPEN, RESIDUAL_NOT_ACCEPTED, RESIDUAL_ACCEPTED_BY_OWNER, and VERIFIED_CLOSED.
4. Reserve VERIFIED_CLOSED for independently supported evidence and the required decision record. A design mapping alone cannot earn that status.
5. Make the contract, self-review, changelog, and acceptance criteria reference the same matrix instead of maintaining competing resolution summaries.

Acceptance:

- Every C/SR item appears exactly once in the authoritative matrix.
- Cross-document references agree with the matrix.
- C02 and SC_07 remain OPEN_CRITICAL until their separate evidence and decision records exist.
- The Owner's scoped independent-human-review waiver is not represented as closure of technical or governance gates.

### R-08 — Clarify ledger sequence and anchor semantics

Finding: DeepSeek F-09.  
Priority: P1.

Required work:

- Define the pre-CONSUME anchored tip as sequence N and digest D.
- Append CONSUME as a new event at sequence N+1, with its own event digest and the appropriate prior-tip linkage.
- Define the post-CONSUME anchor as covering the exact tip at N+1 (and any later cancellation/audit events included in that snapshot).
- Do not describe the new CONSUME event as having the same sequence as the pre-CONSUME tip.
- Specify the locking, fencing, and exact-tip comparison at each publish/verify/commit boundary.

Acceptance:

- All ledger/anchor documents use the same N -> N+1 sequence model.
- A deterministic test/spec vector demonstrates pre-anchor N, CONSUME N+1, post-anchor N+1.
- No text suggests that the CONSUME event and the prior anchored tip share one sequence number.

### R-09 — Correct LAB execution scope and counts

Finding: DeepSeek F-10.  
Priority: P1.

Required work:

- Replace any statement that all MA-T01..MA-T80 are executable with an exact statement separating IDs from executable cases.
- MA-T66 remains a documented external-boundary residual, not an executable test.
- MA-T48 is also residual/non-executable unless R-04 defines and validates a deterministic attestation mechanism.
- Recalculate the executable/residual counts after the final matrix IDs are fixed. In the current candidate, MA-T48 is NON_EXECUTABLE/RESIDUAL, MA-T66 and MA-T83 are residual-only, and MA-T81/MA-T82 are defined executable design cases: 80 executable, 1 non-executable, 2 residual. All remain NOT_TESTED; regenerate these counts if the matrix changes.
- State clearly that no LAB authorization or execution is implied.

Acceptance:

- LAB plan counts are mechanically reconcilable to the matrix.
- Every executable case has a defined fixture and objective expected result.
- Every residual is excluded from executable/pass-rate denominators.
- No LAB execution occurs without separate explicit Owner authorization.

### R-10 — Make Queue-OFF / merge-group candidate behavior deterministic

Finding: DeepSeek F-11, with identifier correction.  
Priority: P1.

The adversarial report's reference to “MA-T35” is ambiguous across versions. In the V2.2 matrix, MA-T35 is the post-CONSUME evaluator-crash scenario. In the V2.1 crosswalk, V2.1 MA-T35 is the merge-queue candidate-SHA scenario and is currently mapped only partially to V2.2 MA-T07. Do not edit V2.2 MA-T35 to solve a queue-policy issue.

Required work:

1. State the current policy explicitly: Queue-OFF.
2. Under Queue-OFF, any merge-group/candidate SHA must be denied unless the exact candidate SHA is separately and explicitly authorized under a future, defined policy.
3. Keep any future Queue-ON/Option-C behavior outside the current acceptance claim.
4. Add a distinct V2.2 test ID (proposed MA-T82) for a merge-group candidate SHA under Queue-OFF, or document a justified alternative mapping if the final test matrix already has an equivalent case.
5. Update the V2.1 crosswalk MA-T35 row to point to the exact V2.2 case and accurately retain PARTIAL until the semantic coverage is complete.

Acceptance:

- Current Queue-OFF behavior has one deterministic expected result: DENY / no merge request for an un-authorized merge-group candidate SHA.
- V2.2 MA-T35 remains the post-CONSUME evaluator-crash case.
- V2.1 MA-T35 and V2.2 MA-T35 are never conflated.


### R-11 — Explicitly track and reconcile DeepSeek F-07 (C/SR status consistency)

Finding: DeepSeek F-07 — the disposition/status vocabulary for C-01..C-07 and SR-01..SR-18 was inconsistent or not traceable across the Contract, Self-Review, Changelog, Acceptance Criteria and resolution matrix.
Priority: P1. Status before this remediation: OPEN / not explicitly tracked in the remediation register.

Required work:

1. Record F-07 as a distinct source finding; do not silently treat the existence of the C/SR matrix as proof that all narrative summaries agree.
2. Make the C/SR resolution matrix the single authoritative status source and link it from the Contract, Self-Review, Changelog and Acceptance Criteria.
3. Reconcile every narrative status against the exact matrix row. Do not upgrade any item to VERIFIED_CLOSED or RESIDUAL_ACCEPTED_BY_OWNER without independent evidence and the required Owner decision record.
4. Preserve C02 and SC_07 as OPEN_CRITICAL governance gates; distinguish governance identifier C02 from contradiction C-02.

Acceptance:

- F-07 appears explicitly in this register and in the closure matrix.
- All four narrative documents point to the same authoritative C/SR matrix.
- No contradictory status is present at the pinned candidate SHA; all evidence limitations remain explicit.
- This is documentation consistency only, not independent verification or implementation evidence.

## 4. Added matrix IDs and status

- MA-T81: base SHA changes after CONSUME and before GitHub submission; must fail closed with no request.
- MA-T82: merge-group/candidate SHA presented while Queue-OFF; must be denied unless that exact candidate SHA has its own explicit authorization.

MA-T81 and MA-T82 are defined in the V2.2 detailed matrix and its test index as executable design cases. They remain DESIGN_ONLY and NOT_TESTED; inclusion in the matrix is not execution evidence or implementation acceptance.

## 5. Crosswalk disposition policy

The eight rows previously classified MISSING_CONFIRMED must be reconciled individually:

- V2.1 MA-T05 -> V2.2 MA-T73, subject to exact parser/SHA boundary equivalence.
- V2.1 MA-T13 -> V2.2 MA-T74, subject to exact closed-PR timing equivalence.
- V2.1 MA-T16 -> V2.2 MA-T75, subject to pagination completeness coverage.
- V2.1 MA-T17 -> V2.2 MA-T76, subject to malformed-header parser coverage.
- V2.1 MA-T33 -> V2.2 MA-T77, subject to stale-success provenance and ordering coverage.
- V2.1 MA-T40 -> V2.2 MA-T78, subject to authoritative-primary vs stale-replica read coverage.
- V2.1 MA-T44 -> V2.2 MA-T79, subject to conflicting-valid-descendant/equivocation coverage.
- V2.1 MA-T46 -> NOT equivalent to V2.2 MA-T80; disposition must be REDEFINED/NOT_APPLICABLE with the explicit removal of authorization reservation TTL.

Mappings above are candidates for review, not pre-approved equivalence claims. Each row must be checked against the exact final test text and fixtures.

## 6. Required documentation set

The remediation PR should be documentation-only and should update, as applicable:

1. V2.1-to-V2.2 crosswalk.
2. V2.2 test matrix (including proposed T81/T82 only after review).
3. V2.2 contract.
4. State machine.
5. Ledger and anchor protocol.
6. Concurrency and recovery.
7. Threat model.
8. GitHub integration design.
9. Acceptance criteria.
10. LAB plan.
11. Changelog.
12. Self-review / authoritative C/SR resolution matrix.

No implementation, SQL, migration, workflow, application configuration, runtime setting, secret, or infrastructure file is in scope.

## 7. Verification sequence

1. Confirm the remediation branch is based on the current Main SHA, not PR #933.
2. Review every proposed documentation diff.
3. Run only explicitly authorized documentation consistency checks if separately approved; automatic PR CI is incidental repository automation and is not LAB.
4. Ask DeepSeek to adversarially review the complete remediation candidate at one pinned SHA.
5. Independently fetch the exact candidate files and compare every DeepSeek claim to GitHub source.
6. Re-read PR metadata, aggregate status, required checks, and relevant governance evidence.
7. Make a separate Owner decision on readiness. Merge authorization must be a distinct, exact-SHA decision and is not implied by this plan.

## 8. Non-authorization and standing holds

This plan does not authorize:

- Merge of PR #933 or any remediation PR.
- Marking PR #933 ready for review.
- LAB, manual test dispatch, test reruns, or paid tests.
- Deployment, migration, production operation, or infrastructure changes.
- Branch protection, ruleset, GitHub App, Render, database, secret, or workflow changes.
- Closure of C02 or SC_07.
- Acceptance of residual risk.

Standing state remains:

- LIVE_RELEASE_HOLD = PRESERVED
- FINANCIAL_OPERATIONAL_HOLD = PRESERVED
- ARCHITECTURE_FREEZE = HOLD
- RELEASE_GATE = NO_GO
- LAB_AUTHORIZATION = NOT_GRANTED
- MERGE_AUTHORIZATION = NOT_QUALIFIED
- MERGE_GO = NO
- DEPLOY_GO = NO
- MIGRATION_GO = NO

## 9. Review record

This plan was prepared from the supplied adversarial report and direct GitHub source reads at the pinned PR #933 SHA, with the remediation branch based on Main commit `dc02ac2e053389e4508ab6a0df149e022651af78`. It is not an independent implementation audit. All statuses remain design/planning statuses until verified against subsequent exact-SHA source and evidence.


## 10. Documentation remediation record — candidate PR

**Implementation class:** documentation-only candidate; not implementation, test evidence, qualification, or authorization.  
**Source baseline:** PR #933 head `0451faf99de48174ff203a630c99b89cbd80d3ff`.  
**Branch base:** Main `dc02ac2e053389e4508ab6a0df149e022651af78`.  
**Status vocabulary:** `DOCUMENTED_IN_CANDIDATE`; all items remain `NOT_TESTED` and `NOT_VERIFIED`.

| Remediation | Candidate documentation disposition | Verification boundary |
|---|---|---|
| R-01 | Updated 50-row crosswalk: 32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED. | Semantic design mapping only; original V2.1 provenance remains UNKNOWN. |
| R-02 | V2.1 MA-T46 marked REDEFINED; MA-T80 explicitly remains a stream-gate lease/fencing case. | No authorization RESERVED state or reservation TTL is reintroduced. |
| R-03 | MA-T81 specifies pre-readback base mismatch/no-submit; MA-T83 and RR-14 record post-readback race. | Official GitHub API docs expose sha as PR-head precondition only; no atomic base-SHA precondition is documented. |
| R-04 | V2.2 MA-T48 marked NON_EXECUTABLE/RESIDUAL pending observable attestation/custody-root mechanism. | No detection capability is claimed without observable evidence. |
| R-05 | V2.2 MA-T15 now specifies one durable idempotent outcome; no reservation terminology. | V2.1 and V2.2 MA-T15 namespaces remain distinct. |
| R-06 | Contract says C-01 is addressed at design level but UNKNOWN_PENDING_EVIDENCE. | App identity/enforcement not independently verified. |
| R-07 | Added authoritative C-01..C-07 / SR-01..SR-18 resolution matrix. | No VERIFIED_CLOSED or RESIDUAL_ACCEPTED_BY_OWNER status is asserted. |
| R-11 / F-07 | Explicitly tracked the cross-document C/SR status-consistency finding; narrative documents link to the authoritative matrix. | Documentation consistency only; independent evidence and gate closure remain outstanding. |
| R-08 | Ledger explicitly specifies pre-anchor N, CONSUME N+1, post-anchor N+1. | Design semantics only; no implementation/test evidence. |
| R-09 | LAB plan reconciles 80 executable design cases, 1 non-executable case (T48), and 2 residuals (T66/T83). | All remain NOT_TESTED; separate LAB authorization still NOT_GRANTED. |
| R-10 | MA-T82 specifies Queue-OFF/candidate-SHA policy; crosswalk V2.1 row 35 updated. | Actual GitHub event-path/runtime behavior remains unverified; V2.2 MA-T35 unchanged. |

### New-finding dispositions

- NF-01/NF-08: Acceptance Criteria no longer claims T73..T80 cover all eight gaps or that T80 covers T46.
- NF-02/NF-07: Matrix and LAB Plan exclude T48 from executable counts; T66/T83 remain residual.
- NF-03: V2.2 MA-T15 terminology corrected.
- NF-04: C-01 resolution overstatement removed.
- NF-05: Ledger N → N+1 sequence semantics made explicit.
- NF-06/NF-10: GitHub's documented head-only sha precondition is distinguished from the base-SHA residual; no atomic base guard is claimed.
- NF-09: `RESIDUAL_ACCEPTED_BY_OWNER` requires a separate Owner decision record; none is inferred or created by this PR.

This record reports only that the documentation changes are included in the candidate branch. It does not claim independent review of the candidate SHA, successful tests, qualification, or closure of any gate.
