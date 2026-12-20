# M05 R4 — LAB work register
Status: PARTIAL; design and evidence index only, not qualification.
LIVE_RELEASE_HOLD = PRESERVED
FINANCIAL_OPERATIONAL_HOLD = PRESERVED
RELEASE_GATE = NO_GO

## Recorded baseline
- Historical LAB candidate: 33bc425c7bce6d93b51f8e504f5bf8141a0686a7
- Hosted run: https://github.com/13640226/VORNEQ/actions/runs/50558899150 (historical 11 scenarios; not P0 qualification).
- Bridge parameterization commit: f61ac24cf11a0717409ef0570f63db49dd951f68. Regression result pending verification.
- Canonical inventory: docs/operations/WORKER_R3A_INVENTORY.md and docs/operations/WORKER_R3D_R1_CRASH_RECOVERY_LAB.md.
- Historical evidence reconciliation: 462 line matches reported; 65 controls, 72 proposed relations, 15 asymmetric relations; zero fully qualified. Raw evidence remains private.

## Pending executable tests
- P0-A01: two distinct authorization IDs, comments, operations, XIDs and synthetic witnesses. Positive control for second authorization without barrier; actual SQL denial with unresolved first operation; generation, receipt and operation unchanged. Current R3D schema does not establish subsequent release and generation-two admission.
- P0-A02: no dispatch before intent; revocation before intent blocks; after intent stop and reconcile. No cross-system atomicity claim.
- P0-A03: stable operation ID; unknown commit fail closed; no new-ID retry; authoritative rollback evidence.
- P0-A04: restricted SQL functions, direct DML denial, malicious search_path test.
- Preserve eleven existing scenarios; target fifteen. Hosted PostgreSQL 18.7, synthetic only, isolated network, no production credentials.
- P0-05 through P0-10 and residual R3 controls remain unqualified.

## Evidence and governance
Private raw logs and manifests must not be published. Verify exact candidate SHA, test identities, job results, log hashes and private archive restoration. No merge, deploy, secret changes or financial activation authorized by this register.
