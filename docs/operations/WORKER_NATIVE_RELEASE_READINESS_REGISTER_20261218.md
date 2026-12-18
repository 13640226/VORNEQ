# Worker native evidence and release readiness register

Date: 2026-12-18 (Europe/Berlin)
Repository: 13640226/VORNEQ
Observed main: 605171c9d836a5c5bd38308c53f6df953e6aa83a

## Scope and disposition

This register consolidates historical, independently downloaded and checked LAB evidence.
It does not transfer a prior run to a different candidate, certify production behavior,
or authorize an operation. Positive baseline, logical recovery, and positive R3B schema
checks are not complete independent R3-D-R2 qualification.
LIVE_RELEASE_HOLD = PRESERVED.
FINANCIAL_OPERATIONAL_HOLD = PRESERVED as policy; effective complete runtime/financial readback is not established by this register.

## Exact evidence

| Scope | PR | Candidate SHA | Merge SHA | CI run | Artifact ID | SHA-256 archive | Result |
|---|---:|---|---|---:|---:|---|---|
| Baseline | 877 | 41e23ab0a96e66ec8d48bd07f8cda5ab04d34073 | 80464f521ed6d7cdf5389e07bc7044bb34d02955 | 50199783573 | 17181884770 | 5068eaf3996e4fbeddfda997d55bab7eabf9e1f5f80b8397dd3917d8ac388737 | 6/6 PASS |
| Synthetic recovery | 878 | 338a92acf39165f45d08456bfe68e127f9f8ce8f | a02f82fa9408a9c2dc1d448b69a89c9b499e7f82 | 50206238988 | 17186816638 | 8c114a8cfa3fe08e9bc60916bd3a92b3a8a4ee6144d699c1857cb6ce2849ba65 | 6/6 PASS |
| Positive R3B schema | 879 | 26a0a64927cc9e26029acff968d6510f113ed44e | 605171c9d836a5c5bd38308c53f6df953e6aa83a | 50210919538 | 17188452393 | 24143f3b29aa9630c1cee6a69132b723f2d5b577c51e54f5d8a8b0d7ead6ba4a | 7/7 PASS |

For each archive the downloaded bytes matched the reported GitHub SHA-256, the
internal manifest hash matched, complete was true, failures were zero, and candidate
and checkout comparison had zero changed paths. Artifacts have finite retention;
the table preserves provenance rather than claiming permanent archive availability.
The executed Git checkout trees were respectively:
- Baseline: 6ee2e7dffa76626a01164d796c565858e30176c1.
- Recovery: eb79c3c5ffd7635525878f4ea65322d29903094c.
- Schema: c16329a35589483d5ffebfbc9034de3dcbf16dfc.
Schema readback observed 10 base tables and 120 constraints in the disposable LAB.

## Individual identities (historical run-bound evidence)

| Run | Identity | Result |
|---:|---|---|
| 50199783573 | LAB-CHECKOUT-IDENTITY | PASS |
| 50199783573 | LAB-PG-CONNECTIVITY | PASS |
| 50199783573 | LAB-PG-VERSION | PASS |
| 50199783573 | LAB-PG-FSYNC | PASS |
| 50199783573 | LAB-PG-SYNCHRONOUS-COMMIT | PASS |
| 50199783573 | LAB-PG-IDENTITY | PASS |
| 50206238988 | LAB-RECOVERY-CHECKOUT | PASS |
| 50206238988 | LAB-RECOVERY-DATABASE-IDENTITY | PASS |
| 50206238988 | LAB-RECOVERY-PG18-DURABILITY | PASS |
| 50206238988 | LAB-RECOVERY-COMMITTED-ROW | PASS |
| 50206238988 | LAB-RECOVERY-ROLLBACK | PASS |
| 50206238988 | LAB-RECOVERY-RESTORE-READBACK | PASS |
| 50210919538 | LAB-SCHEMA-CHECKOUT | PASS |
| 50210919538 | LAB-SCHEMA-ENVIRONMENT | PASS |
| 50210919538 | LAB-SCHEMA-SOURCE-IDENTITY | PASS |
| 50210919538 | LAB-SCHEMA-PROTOTYPE-SETUP | PASS |
| 50210919538 | LAB-SCHEMA-R3B-SETUP | PASS |
| 50210919538 | LAB-SCHEMA-R3B-COMPLETION | PASS |
| 50210919538 | LAB-SCHEMA-CATALOG-READBACK | PASS |

Workflow source lives in:
- .github/workflows/worker-native-baseline-evidence.yml
- .github/workflows/worker-native-recovery-evidence.yml
- .github/workflows/worker-native-schema-readback.yml

## Independent R3-D-R2 obligations

The authoritative qualification register remains docs/audits/r3e-a-v2/R3E_QUALIFICATION_REGISTER_V2.md.
The above runs supply supporting baseline and recovery evidence, not the complete
control-level execution required there. Keep every independently unverified obligation open.

| Obligation | Disposition |
|---|---|
| D2-01 Exact parent SHA/tree | PARTIAL: exact identities for the three scoped runs; full D2 identity not closed |
| D2-02 Aged-XID reconciliation | NOT INDEPENDENTLY VERIFIED |
| D2-03 Durable operation identity | NOT INDEPENDENTLY VERIFIED |
| D2-04 Recovery generation | NOT INDEPENDENTLY VERIFIED |
| D2-05 Independent slots | NOT INDEPENDENTLY VERIFIED |
| D2-06 Financial consistency | NOT INDEPENDENTLY VERIFIED |
| D2-07 Revocation persistence | NOT INDEPENDENTLY VERIFIED |
| D2-08 Unknown commit | NOT INDEPENDENTLY VERIFIED |
| D2-09 Residual security controls | NOT INDEPENDENTLY VERIFIED |
| D2-10 Native regression | PARTIAL: baseline/recovery/schema only |
| D2-11 Full regression | Ordinary CI PASS on observed main; independent D2 closure not established |
| D2-12 SHA-bound evidence | PARTIAL: three scoped archives independently verified |
| D2-13 Recovery/barrier interaction | NOT INDEPENDENTLY VERIFIED |
| D2-14 Tenant continuity | NOT INDEPENDENTLY VERIFIED |

## Hosted release readiness (observations, not authorization)

Official Web deployments on observed main: staging run 50215790966; production run
50216336388. Both succeeded including exact SHA health and smoke checks; Render
reported both Web services live on observed main.
Dedicated staging Image Worker remained on 579856048e86c8fe462f3fccac185f8c83262309,
Auto Deploy off, and 25/25 sampled recent log entries reported RELEASE_HOLD.
Sampling is not full process inventory or evidence of financial/queue finality.

| Required release evidence | Status |
|---|---|
| Complete independently verified D2 control-level evidence | HOLD |
| Trusted inventory and safe quiescence of prior hosted Worker processes | NOT ESTABLISHED |
| Durable external restart/processing barrier and verified operational receipt custody | NOT ESTABLISHED |
| Effective operational and financial controls, queue isolation and no unresolved work | NOT ESTABLISHED |
| Official owner-only exact-candidate Worker deployment path and evidence | BLOCKED |
| Separate owner authorization for live cutover or paid work | NOT GRANTED |

The existing Worker Release Preflight is owner-only and read-only; it deliberately
has no live deployment authority. The operational path must remain fail-closed.
See docs/OPS02_FIX_C3_WORKER_DEPLOYMENT_GOVERNANCE.md and
docs/operations/IMAGE_WORKER_RELEASE_RECONCILIATION_01.md.

No changes to live resources, permissions, credentials, migrations, runtime flags,
financial authority, or provider requests are authorized by this document.
