# R3-D-R1 — PostgreSQL crash recovery, durable reconciliation and matrix reconciliation LAB

Exact parent: 42f69fd21c1da8e391bfd3751f4d5b062681ea9e
Tree: e9be2c70e90a410232df7eb7a5b950dabc3c41be
PR #872 draft. Exact parent workflow runs (all SUCCESS, verified through GitHub):
CI 49946327596; Security 49946327695; Backup 49946327942; R2A 49946327600;
R3B 49946327640; R3C 49946327856; R3D 49946327909; Global Quality 49946328254.
These do not constitute results for R3-D-R1.

## Scope and trust boundary
Reuse the existing R3-C/D authenticated observation, immutable attempt XID,
witness-first single slot, restricted reader and canonical receipt chain.
No new database schema, Django app, production migration, provider adapter or
authority. Separate fresh PG18.7 disposable databases, restricted network,
no published DB ports, hash-pinned dependencies; fsync, synchronous_commit
and full_page_writes enabled before and after restart.

A descriptor stores the original immutable Attempt and original signed
synthetic observations in canonical, bounded, exclusively created JSON,
fsynced with its parent. The historical verifier reconstructs only the
original authenticated proof; live mutation paths still use DB-clock
freshness. Restart readback checks exact proof and original witness head,
native authority identity, exact xid8 and sealed receipt chain. No secret
production credentials, no retries, rearming, completing the witness or
releasing the barrier in the recovery method. Missing, truncated, substituted,
or mismatched descriptors/receipts are UNKNOWN. The same-host LAB witness is
not an independently hosted operational anchor, and the filesystem is not a
restore-resistant production store. Synthetic HMAC keys are fixtures.

## Executable R1 test identities (new candidate results pending)
| Scenario | Assertion |
|---|---|
| crash_committed | Hard SIGKILL database PID1 after committed native admission, then kill coordinator. Restart same database container, observe crash redo; fresh process reloads original descriptor and exact receipt. No new mutation. |
| crash_uncommitted | Hard SIGKILL database PID1 while exact xid is active with uncommitted admission, then kill coordinator. No operation, receipt or generation becomes visible. NOT_COMMITTED only if PG proves aborted; otherwise UNKNOWN remains closed. |
| crash_retained_barrier | Hard crash after committed intent and subsequent stop/revocation; preserve exact RECONCILIATION_REQUIRED, generation, three events, stop flag and witness head. |
| receipt_tamper | Intentional disposable superuser corruption of a receipt hash with only user triggers disabled in transaction, restore triggers; reader must reject. This does not claim protection from superuser. |
| composite_fk | Privileged fixture attempts SHA substitution with user triggers bypassed but internal FK triggers enabled; require genuine FK violation and unchanged receipt. |
| search_path | Evolved restricted role calls under pg_temp/public path; public-schema shadow DDL denied, exact receipt preserved. |
| freshness_lock | Actual PostgreSQL blocking PID observed, DB clock crosses native 60s evidence expiry before release, P0001 and proven abort with no consumption. |
| financial_reverse | Synthetic structurally valid ledger context cannot authorize native consumption. No actual payment, financial DB or SDK call. |
All crash jobs additionally test corrupted descriptors, signed-field substitutions,
replay denial and unchanged witness. Workflow checks crash logs and exact version
and durability, not merely a clean restart.

## Canonical 55-ID inventory (not 55 executed tests)
PRIOR_LAB means the specific listed assertion has prior exact-parent evidence;
PARTIAL means remaining variants or scope; R1_PENDING means new evidence must
be read from exact-candidate CI; DEFERRED_R3E means no current execution.
The original 65 prototype identities remain historical. No claim of 55/55
qualification from a mixture of scenarios and prior prototype evidence.
| ID | Original requirement | Evidence / remaining scope | Classification |
|---|---|---|---|
| R3-01 | Governance integration | R3C: signed observation, witness-first admission | PARTIAL |
| R3-02 | Invalid owner identity | R3C: WRONG_OWNER, R3D ACL; identity variants not all isolated | PARTIAL |
| R3-03 | Forged GitHub comment | R3C: FORGED_SIGNATURE / WRONG_OBSERVER | PARTIAL |
| R3-04 | Edited authorization | Canonical governance tests; integrated edited-comment identity not isolated | PARTIAL |
| R3-05 | Duplicate comment ID | R3B owner constraints; exact grant/revoke collision not isolated | PARTIAL |
| R3-06 | Wrong Candidate SHA | R3D adversarial SHA substitution readback; full grant/main mismatch not isolated | PARTIAL |
| R3-07 | Wrong environment | R3D hosted refusal and schema lab-only gate | PARTIAL |
| R3-08 | Wrong service identity | R3B exact receipt identity; provider substitution integration incomplete | PARTIAL |
| R3-09 | Evidence digest substitution | R3D EXACT_READBACK_BINDING_SUBSTITUTIONS | PARTIAL |
| R3-10 | Stale evidence | R3C STALE; R1 freshness_lock with observed DB lock | R1_PENDING |
| R3-11 | Future evidence timestamp | R3C FUTURE | PRIOR_LAB |
| R3-12 | Expired authorization | Native expiry predicate; integrated grant expiry after lock and intent not isolated | PARTIAL |
| R3-13 | Concurrent different authorizations | R3B exclusive index; one-slot LAB cannot establish independent services | PARTIAL |
| R3-14 | Active barrier takeover | R3B exclusive barrier; R1 retained barrier crash | R1_PENDING |
| R3-15 | Higher generation takeover | R3B exclusive barrier; actual higher generation test on evolved singleton not isolated | PARTIAL |
| R3-16 | Stale generation mutation | R3B stale/role mutator denial; full evolved transition graph not isolated | PARTIAL |
| R3-17 | Invalid state transition | R3C intent/revocation; R3D deterministic races; live state graph deliberately unavailable | PARTIAL |
| R3-18 | Direct receipt forgery | R3D role direct receipt insert denial; R1 receipt_tamper | R1_PENDING |
| R3-19 | Unauthorized consumption | R3D RUNTIME_ACL_MUTATION_LEGACY_AND_XID_REPLAY_DENIED | PRIOR_LAB |
| R3-20 | Unauthorized barrier release | R3C signed stop and R3D races; real external release prohibited | PARTIAL |
| R3-21 | Revocation before admission | R3D revoke_wins_admit | PRIOR_LAB |
| R3-22 | Revocation before send intent | R3D revoke_wins_intent | PRIOR_LAB |
| R3-23 | Deterministic revocation winner | R3D revoke_wins_admit / admit_wins_revoke | PRIOR_LAB |
| R3-24 | Deterministic send-intent winner | R3D revoke_wins_intent / intent_wins_revoke | PRIOR_LAB |
| R3-25 | Revocation after send intent | R3D intent_wins_revoke; R1 crash_retained_barrier | R1_PENDING |
| R3-26 | Unknown commit — backend active | R3D death_before_commit / disconnect_before_commit / adversarial active exact XID | PRIOR_LAB |
| R3-27 | Unknown commit — committed | R3D lost_ack; R1 crash_committed | R1_PENDING |
| R3-28 | Unknown commit — rolled back | R3D death_before_commit / disconnect_before_commit; R1 crash_uncommitted | R1_PENDING |
| R3-29 | Stable operation ID replay | R3D adversarial different XID denied; R1 descriptor substitution and replay | R1_PENDING |
| R3-30 | Connection loss during admission | R3D lost_ack / disconnect_before_commit | PRIOR_LAB |
| R3-31 | Process death before commit | R3D death_before_commit | PRIOR_LAB |
| R3-32 | Process death after commit | R3D death_after_commit | PRIOR_LAB |
| R3-33 | PostgreSQL immediate shutdown | R1 hard kill PostgreSQL container PID1, restart same container | R1_PENDING |
| R3-34 | PostgreSQL crash recovery | R1 all three actual crash scenarios; redo log and exact receipt | R1_PENDING |
| R3-35 | Barrier persistence | R1 crash_retained_barrier plus active committed state | R1_PENDING |
| R3-36 | Receipt chain integrity | R3B canonical recomputation; R1 receipt_tamper | R1_PENDING |
| R3-37 | Unauthorized TRUNCATE | R3D runtime TRUNCATE denial on operation_event; all objects not exhausted | PARTIAL |
| R3-38 | Unauthorized trigger disable | R3D runtime trigger disable denial; all objects not exhausted | PARTIAL |
| R3-39 | Malicious search_path | R3B malicious search_path; R1 search_path (temp/public shadow denial or shadow) | R1_PENDING |
| R3-40 | Role escalation attempt | R3D SET ROLE owner and direct DML denials; complete escalation graph not isolated | PARTIAL |
| R3-41 | Backup restore replay | R3E real backup/restore with separately anchored latest head | DEFERRED_R3E |
| R3-42 | Authority epoch mismatch | R3D exact epoch substitution; external restore-resistant epoch R3E | PARTIAL |
| R3-43 | Database identity mismatch | R3D system substitution; R1 actual identity preserved; wrong-cluster actual test R3E | PARTIAL |
| R3-44 | Composite FK substitution | R3B composite epoch FK; R1 composite_fk actual foreign key violation | R1_PENDING |
| R3-45 | Deadlock recovery | R3D deadlock SQLSTATE 40P01 | PRIOR_LAB |
| R3-46 | Bounded lock timeout | R3D lock_timeout SQLSTATE 55P03; R1 freshness_lock | PRIOR_LAB |
| R3-47 | Network isolation | R3D internal network, no published DB port, negative egress; R1 same | R1_PENDING |
| R3-48 | Live trigger unavailable | R3C/R3D false live status, no live adapter | PRIOR_LAB |
| R3-49 | Financial gate isolation | R3D deploy-to-paid denial; R1 financial_reverse synthetic typed context, no actual financial DB | R1_PENDING |
| R3-50 | Default-off configuration | R3D empty mode and hosted refusal; no Django production migration | PARTIAL |
| R3-51 | Canonical full-field hash and independent recomputation | R3B receipt V2 full-field recomputation; R1 receipt_tamper | R1_PENDING |
| R3-52 | Durability and exact PostgreSQL version | R3D PG18.7 and all durability GUCs; R1 before/after crash | R1_PENDING |
| R3-53 | Canonical authorization contract compatibility | R3C canonical governance proof plus R3D exact comment and digest binding; variants incomplete | PARTIAL |
| R3-54 | External anchor reservation before database consumption | R3C witness-first; R3D exact attempt burned; independent anchor R3E | PARTIAL |
| R3-55 | Unknown outcome, migration and irreversible evidence retention | R3D UNKNOWN/no retry/migration replay denial; R1 disk descriptor; aged xid/restore remains open | PARTIAL |

## Residual HOLD
Aged xid8 status truncation not induced; absence or unavailable status must
remain UNKNOWN (not inferred rollback). Cross-slot concurrency is not
qualified by a singleton LAB. Real restore and independently durable latest
anchor, wrong actual cluster, production credential separation and full
integrated financial authority qualification remain for R3-E/F. Full
regression and exact candidate evidence are required before merge. No automatic
merge, deployment, paid processing or production migration.

LIVE_RELEASE_HOLD=PRESERVED; LIVE_TRIGGER=DISABLED; PAID_PROVIDER_CALLS=FORBIDDEN;
PRODUCTION_MIGRATION=FORBIDDEN; DEPLOY_AUTHORIZATION=NONE; MERGE_AUTHORIZATION=NONE.
