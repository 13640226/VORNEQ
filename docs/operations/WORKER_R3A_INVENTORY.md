# R3-A-R3 inventory and integration specification (partial evidence closure)

Baseline: 3f2b54922000994dfe317a72ac7630d9a42b8bce. PR #870 merged. Post-merge CI 49726860609 and Security Audit 49726860596 previously verified successful. Tree identity unavailable in connector commit response; do not infer it.

## Canonical reuse
Reuse scripts/worker_release_governance.py and worker_release_preflight.py, labs/worker_release_r2a prototype, existing AILedgerRouter and paid-provider controls. SQLite LabJournal remains LAB only. Reuse OPS02 external anchor and protected GitHub adapter contracts; see docs/OPS02_EXTERNAL_RELEASE_ANCHOR_LAB.md and docs/OPS02_GITHUB_PROTECTED_ANCHOR_ADAPTER_LAB.md. These are synthetic rehearsals, not independently provisioned trust domains. No new financial authority or anchor system.

## Prototype identity reconciliation
Source: labs/worker_release_r2a/test_pg18.py at baseline. Historical 65/65 PG18.7 checks, not 65 unique scenarios. Source groups:
- ENV: exact version and durability (2).
- A50,A49,A02,I1,N1,A03/A41: exclusive admission, replay, DB uniqueness (6).
- A53,A32,L1: transitions/fencing (3).
- A52,A64,A65,R1,R2,I2,A31,K1,A18,A34: revocation, release and stage gates (10).
- A19,A35,T1,T2,A05,A61: freshness, TTL, SHA and epoch (6).
- A14/A54-57: 3 roles x 7 prohibited statements (21).
- A43: ingest cannot admit, reader base denied, reader projection allowed (3).
- A15/A16,A17,A55,P07: mutation guards (4).
- T3,A42: shadowing and predecessor links (2).
- A51,A51a,A51b,A51c,N2: readback and operation identity (5).
- A36,A22/A40,A64: service isolation and restart (3).
Total 65 checks. This is a source inventory, not new execution.

## R3 gaps
Retain all prototype checks in integration. Add real governance provenance (forged/edited/wrong owner/comment/service/environment/SHA/digest), deterministic both revocation orders, bounded threads and lock observation, explicit UNKNOWN outcome, true lost commit acknowledgment and process death, database identity and external anchor restore replay, composite FK substitution, role escalation, complete canonical hash recomputation, lock timeout/deadlock, isolated network negative probes, default-off and typed financial separation. A34 random races do not guarantee both outcomes; A42 only verifies predecessor linkage; A51a simulates lost acknowledgment by readback after successful commit; A61 synthetic epoch is not actual backup restore. No coverage reduction by deduplication.

## Mandatory P0 corrections
1. No unresolved barrier takeover; only evidenced release permits new admission.
2. Revocation after consumption before intent blocks sending; after intent record stop and reconcile. Preserve GitHub revocation; no atomicity claim across GitHub/DB.
3. Stable operation ID; unknown commit fail closed, no new-ID retry; verified rollback only with authoritative evidence.
4. Restricted SECURITY DEFINER functions only; no direct ORM DML by runtime roles; safe search_path.
5. Versioned canonical full-field receipt hash and serialized chain append; verify all bindings.
6. Reuse OPS02 signed independent anchor contracts; actual independence and anti-rollback remain unqualified.
7. No FORCE_DROP or destructive rollback of evidence.
8. Typed deployment vs financial authority separation; reuse existing financial controls.
9. Deterministic lock ordering tests with bounded waits and thread error propagation.
10. Real isolated test network, no provider credentials, negative connectivity probes; grep is not proof.

## R3-B gate
Pending exact Git Tree readback, full canonical router/app inventory, and exact R3 scenario-to-prototype mapping review. No new schema or app selection until gate closure. No live trigger, production migration, paid calls, deploy or merge authorization. LIVE_RELEASE_HOLD = PRESERVED.
