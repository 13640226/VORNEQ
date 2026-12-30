# PR #943 — P0 owner identity and revocation boundary V1

Date: 2026-12-30. Candidate parent: `e4200e0bba7b849fe1443f2de087d4390feee125`. Observed main: `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`.

**Scope:** candidate code and mocked unit tests on PR #943 only. No main, workflow, ruleset, storage, deployment, migration, paid service, LAB or merge operation authorized. This is not a release qualification or risk acceptance.

## P0-02 — immutable owner identity (candidate implementation)

Repository API readback: repository ID 1353191076; owner login `13640226`; immutable owner user ID `199411505`. The two identifiers are distinct. The S-06 v1.1 document corrects this factual error on this candidate branch.

The shared decision function now requires exact integer account ID (not a string, bool, or float), matching configured login, explicit User type and OWNER association. Contradictory or incomplete owner-looking records deny the decision rather than silently ignoring them, including when a prior grant exists. A record with a malformed owner comment body denies. Clearly unrelated actors remain non-authoritative. The merge-group evaluator uses the same decision function. The login remains a consistency check; a rename requires separately verified configuration alignment and cannot change the pinned numeric ID. Ownership transfer requires a separate identity/provenance decision, not a configurable numeric override.

This intentionally trades availability for safety if owner metadata is incomplete or contradictory. It does not establish an independently qualified source of GitHub metadata, authenticate historical comments cryptographically, or make comments durable.

Mocked unit test run on the proposed file contents in a temporary directory, using a cleared environment, synthetic data and a Python socket guard for network calls: 98 tests passed under Python 3.13.5 and 3.12.16; 7 additional test functions cover identity mismatch, missing/invalid ID or type, malformed actor/body, inconsistent revocation metadata, rename consistency and merge-group rejection. These are local results on the candidate files, not a GitHub CI result or LAB qualification. The full CI must be read back on the resulting Head.

## P0-01 — H-01 and S-06 design conflict (not implemented)

Existing S-06 v1.1 SHA-wide marker applies to (repository ID, full Head SHA), across all PRs with that SHA. The candidate lifecycle addenda describe per-authorization tombstones. Do not equate the two or silently supersede either. The existing comment reauthorization test does not establish SHA-wide revocation semantics. No durable ledger, marker reader, event ingestion, storage or status trigger is added here.

Proposed reconciliation for separate review (not approved architecture): permanent SHA-level denial is an overriding deny layer; authorization-ID-specific revocation is a lower-level permanent tombstone for that ID; comment cancellation is a distinct event and cannot erase either durable record. A permanently revoked SHA cannot be revived by later grants; a new Head requires a new authorization. Define storage/provenance and trusted complete reads before implementation. Missing, stale, ambiguous, or contradictory persisted evidence denies, never authorizes. No alternate storage provider is selected.

Acceptance coverage must include: comment edit/delete, same-ID regrant, same-SHA new grant, cross-PR shared SHA, new SHA with old grant, duplicate/reordered/missing events, interrupted writes, stale reads, restore rollback and evidence reconciliation. Each requires explicit expected deny/allow outcomes and a scoped test authorization. GitHub status durability/retention, recorder identity, completeness and trigger assumptions remain unverified.

## P0-03 — M-03 / S-01 / S-03 (not implemented by this patch)

Current required context is `merge-authorization`; proposed `merge-authorization-evaluator` is absent from the live required contexts as of the preceding readback. A failed Job is not evidence that an earlier successful Commit Status has become unusable. Define bounded freshness, invalidation of prior SUCCESS, API/POST failure behavior and event loss before a separate ruleset migration or freshness architecture decision. No required check is removed or bypassed.

## Remaining work

- H-01: OPEN.
- S-06: OPEN / DESIGN_CONFLICT / NOT_IMPLEMENTED.
- M-03: OPEN / NOT_QUALIFIED; S-01 and S-03 remain unqualified.
- S-04: existing candidate changes only; IMPLEMENTED_NOT_VERIFIED.
- N-OWNER-ID: CANDIDATE_IMPLEMENTED / MOCKED_TESTED / NOT_OPERATIONALLY_VERIFIED.
- Bootstrap: DESIGN_ONLY / operational proof absent.
- S-05/RR-14: external Base-SHA race remains open. RR-15 remains open.
- PR #933 remains an open supersession candidate; PR #943 remains Draft. No merge.

LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; PHASE_1=FAIL; RELEASE_GATE=NO_GO; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DATABASE_GO=NO; MIGRATION_GO=NO; DEPLOY_GO=NO; LAB_AUTHORIZATION=NOT_GRANTED; C02=OPEN_CRITICAL; SC_07=OPEN_CRITICAL.
