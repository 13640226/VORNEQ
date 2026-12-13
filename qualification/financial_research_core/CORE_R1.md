# CORE-R1 — residual native contracts and adversarial qualification

Parent candidate 05169c678bbd5b5f4285bf0aaf46a5626cf21bd1 passed the existing
CI, Security Audit, Backup Restore and Quality workflows. This additive
candidate retains the original 40 tests. New results are NOT_RUN until
read back from exact candidate CI logs.

Adds a closed domain decoder (unknown/missing fields, canonical decimal
and timestamp roundtrip, dataset digest and sequence validation), explicit
synthetic provenance including regeneration check, restricted strategy
manifest and research specification, execution metadata, and contract-only
admission. Seven valid + eight malformed synthetic scenarios are represented
by raw fixture payloads; invalid records must never be accepted as domain
values. Provenance checks content and reproducible generation, not a trusted
external timestamp. SHA256 is not a signature. The expected strategy digest
is a caller-provided fixture input, not a verified executable registry.
No strategy execution is implemented. No financial intent, AI, broker, real
money or operational authorization exists.

FRCP-1 serialization adds traversal node and text budgets before JSON
materialization; this is bounded, not a general hostile-code sandbox.
Dataset scope remains EUR/USD H1 continuous synthetic hours. Decimal exact
input and half-even settlement remain; total cost is a reference scalar,
not a complete execution cost model.

Outstanding for VALIDATE or a follow-up: SimulatedTrade, PerformanceMetric,
BacktestResult, independent validity checks, full execution evidence and
research log, independent reference engine, real strategy code identity,
execution time semantics, isolation adversarial probes, statistical
qualification. External engines remain HOLD. No full CORE completion
claimed. LIVE_RELEASE_HOLD=PRESERVED.
