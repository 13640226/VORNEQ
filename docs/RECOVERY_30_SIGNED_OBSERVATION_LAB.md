# RECOVERY-30 / 28F-C2 — signed committed COPY observation LAB

Parent of synchronization: 5fc433b5864e41f82b0f5cfb79d21a12e21c0545.
Parent exact-head CI 49140589984: all 11 active jobs and four workflows
passed. PG18.7 (180007) Python 3.12 job 151164348236: 3995 tests,
3971 non-skipped successes, 24 skips, no failures or errors; two separate
tests excluded. C1 is a disposable signed-admission test bridge, not
operational qualification.

This candidate uses the existing B2 observer login to read committed
admission receipt and current financial snapshot in one SQL statement.
A distinct generated fixture key signs the observation with a dedicated
domain, database pair, exact admission/body/receipt/state digests,
challenge and bounded 30-second validity. The verifier pins the public
key and rechecks committed state via the observer login. Two native test
methods cover no observation before commit, exact observation after
commit, wrong key, wrong challenge, tamper, expiry and changed state.
The original B2 ACK semantic checks remain unchanged.

Limits: signer/verifier and all fixture roles share the test process and
same PostgreSQL cluster; no independent operational trust domain, durable
challenge consumption, malicious issuer resistance, cryptographic SQL
verification, atomic cross-database witness/ACK binding, rollback witness,
or ambiguous-commit reconciliation. Existing ACK can still be issued
through the trusted B2 role without signed observation. No new runtime
adapter, provider calls, migration or workflow changes. No PASS claimed
until fresh exact-head CI. All prior limitations remain.

MERGE_QUALIFICATION=HOLD
OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
