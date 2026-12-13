# RECOVERY-28F-A — historical authority reuse and containment

Baseline: main 39dcbf4e3b0b514b97476b69b72017331614732d; PR #820 parent
a591e7152740356dc27e40bafe8b2f7dbe203022. Native 28E-R1 exact-head CI 49082678109 SUCCESS:
PostgreSQL 18.7 (180007), Python 3.12, 3829 total, 3805 passed, 24
skipped, zero failures/errors; two supplemental concurrency tests passed.
All 11 active CI jobs and Security Audit 49082678102, Backup Restore
49082678099, Global Quality 49082678106 succeeded. Targeted Chat R3D/R3E
job was skipped by existing condition. No assertion that 28F passes yet.

## Historical evidence (local read-only audit, 2026-12-13)

All entries in the following historical local manifests were recalculated
against the actual files; this is integrity readback, not a rerun of historical
tests or independent physical trust-domain qualification.

| Archive | Verified entries | Manifest SHA-256 |
|---|---:|---|
| R4-FIX-04 | 61/61 | 870b5138477c64cd8aca1a1ce0fa0c8aa98a67db7f49eed9d145c33929faa1a2 |
| R4-FIX-07 | 108/108 | 9b09d01ba58d921dd21f42959393f04eb4978cbc865feae14283560c8e6f9d50 |
| R4-FIX-08 | 116/116 | 3a7e2f144fcd98811eb7a31d270b72daf1852d001bea439bf4495273d633e328 |
| R4-FIX-09 | 186/186 | 753cadcb3709e8cd0795f20487628fdc9a54231efd5681fa07fa2d1a099df18b |
| R4-FIX-10 | 209/209 | fd913d86f01f1a09c96b8c703d367eef5a289846c7c5b444cb91b6f7d38f7a5d |
| R4-FIX-11 | 197/197 | 7920bd6fd0e751af333ba92b6b518c86739bfa4c6f24b25d41efb22818888369 |
| R4-FIX-12 (initial FIN12-A) | 9/9 | 9f5a5628ffec3e9bc36a6f3d2df39562ffceecd822b3d3213b6479470fc2f6c3 |
| D23-R1 | 30/30 | f0af17b1788b732827587baebfb2812b6f2208681c0178743d1651ae24530d8a |

FIN7 durable witness/gateway; FIN8 independent synthetic authority and
state-bound recovery; FIN9 signed quiescent observations; FIN10 one-time
write admission with before-state CAS; FIN11 actual FIN7 LAB mutation
wrappers; FIN12-A post-commit WAIT_EVIDENCE barrier; D23 durable 3-of-4
quorum attempt fence are relevant reuse patterns. FIN11 source
admit_ledger11.sql, admission11.py and FIN12 boundary12.sql were read.
FIN11 SQL authenticates an issuer role and consumes admission in the same
transaction as protected mutation. Its signing/verifying service is Python;
SQL does not verify Ed25519. FIN12 likewise trusts a verified-ACK bridge,
and is standalone synthetic. D23 assumes pinned roster, durable honest
non-equivocation and at most one faulty witness; joint rollback and host
compromise remain outside guarantee. Do not copy fixture credentials, keys,
hardcoded ledger IDs, test-only SQL or privileged provisioning into runtime.

## Confirmed gaps and containment

F01/F02/F03 remain CRITICAL: the 28E restricted adapter checks unsigned
admission in Python while writers retain scoped direct DML and can reuse a
grant. FIN11/12 provide patterns but not a complete solution for this
transfer/rollback protocol. F05 cap and F06 effective ACL must be enforced
and tested inside the new authority, not just by cooperative adapters.
F07 partial call-site review: BudgetedProvider uses the existing normal
reserve/settle/release lifecycle; ChatJobs binds reservations atomically
only in local mode; service uses ORM writes. These are not evidence of
independent authority. Do not conflate ordinary shared financial operations
with cutover admission. Actual copy/rollback and guard installer default
DENY. Before this change config/settings.py nevertheless accepted
VORNEQ_AI_LEDGER_MODE=local in staging/production and could enable its
ledger via a flag. This change rejects that boot path, regardless of
VORNEQ_AI_LEDGER_ENABLED, and adds real import-path regression tests.
No existing shared-mode default or live environment value is changed.
F09 ADR-022 now distinguishes the historical algorithms and current
fail-closed contracts; prior text is preserved at the immutable parent.
F11 remains operational HOLD. This containment is not closure of F01–F03.

## Required next LAB

Reuse FIN11 state-bound issue/apply and FIN12 evidence barrier, adapting
them to exact actual transfer/rollback tables and separately scoped
source/destination operations. No writer table/column/sequence DML or
unguarded old function access; NOLOGIN owner, qualified objects, fixed
search_path, effective ACL checks. Admission must bind operation, intent,
attempt, phase, actual DB pair, caller, amount, complete before-state,
expiry and pinned authority. Each local mutation consumes its grant
atomically with journal/receipt. Separate read-only replay from mutation.
A new attempt after ambiguous commit is forbidden until independently
verified durable evidence resolves the previous attempt. Verify signed
grant and observation envelopes under pinned keys; if native verification
is unavailable, qualify a separately scoped verification bridge and
explicitly document its trust boundary, never label it native signature
verification. Independently authenticated post-commit receipt and
WAIT_EVIDENCE barrier precede any next mutation. Test concurrent grants,
stale snapshot, cap exhaustion, changed amount/history/identity, missing or
forged signatures, rollback, crash before/after each commit, lost ACK,
direct SQL/role escalation and expired/reused grants. Preserve full
historical test identities and CI matrix. No migration or paid service.

MERGE_QUALIFICATION=HOLD; OPERATIONAL_QUALIFICATION=HOLD;
LIVE_RELEASE_HOLD=PRESERVED.
