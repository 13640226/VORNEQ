# FINANCIAL-INTELLIGENCE-00A-R1-VALIDATE

Parent 8d3311c3cb6aef700c92de052891e5bbb557840f: CI, Security, Backup,
Quality PASS; PostgreSQL 18.7 log 3815 tests, 24 skipped, no failure/error.
New candidate tests NOT_RUN until exact-head GitHub logs.

One synthetic EUR/USD H1 reference fixture, at most one long round trip of
100 EUR, strict later-open fill, explicit horizon liquidation, USD account,
round-trip scalar cost, no leverage. This is intentionally not an external
backtest engine, market forecast or strategy profitability experiment.
SMA regime is a deterministic contract test, not a recommendation.

Strategy receives only an availability-bounded tuple. Code identity binds
the checked-in strategy source bytes; it is not an authenticated loader
or protection against a hostile process. Provenance regenerates the
synthetic dataset. Independent algorithm uses Fraction and index scheduling
to check exact timings, prices and cents, without importing fixture logic.
Fixed subprocess reconstructs inputs from canonical bounded request and
replays digest. Independence is algorithm/process-level on the same hosted
runner, not administrative/physical independence. Results are source and
spec bound; execution evidence includes metadata and source inventory.
Rehashed false evidence rejected by recomputation; no signing, external
anchor, append-only durable store, or anti-replay claim. Failed results
are represented, not silently promoted; persistence is deferred.

Engineering FIXTURE_PASS requires all five defined engineering checks.
Statistical and general data-leakage qualification NOT_TESTED. No claim
of arbitrary strategy isolation, live market simulation, statistical
significance, full execution costs, external engine license qualification,
or operational suitability. Existing CI unchanged. No AI, broker, paid
provider, real market data, real capital, live migration, deploy or merge.
LIVE_RELEASE_HOLD=PRESERVED.
