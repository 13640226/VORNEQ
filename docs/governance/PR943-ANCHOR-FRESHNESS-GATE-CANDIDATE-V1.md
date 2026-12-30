# PR #943 — Independent Anchor / Freshness Gate candidate V1

Date: 2026-12-30. Parent `31d66cef389664092c9f4181adc6e491b04d83cf`.
Observed main `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`.

**CANDIDATE / OFFLINE CONTRACT AND CRYPTOGRAPHIC VERIFICATION / NOT OPERATIONALLY QUALIFIED.**
No Merge, main change, Ruleset change, live signer or key enrollment, storage provisioning, paid service, database/migration, LAB, credential access, status creation, deployment, or release. No change to the trusted evaluator workflow or live required-check mapping. This patch adds executable candidate orchestration, real Ed25519 verification, synthetic tests and one explicit CI regression label. It does not activate the new gate.

## 1. Parent CI final readback

Exact parent query: CI 52670599662 SUCCESS (12 successful jobs; Chat Recovery R3D/R3E SKIPPED), Security Audit 52670599625 SUCCESS, Global Quality Verification 52670599687 SUCCESS, Backup Restore Rehearsal 52670599595 SUCCESS, Worker R3D2 52670599639 SKIPPED, Merge Authorization 52670596613 SUCCESS. Combined `merge-authorization=failure`; the workflow executes the trusted evaluator from main rather than the candidate. Raw logs: job 163000762076 (3.11) reports 4507 Django tests OK with 424 skipped, 161 explicit governance tests and governance regression PASS. Job 163000761878 (PostgreSQL 18 / 3.12) reports 4522 Django tests OK with 29 skipped and 161 explicit governance tests PASS. Security dependencies job 163000773715 reports no known vulnerabilities in Python and Worker with one ignored CVE-2026-137940 each, exception active through 2027-01-31; File Intake reports no known vulnerabilities. No risk closure is inferred.

## 2. Source alignment and scope

Read main V2.2 ledger/anchor, concurrency, cryptographic protocol, acceptance, state machine, contract and integration documents. In particular:
- Ledger and Anchor V2.2 blob `77a2ef37277561165de2537ab44a36715905f501` requires one stream per immutable Authorization ID, exact-tip independent anchor, fence, and pre/post-CONSUME receipts.
- Concurrency and Recovery V2.2 blob `0b8a66c9696fdbe8088bf24e24f6b35d92ca09ea` specifies SERIALIZABLE transactions, per-stream fencing, idempotency, external-boundary residual.
- Cryptographic Protocol V2.2 blob `28a2ede008649526c2b046eef53fb9e4ce19b5b8` specifies Ed25519, domain separation, JCS and key lifecycle.
- Existing Worker anchor laboratory scripts demonstrate separate signed witness and CAS contracts; they are worker-specific and are not activated or repurposed as an operational MAE store.

The earlier ledger model supports a repository-level reference history. The new adapter **only accepts one exact scoped authorization per stream** and rejects other authorization scopes in that stream. Generation/fencing/policy are fixed for the candidate stream and bound in every receipt. A new generation/fencing transition, global ID uniqueness registry, one-active-generation invariant, source control stream, complete V2.2 AUTHORIZE/CONSUME/outcome state machine and full JCS interoperability are not implemented. Do not mix the legacy global reference with the normative V2.2 per-stream store.

## 3. Interfaces and trust boundary

`scripts/merge_authorization_anchor_gate.py`:

- `LedgerStore.read(key)` and `compare_and_swap(expected, proposed)`: future independently enforced durable SERIALIZABLE transaction, exact per-stream row/gate, generation/fence, immutable append and source watermark. Return True only after commit; no silent repair. The current module includes **no real DB/store implementation**.
- `AnchorTransport.latest(key, nonce)` and `publish(expected_checkpoint, proposed_checkpoint, nonce)`: independent service must obtain its current exact checkpoint, enforce atomic monotone predecessor CAS, issue signed challenge-bound receipt from its own state (never just sign caller assertions). No real endpoint, credential, service or key is selected.
- `FreshnessTransport.latest(attempt, nonce)`: second independently controlled observer must obtain live PR identity, current Head/Base, current generation/fence, policy, actual evaluator SHA, current Run ID/Attempt, current ordered intake watermark/pending events, revocation and HOLD state. It must not merely echo request fields. No live event collector or observer implementation exists in this package.
- `Policy`: separately enrolled public-key fingerprints (raw Ed25519 keys SHA-256), distinct authority IDs and different keys, explicit finite age/deadline. No default live TTL; a one-day structural upper bound is not an approved policy. Test values 600 ms/500 ms only. No signing key is stored in the production candidate. Independent and trusted time must be established before use; injected Clock is not itself proof.
- `sha_revocation_clear(head_sha)`: trusted caller must invoke the S-06 complete exact-SHA read layer, with only explicit True on confirmed absence; any marker, uncertainty or failure denies. No status/write path, no comment fallback.

## 4. Protocol

Each exact-tip checkpoint commits immutable scope, stream ID, generation, fencing token, policy, terminal sequence, prior tip digest, exact event watermark and predecessor checkpoint ID. The checkpoint ID is SHA-256 of a domain-separated deterministic closed ASCII schema. Full-chain ancestry is reconstructed from genesis for each checkpoint (prototype maximum 10,000 lifecycle events, fail closed beyond it; no shortcut or partial checkpoint qualification). All integer fields are bounded safe integers and no floats, duplicate keys, additional fields or noncanonical JSON are accepted. Restricted canonical profile is not a general RFC 8785 library or the normative owner authorization signature format.

Every signed envelope is verified with the pinned raw Ed25519 key against domain-separated exact bytes. Anchor READ and PUBLISH operation receipts are distinct. Evidence binds a fresh 256-bit verifier challenge, authority identity, exact checkpoint, issue and expiry times. Freshness receipt additionally binds exact attempt, main branch, OPEN, non-Draft, no pending events, clear revocation and clear operational hold. These fields must be independently observed by the provider. Different key pins, operation, domain, nonce, fields, checkpoint, sequence, watermark, generation, fence, policy, run/attempt, SHA or temporal evidence deny. Monotonic and wall-clock readbacks detect measured deadline expiry and rollback. Calls must also have transport-owned timeouts; the synchronous reference cannot interrupt a provider that never returns.

### Append and anchor

Verify intake boundary, complete snapshot and an independent fresh READ receipt for its exact tip. Plan append against that tip with immutable command and event ID; exact replay is confirmed without another write. Require atomic ledger CAS of expected snapshot and exact readback. Publish proposed tip by independent anchor predecessor CAS; authenticate exact PUBLISH receipt; re-read ledger and separately challenge anchor READ for exact new tip; return evidence only on match. If ledger CAS succeeded but anchor publish/readback failed, the unmatched state is **not acknowledged**; subsequent append/evaluate deny while mismatch persists. No automatic rollback or repair, no blind replay. A lost response after both matching writes can be reconciled by current exact readback and idempotent retry; concurrent conflicting append plans cannot both commit at the same predecessor if CAS contracts hold.

### Freshness gate

`evaluate_reference` performs two complete independently challenged rounds of exact scoped ledger, anchor, independent freshness evidence and SHA-revocation check; requires ACTIVE exact Authorization ID, unchanged snapshot and current receipts at decision. A failure, unavailable source, pending event, HOLD, Draft, key mismatch, old receipt, stale attempt, state/tip/watermark drift, clock failure or SHA-revocation uncertainty returns a negative GateResult. Only possible positive code is `REFERENCE_ELIGIBLE_ONLY`, not ALLOW, not a SUCCESS status, not owner authorization or a GitHub enforcement claim. Existing live evaluator remains legacy and this reference has no caller in a workflow.

## 5. Synthetic evidence

184 distinct focused tests pass on Python 3.12.16 and 3.13.5, 36 newly added tests. Local cryptography versions 50.0.0 and 43.0.0; repository CI already pins cryptography 50.0.1 (no new dependency or lock change). Actual Ed25519 sign/verify using ephemeral in-memory fixture keys; no production key enrollment, network, process launch, live data or DB. Cleared environment and Python audit hook block socket/subprocess operations. The fixture store uses a lock and memory CAS; the fixture anchor stores a separate checkpoint and signs from it; freshness fixture maintains a separate snapshot/attempt. They simulate boundaries and do not prove physical independence. A concurrent two-append synthetic race permits one CAS, tests cover malformed/time/crypto/replay/scope/operation/rollback/pending/hold/late-change cases and crash after ledger CAS, lost anchor response, exact post-write proof. The explicit governance test invocation in `scripts/ci_offline_tests.sh` now includes the new test module. Existing workflow YAML and Ruleset unchanged. New candidate CI must be verified on its own Head.

## 6. Required further qualification (not performed)

| Boundary | Required evidence before operational use |
|---|---|
| Source intake | Authenticated durable owner command/source event, completeness and monotonic ordered watermark; separate control stream for global/key events; no trusted boolean from user input. |
| Ledger | Approved actual PostgreSQL SERIALIZABLE design, immutable ACL, row-lock allocator, sequence/fence/lease, idempotency constraints, multi-generation exclusivity, atomic durable transaction and recovery; no DB authorization here. |
| Independent anchor | Owner-approved separate authority and protection, genesis/checkpoint enrollment, signed proof and pin custody, real CAS and nonrollback retention, independent observer; detect forks and quarantine. |
| Freshness observer | Independently observed current state and event delivery completeness, own protected key and authenticated trusted clock; explicitly approved bounded validity, deadlines, loss/rollback/key-recovery behavior. |
| V2.2 consume | pre/post exact-tip receipts around NEW CONSUME N+1, serialized gate lease/fence, cancellation and final readback, no replay after consumption; NOT implemented by reference eligibility. |
| GitHub enforcement | Bind an independent freshness result to the mandatory exact-SHA gate; no old-success fallback; prove integration/required check semantics without weakening current gate. Requires separate owner approval; no Ruleset change. |

If both independent authorities, source and ledger are rolled back together or collude, this model cannot detect it. Key possession is not proof of truthful observation; clock trust, real CAS, storage ACL, source ordering and service independence remain external assumptions. Two complete reads are not atomic with external GitHub acceptance; RR-14/RR-15 remain open. No independent operational enforcement, M-03 closure or H-01/S-06 verified closure is claimed. No pre/post-CONSUME path exists. S-04 candidate provenance remains unverified at runtime. All HOLDs and prior blockers remain.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
