# Chat recovery 03K-R3E — A+ scoped hosted qualification

Baseline: be144494565448b6e67744a443af0878f23a3d84. Scope: test-only and documentation. No runtime imports of the candidate fixtures; no production code, schema, CI workflow or release change. LIVE_RELEASE_HOLD = PRESERVED.

## Authority contract
The product ledger service remains the sole intended financial authority for this path. The historical 03J harness is qualification evidence for its own LAB tables, not a second product authority or proof of product crash recovery. Any public contract, SQL, transaction, accounting or durability change requires a risk-based requalification against the actual product path; historical assertions must be mapped to that path, not merely rerun against LAB tables. Changes to signature or financial semantics require the applicable complete regression and explicit review. Fixture-only ProviderBoundReservation safeguards remain intact.

## Integration point and scope
The test-only candidates combine durable AIMessage identity with the existing BudgetedProvider contract and real BudgetReservation and BudgetAccount writes. The six Django TransactionTestCase methods execute only on disposable PostgreSQL CI. SQLite skips these six native tests by design. The fixture identity guard is adapted to the existing CI database identity and the test runner marker. No import-time migration, process exit or test execution occurs. The provider is entirely synthetic; no SDK or external service is contacted. The wrapper is a test fixture, not a runtime change.

## Qualification limits
No claim of completed HTTP or Chat call-site integration, exact provider payload binding, independent signed receipts, durable dispatch authority, crash recovery across databases, restricted SQL role qualification, or production readiness. An identity persisted before reserve is not a financial authorization. No automatic replay is intended for ambiguous outcomes. Existing product tables and fixture-only ledger tables must remain distinct. The tests assert actual reservation and account state; aggregate database statistics alone cannot establish transaction identity. Full regression, dependency provenance, security checks and backup restore results must be evaluated for the exact candidate SHA.

## Release gate
A scoped PR does not grant merge or deployment. All required checks and a separate SHA-bound owner merge authorization must be verified before merge. No live migration, provider call, risk acceptance or feature activation is authorized.
