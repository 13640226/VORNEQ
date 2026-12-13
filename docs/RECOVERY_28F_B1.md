# RECOVERY-28F-B1 — source-prepare admission LAB candidate

Parent PR #820 HEAD 7d5aec846f8537f723f4e0903eac1ef06c00b949;
main 39dcbf4e3b0b514b97476b69b72017331614732d.
Parent exact-head CI 49084223440 SUCCESS: 3833 tests, 3809 passed,
24 skipped, zero failures/errors on PG 18.7 (180007) / Python 3.12;
two supplemental concurrency tests passed. All 11 active jobs, Security
49084223430, Backup 49084223443 and Global Quality 49084223402 succeeded.
The pre-existing conditional Chat R3D/R3E job was skipped.

## Historical evidence and reuse

Previously verified 916 manifest entries (28F-A). Recalculated SHA-256
against the following additional archives on 2026-12-13:

| Archive | Verified entries | Manifest SHA-256 |
|---|---:|---|
| FIX12B | 160/160 | c0e07146663656570ff148932904b297594c4504b1b707a9f545e503b95a02a0 |
| FIX12C | 78/78 | dfb2fd5f9e5ec33383d7a4124e7b8a1f4ed1ec92ccff3b040574e5e0f9d75949 |
| FIX12C-R1 | 84/84 | 624d4a679af17f3f28f2a2e25d55eb66aa2e6db48335de6ee0dbdd0be9ead989 |
| FIX12C-R2 | 183/183 | 1c801392cdb952e07beacd3760d5b63050569a5a841ddc7e20741cb96f7091d9 |

505 additional manifest entries; 1421 total across archives, potentially
overlapping files. This is file integrity verification, not historical
test rerun or physical trust-domain qualification. Read FIN10 boundary10.sql,
FIN11 admit_ledger11.sql/admission11.py, FIN12 boundary12.sql, FIN12B/C
threat models, FIX12C-R2 patch12c_sql.py excerpts and R2_RECOVERY_NOTES.md;
D23-R1 history/threat model already reviewed in 28F-A. FIN12C freezes
unissued attempts and reconciles lost ACK by revalidating durable receipts,
not replaying financial mutations. SQL trusts scoped issuer/ACK roles;
native Ed25519 verification is not claimed.

## New candidate (tests not yet qualified)

First bounded slice only: actual source BudgetAccount, BudgetReservation,
ExternalUsageRecord and 28C source intent, with read-only checks of
ProductionImageUsage and provider inventory. Two actual disposable databases
are identity-checked by the existing TransferFixture. Source role isolation
is installed only inside the new TransactionTestCase and removed by cleanup.
NOLOGIN owner, distinct writer/issuer/observer/application logins, scoped
function EXECUTE, no direct writer DML or sequence use, fixed search_path
and qualified objects, exact role/session identity, snapshot CAS under
complete source-table locks, canonical UUID shape, finite expiry checked
after lock, integer cap with one frozen text-only account and no outstanding
or external usage, exact request and payload bound to pinned database pair.

One protected source-prepare grant binds intent/attempt/grant/nonce and
the nominated writer backend PID and PostgreSQL top-level xid. Issuance
commits on a separate issuer connection before apply. Source intent,
allocation marker, admission consumption and internal receipt are atomic
in the nominated writer transaction. The old 28C payload digest and
marker/intent readback are checked in the positive test. SQL compares
the payload's JSON semantics to actual source history and policy; the
issuer supplies canonical serialized bytes (canonicality itself is not
independently proven by SQL). A rollback preserves the separately committed
pending admission; a different transaction cannot apply it. No replacement
grant is available in this slice, even after a known rollback. The singleton
admission is deliberately terminal/fail-closed. No claim that savepoint
rollback prevents repeated invocation inside one uncommitted transaction.
No claim of resistance to hostile owner, superuser, post-apply session
durability changes, joint rollback or physical fault domain failure.

11 new native test methods: exact preparation/readback and committed replay,
direct DML/sequence/owner assumption denial, rollback/transaction replay,
stale before-state, cap, semantic payload tamper, eight concurrent issuers,
missing/mismatched attempt/nonce/request, expiry, effective ACL/function
separation, eight writers/one grant. SQLite skips this native class.

Three portable tests and runtime defense-in-depth: checked router alias
rejects local routing in non-development environments, including a stale
local alias; new reserve_with_config calls reject before DB access. Existing
shared paths, settlement/release/reconciliation implementation and
development fixture routing are retained. Environment labels alone do not
prove database identity or independent financial authority.

## Residual HOLD

Source-only test fixture, not runtime adapter integration. Destination
copy, source acknowledgement, rollback booking, independent fresh signed
grant, actual post-commit witness and WAIT_EVIDENCE recovery/abort remain
unqualified. The other existing 28E test adapter still has scoped direct
DML; F01/F02 not closed for the complete protocol. F03 remains critical:
issuer trusted, no new signature implementation, no algorithm changes or
pgcrypto.verify. Multi-account/overlapping cap, outstanding/UNCERTAIN,
image/provider/external usage and cross-cluster paths not qualified. No
operational migrations, new workflows, paid processing, deployments or
live configuration changes. Native tests and complete CI must complete
before any claim of B1 qualification.

MERGE_QUALIFICATION=HOLD
OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
