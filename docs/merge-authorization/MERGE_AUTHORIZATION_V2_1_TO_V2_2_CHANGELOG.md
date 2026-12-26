# V2.1 → V2.2 Design Changelog

**Status: proposed documentation revision**

## Contradictions corrected

- C-01: app-specific constraint is UNKNOWN pending authoritative integration identity/enforcement evidence.
- C-02: sequence allocation standardized on a locked sequence-registry row; UNIQUE event constraints remain.
- C-03: fencing token strictly increases and never resets.
- C-04: MERGED terminal; later revoke is audit-only.
- C-05: MERGE_FAILED terminal; retry requires new Owner authorization and generation.
- C-06: highest valid sequence_number determines state.
- C-07: SERIALIZABLE required for idempotency and state-changing concurrency.

## Gaps addressed

- SR-01: new authorization after failed merge.
- SR-02: external checkpoint anchors every 1,000 events.
- SR-03: app identity and enforcement verification protocol.
- SR-04: second verifier does not mitigate Owner compromise.
- SR-05: monotonic fencing.
- SR-06: SERIALIZABLE isolation and whole-transaction retry.
- SR-07: sequence-based state resolution plus serialization.
- SR-08: Owner-only quarantine recovery accepted.
- SR-09: anchor unavailable means authorization disabled.
- SR-10: MERGED terminal.
- SR-11: final base-SHA race documented as accepted residual.
- SR-12: compromised old key cannot authorize its replacement.
- SR-13: RFC 8785 test vectors required before implementation qualification.
- SR-14: Queue OFF re-authorization cost documented; Owner choice retained.
- SR-15: duplicate of SR-06/C-07, consolidated.
- SR-16: anchor re-check immediately before CONSUME.
- SR-17: one active authorization per target; atomic SUPERSEDED transition and generation increment.
- SR-18: rollback triggers Owner notification and quarantine of recent affected authorizations.

## Scope

New V2.2 design documents, self-review, changelog, residual risk register, acceptance criteria and test planning only. No implementation, migration, workflow, config, test execution, merge, deploy or release. No claim that V2.2 is qualified.
