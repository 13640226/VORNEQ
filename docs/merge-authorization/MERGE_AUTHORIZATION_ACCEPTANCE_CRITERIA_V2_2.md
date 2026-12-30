# Merge Authorization V2.2 Acceptance Criteria

**Status: DESIGN ACCEPTANCE ONLY — NOT QUALIFIED**

## Design completeness

- [ ] C-01..C-07 each mapped to an unambiguous V2.2 rule.
- [ ] One authoritative C/SR resolution matrix (`MERGE_AUTHORIZATION_C_SR_RESOLUTION_MATRIX_V2_2.md`) records every C-01..C-07 and SR-01..SR-18 exactly once, with controlled status, evidence class, dependency and closure criterion; no residual is RESIDUAL_ACCEPTED_BY_OWNER without a separate Owner decision record.
- [ ] One sequence allocation algorithm specified.
- [ ] Sequence ordering, terminal states, generation uniqueness and monotonic fencing are consistent across documents.
- [ ] SERIALIZABLE isolation and whole-transaction retry are mandatory for idempotency and state-changing operations.
- [ ] Periodic checkpoint cadence is explicitly separate from freshness; every CONSUME requires an exact-tip pre-consume anchor, and a second verified post-consume anchor covering the CONSUME event before any GitHub merge API request, with gate/fencing validation at both boundaries.
- [ ] REVOKE/CONSUME linearization point is the durable CONSUMED commit; post-CONSUME cancellation limitations at the GitHub API boundary are explicit.
- [ ] Idempotency tuple, payload digest, same-payload replay and different-payload conflict behavior are exact and versioned.
- [ ] Anchor checkpoint, pre-CONSUME re-check and rollback recovery are specified.
- [ ] Key compromise recovery does not trust a compromised old key.
- [ ] Second verifier limitation under Owner compromise is explicit.
- [ ] App-specific enforcement is UNKNOWN until authoritative verification.
- [ ] Test matrix defines MA-T01..MA-T82; MA-T48 is NON_EXECUTABLE/RESIDUAL pending a specified observable attestation/custody-root mechanism; MA-T66 and MA-T83 are documented residuals; LAB plan exists and no claim of execution is made.
- [ ] Transcript-based 50-row V2.1→V2.2 crosswalk is present with totals 32 PRESERVED / 11 PARTIAL / 7 REDEFINED / 0 MISSING_CONFIRMED / 0 UNRESOLVED; MA-T46 is REDEFINED (not covered by MA-T80); original V2.1 repository provenance/adoption remains UNKNOWN.
- [ ] MA-T73..MA-T79 map the seven explicit parser/API/ledger/anchor gaps. MA-T80 is a separate gate-lease/fencing case and does not cover V2.1 MA-T46; no claim that T73..T80 cover all eight original gaps.
- [ ] MA-T55 is an isolation-policy negative test; MA-T56 is the SERIALIZABLE concurrency test; MA-T48 is excluded from executable counts until an observable attestation mechanism exists; MA-T66 and MA-T83 are residual documentation only; MA-T50 remains deterministic fail-closed.
- [ ] Contract and state machine consistently state there is no RESERVED authorization state or authorization-reservation TTL; CONSUMED is the atomic single-use claim; gate lease expiry is separate and fenced.
- [ ] Final pre-submit readback compares exact authorized base SHA; mismatch before request means no GitHub call and no replay (MA-T81).
- [ ] Post-readback base-SHA race is explicitly residual (MA-T83/RR-14); no atomic base-SHA precondition is claimed. GitHub REST merge sha is a PR-head precondition only.
- [ ] MA-T82 defines Queue-OFF/candidate-SHA handling without conflating V2.1 MA-T35 and V2.2 MA-T35.

## Repository/PR acceptance (separate from design qualification)

- [ ] Diff is documentation-only under `docs/merge-authorization/`.
- [ ] No code, SQL, migration, workflow, test implementation, config, Ruleset, Render or Secret changes.
- [ ] No tests manually dispatched by this documentation task; any automatic PR checks are explicitly disclosed and are not treated as LAB qualification.
- [ ] PR description states NOT_QUALIFIED and no implementation authorization.
- [ ] All 13 required checks are green on the exact candidate SHA when GitHub reports them; this PR author does not trigger or rerun them manually. A successful individual run or skipped job does not override a failing aggregate status context.
- [ ] Owner issues SHA-bound authorization for merge.
- [x] Scoped Owner decision waiving an independent human reviewer for this V2.2 proposal is recorded in [`V2_2_OWNER_DECISION_RECORD.md`](V2_2_OWNER_DECISION_RECORD.md) (OD-V22-IRW-2026-12-26); the record is a conversation-sourced decision transcription, not a cryptographic signature. This waiver does not waive evidence verification, mandatory controls, or separate governance gates.
- [ ] Current base/head/ruleset are re-read immediately before any later merge decision.

## Governance blockers

C02 and SC_07 remain OPEN_CRITICAL. The Owner's scoped waiver of an independent human reviewer does not close either gate or waive independent evidence verification. Their closure requires separate evidence and decision records. A documentation PR cannot close them. Failure of any criterion means do not merge this PR.

## Explicit non-authorization

This checklist does not authorize implementation, test execution, database migration, deployment, merge, or release. `LIVE_RELEASE_HOLD=PRESERVED`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `DEPLOY_GO=NO`; `MIGRATION_GO=NO`.
