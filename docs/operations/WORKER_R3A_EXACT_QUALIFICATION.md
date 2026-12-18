# R3-A-R3 — Exact identity, canonical integration inventory and test reconciliation
Evidence snapshot: 2026-12-17 (Europe/Berlin). Baseline is current GitHub main at collection. This is design/inventory qualification only, no product or operational qualification.

## Immutable source identity and CI
| Object | Commit | Git tree |
|---|---|---|
| PR 870 candidate | `9df02baab59a90b11e3a96c4f97155128b203fbd` | `e79e8c2b1e07c8d021c0db33952fd5d3bc2479a1` |
| PR 870 merge | `3f2b54922000994dfe317a72ac7630d9a42b8bce` | `e79e8c2b1e07c8d021c0db33952fd5d3bc2479a1` |
| PR 871 merge / main | `1f8d277b7e7b1fd5f6740c9dc65f47610f070a19` | `25dbac3d469aa58effad6dd75d19da8989784e19` |

GitHub REST branches/main and git/commits readback; recursive tree complete (2134 entries, truncated=false). PR 870 candidate and merge share exact tree. Exact run metadata (event and head_sha) and jobs verified:
- PR 870 merge push CI [49726860609](https://github.com/13640226/VORNEQ/actions/runs/49726860609), 11 success + one unrelated conditional chat job skipped; security [49726860596](https://github.com/13640226/VORNEQ/actions/runs/49726860596), success.
- Current main push CI [49733658624](https://github.com/13640226/VORNEQ/actions/runs/49733658624), 11 success + one unrelated conditional chat job skipped; security [49733658775](https://github.com/13640226/VORNEQ/actions/runs/49733658775), success.
- Exact PR 870 candidate native job [153174660790](https://github.com/13640226/VORNEQ/actions/runs/49724178983/job/153174660790), head_sha 9df02baa..., pull_request, success. Dec 16 log reports SUMMARY 65/65 checks passed, version 180007; fsync=on, synchronous_commit=on. Docker tag resolved to sha256:768da55bc59463b98ff61568830df30af8bd092a37cd58b96de65ce3ceb8b2a1 at that execution. No new run needed for baseline. Historical workflow used mutable postgres:18.7 tag and loopback-published port with trust auth; this is not full isolation.
- Source: `labs/worker_release_r2a/test_pg18.py` blob b5410860cce82d2782e44550703413ab8c20a334; schema blob d0c75b85df6e7adffdc7f35682052cab744d772f. Same source on current main; PR 871 only documentation.
- Effective branch rules endpoint unavailable to connector on this read. No claim of fresh ruleset inspection; no policy bypass or change.

## Exact historical check identity
P01–P65 are local evidence IDs in original log order, not new test cases. The line number is source at current main; the ACL loop expands three roles × seven statements (21 checks). A64 appears twice with different assertions; A34 aggregates 10 rounds into one check. All 65 rows were directly observed PASS in the native job log. A reference to R3 means related subject, not equivalence or an executed R3 PASS.
| Evidence ID | Source line | Exact emitted check name | Related R3 ID(s) |
|---|---:|---|---|
| P01 | 70 | ENV durability settings read back (fsync=on, synchronous_commit=on) | R3-52 |
| P02 | 71 | ENV exact PostgreSQL 18.7 | R3-52 |
| P03 | 85 | A50 concurrent different-authorization race: exactly one admitted | R3-13 |
| P04 | 87 | A49 no takeover: loser rejected with BARRIER_HELD | R3-14,15 |
| P05 | 99 | A02 20 concurrent admissions while barrier held: zero admitted | R3-13,14 |
| P06 | 108 | I1 barrier enforced by unique index even for owner-level INSERT | R3-14,44 |
| P07 | 115 | N1 idempotent replay with same op_id returns existing operation | R3-29 |
| P08 | 117 | A03/A41 same authorization with new op_id rejected | R3-29 |
| P09 | 120 | A53 ADMITTED -> QUALIFIED rejected | R3-17 |
| P10 | 121 | A32 stale generation rejected | R3-16 |
| P11 | 122 | L1 wrong claimed from-state rejected | R3-17 |
| P12 | 129 | A52 revocation after send intent recorded as STOP_REQUESTED_AFTER_INTENT | R3-25 |
| P13 | 130 | A64 barrier retained after stop request (new admission rejected) | R3-14,25 |
| P14 | 131 | A65 admit role cannot release unresolved op to terminal | R3-20 |
| P15 | 133 | R1 terminal release without reconciliation evidence rejected | R3-20 |
| P16 | 134 | R2 R2-C transition (OBSERVED_LIVE) unavailable in R2-A | R3-17,48 |
| P17 | 140 | I2 barrier released only after evidenced terminal state; next admission succeeds | R3-20 |
| P18 | 141 | A31 generation strictly increases | R3-15 |
| P19 | 146 | K1 revocation after consumption but before intent releases barrier | R3-22 |
| P20 | 150 | A18 revoked authorization cannot be admitted | R3-21 |
| P21 | 175 | A34 revocation/intent race linearisable in 10/10 rounds | R3-23,24 |
| P22 | 178 | A19 stale evidence (6 min) rejected | R3-10 |
| P23 | 179 | A35 evidence from future (+90 s) rejected | R3-11 |
| P24 | 180 | T1 authorization TTL > 30 min rejected by CHECK | R3-12 |
| P25 | 182 | T2 expired authorization rejected | R3-12 |
| P26 | 184 | A05 non-canonical SHA (uppercase hex) rejected | R3-06 |
| P27 | 192 | A61 authorization from previous epoch rejected after restore epoch | R3-41,42 |
| P28 | 207 | A14/A54-57 vdeploy_admit insert-receipt denied | R3-18 |
| P29 | 207 | A14/A54-57 vdeploy_admit update-state denied | R3-20 |
| P30 | 207 | A14/A54-57 vdeploy_admit delete-revocation denied | R3-19 |
| P31 | 207 | A14/A54-57 vdeploy_admit truncate denied | R3-37 |
| P32 | 207 | A14/A54-57 vdeploy_admit disable-trigger denied | R3-38 |
| P33 | 207 | A14/A54-57 vdeploy_admit create-in-schema denied | R3-39,40 |
| P34 | 207 | A14/A54-57 vdeploy_admit create-in-public denied | R3-39,40 |
| P35 | 207 | A14/A54-57 vdeploy_ingest insert-receipt denied | R3-18 |
| P36 | 207 | A14/A54-57 vdeploy_ingest update-state denied | R3-20 |
| P37 | 207 | A14/A54-57 vdeploy_ingest delete-revocation denied | R3-19 |
| P38 | 207 | A14/A54-57 vdeploy_ingest truncate denied | R3-37 |
| P39 | 207 | A14/A54-57 vdeploy_ingest disable-trigger denied | R3-38 |
| P40 | 207 | A14/A54-57 vdeploy_ingest create-in-schema denied | R3-39,40 |
| P41 | 207 | A14/A54-57 vdeploy_ingest create-in-public denied | R3-39,40 |
| P42 | 207 | A14/A54-57 vdeploy_reconcile insert-receipt denied | R3-18 |
| P43 | 207 | A14/A54-57 vdeploy_reconcile update-state denied | R3-20 |
| P44 | 207 | A14/A54-57 vdeploy_reconcile delete-revocation denied | R3-19 |
| P45 | 207 | A14/A54-57 vdeploy_reconcile truncate denied | R3-37 |
| P46 | 207 | A14/A54-57 vdeploy_reconcile disable-trigger denied | R3-38 |
| P47 | 207 | A14/A54-57 vdeploy_reconcile create-in-schema denied | R3-39,40 |
| P48 | 207 | A14/A54-57 vdeploy_reconcile create-in-public denied | R3-39,40 |
| P49 | 209 | A43 ingest role cannot call admit() | R3-19 |
| P50 | 211 | A43 reader cannot read base tables | R3-40 |
| P51 | 213 | A43 reader can read status view | R3-40 |
| P52 | 215 | A15/A16 owner UPDATE of receipt blocked by trigger | R3-18,36 |
| P53 | 216 | A17 owner DELETE of revocation blocked by trigger | R3-19,21 |
| P54 | 217 | A55 owner TRUNCATE of receipts blocked by trigger | R3-37 |
| P55 | 218 | P07 direct state UPDATE outside transition() blocked | R3-17,20 |
| P56 | 235 | T3 malicious search_path + temp shadow table/function ignored by SECURITY DEFINER admission | R3-39 |
| P57 | 243 | A42 receipt hash chain links every event to its predecessor | R3-36,51 |
| P58 | 252 | A51 readback while original backend alive reports IN_PROGRESS (never NOT_COMMITTED) | R3-26 |
| P59 | 255 | A51a lost-ack after commit: readback reports COMMITTED | R3-27 |
| P60 | 265 | A51b connection lost before COMMIT: readback reports NOT_COMMITTED | R3-28,30,31 |
| P61 | 267 | A51c safe retry with the SAME op_id after NOT_COMMITTED succeeds | R3-28,29 |
| P62 | 269 | N2 admission without application_name bound to op_id rejected | R3-26,29 |
| P63 | 274 | A36 barrier is per service: other service admits independently | R3-13 |
| P64 | 297 | A22/A40 crash restart (immediate) preserves committed ADMITTED state | R3-33,34,35 |
| P65 | 298 | A64 barrier survives crash restart (no auto release) | R3-14,35 |

## R3 adversarial matrix
Original 01–50 IDs from the owner-approved review are retained. 51–55 are explicitly NEW supplemental design IDs, not reconstructed historical IDs. OVERLAP means historical core assertion exists; all must be rerun against the integrated implementation. PARTIAL and GAP require stronger or new assertions. No historical test omitted. Every R3 row is NOT_RUN on the native R3 implementation. No counts of unique tests inferred from checks.
| R3 | Scenario | Historical reference | Relation | Required integrated assertion |
|---|---|---|---|---|
| R3-01 | Governance integration | — | GAP | Canonical owner/readback validator plus 03A/03B signed observation and anchor before admission. |
| R3-02 | Invalid owner identity | — | GAP | Existing policy tests do not establish native integration; wrong login/type/association/numeric identity. |
| R3-03 | Forged GitHub comment | — | GAP | Untrusted caller cannot mint verified grant by invoking ingest; authenticated observer boundary. |
| R3-04 | Edited authorization | — | GAP | created_at/updated_at and fresh readback; reject edited grants. |
| R3-05 | Duplicate comment ID | — | GAP | Same comment across grant/revoke and changed binding; uniqueness constraint and restricted calls. |
| R3-06 | Wrong Candidate SHA | P26 | PARTIAL | Malformed uppercase tested, not valid wrong SHA; main/evidence/grant mismatch. |
| R3-07 | Wrong environment | — | GAP | Reject hosted scope and environment substitution; LAB only. |
| R3-08 | Wrong service identity | P63 | PARTIAL | Independent services tested, not identity substitution. |
| R3-09 | Evidence digest substitution | — | GAP | Canonical governance digest vs native bytes; composite binding. |
| R3-10 | Stale evidence | P22 | OVERLAP | Retest on integrated schema, including lock delay. |
| R3-11 | Future evidence timestamp | P23 | PARTIAL | Prototype permits +30s; governance forbids ANY future timestamp. |
| R3-12 | Expired authorization | P24–25 | OVERLAP | After lock and at intent; 30-minute upper bound. |
| R3-13 | Concurrent different authorizations | P03,P05,P63 | OVERLAP | Same slot one winner; different slots independent; bounded errors. |
| R3-14 | Active barrier takeover | P04–06,P13,P65 | OVERLAP | No timeout/generation/restart takeover. |
| R3-15 | Higher generation takeover | P04,P06,P18 | PARTIAL | Explicit higher generation cannot replace unresolved; terminal evidenced release. |
| R3-16 | Stale generation mutation | P10 | OVERLAP | Retest every mutator, old epoch also denied. |
| R3-17 | Invalid state transition | P09,P11,P16,P55 | OVERLAP | Explicit permitted state/role graph, no lexical stage comparison. |
| R3-18 | Direct receipt forgery | P28,P35,P42,P52 | OVERLAP | All application roles including PUBLIC; full receipt identity. |
| R3-19 | Unauthorized consumption | P30,P37,P44,P49,P53 | PARTIAL | Exercise every non-admit role; anchor and provenance constraints. |
| R3-20 | Unauthorized barrier release | P14–17,P29,P36,P43,P55 | OVERLAP | No automatic/unauthenticated release, exact evidence on reconciliation. |
| R3-21 | Revocation before admission | P20 | OVERLAP | Verify authoritative DB revocation precedes native admit. |
| R3-22 | Revocation before send intent | P19 | OVERLAP | No send intent; consumed ID burned. |
| R3-23 | Deterministic revocation winner | P21 | PARTIAL | Explicit lock order, observed wait; no sleeps as proof. |
| R3-24 | Deterministic send-intent winner | P21 | PARTIAL | Force opposite ordering; propagate errors and verify receipts. |
| R3-25 | Revocation after send intent | P12–13 | OVERLAP | Stop recorded, reconciliation required, no release. |
| R3-26 | Unknown commit — backend active | P58,P62 | PARTIAL | Bind backend/attempt and authority; label alone not proof. |
| R3-27 | Unknown commit — committed | P59 | PARTIAL | Successful commit then readback is not lost ACK; match full binding. |
| R3-28 | Unknown commit — rolled back | P60–61 | PARTIAL | Prove rollback of exact attempt; no inference from absence. |
| R3-29 | Stable operation ID replay | P07–08,P61–62 | PARTIAL | Same ID exact binding only; no retry on ambiguity. |
| R3-30 | Connection loss during admission | P60 | PARTIAL | Killed before commit only; split actual during COMMIT case. |
| R3-31 | Process death before commit | P60 | PARTIAL | Server backend killed, not executor process death. |
| R3-32 | Process death after commit | P59 | GAP | Kill executor after durable commit and before response. |
| R3-33 | PostgreSQL immediate shutdown | P64 | OVERLAP | Retest isolated DB; bounded recovery. |
| R3-34 | PostgreSQL crash recovery | P64 | OVERLAP | Verify exact identity, durable event and no retry. |
| R3-35 | Barrier persistence | P64–65 | OVERLAP | Verify active and ambiguous states after restart. |
| R3-36 | Receipt chain integrity | P57,P52 | PARTIAL | Predecessor linkage only, not recomputed complete canonical body. |
| R3-37 | Unauthorized TRUNCATE | P31,P38,P45,P54 | OVERLAP | All runtime roles, PUBLIC and append-only trigger. |
| R3-38 | Unauthorized trigger disable | P32,P39,P46 | OVERLAP | Check all protected objects. |
| R3-39 | Malicious search_path | P33–34,P40–41,P47–48,P56 | OVERLAP | Temp/schema shadowing under fixed definer path. |
| R3-40 | Role escalation attempt | P33–34,P40–41,P47–51 | PARTIAL | SET ROLE, membership, GRANT/DDL and PUBLIC checks. |
| R3-41 | Backup restore replay | P27 | PARTIAL | Synthetic epoch only; reuse actual OPS02 double restore with external witness. |
| R3-42 | Authority epoch mismatch | P27 | PARTIAL | Bind live DB identity and pinned external epoch/head. |
| R3-43 | Database identity mismatch | — | GAP | Real system_identifier mismatch and wrong DB; cannot rely on system ID alone. |
| R3-44 | Composite FK substitution | P06 | GAP | Unique index is not cross-binding FK; explicitly substitute fields. |
| R3-45 | Deadlock recovery | — | GAP | Controlled competing transaction; fail closed, no new ID. |
| R3-46 | Bounded lock timeout | — | GAP | Prove deadline and blocked backend, not thread sleep. |
| R3-47 | Network isolation | — | GAP | Internal network / no published ports / no provider credentials / egress probes. |
| R3-48 | Live trigger unavailable | P16 | PARTIAL | Stage blocks observed-live; prove no HTTP/provider adapter. |
| R3-49 | Financial gate isolation | — | GAP | Existing paid guards remain unchanged; both typed cross-domain denials. |
| R3-50 | Default-off configuration | — | GAP | Unset, malformed, hosted env; no normal Django migration or import side effect. |
| R3-51 | Canonical full-field hash and independent recomputation | P52,P57 | PARTIAL | New explicit supplemental ID; length-safe versioned encoding and serialized append, full binding. |
| R3-52 | Durability and exact PostgreSQL version | P01–02 | OVERLAP | New explicit supplemental ID; PG18.7 and full_page_writes on, before/after recovery. |
| R3-53 | Canonical authorization contract compatibility | P24–26 | GAP | New explicit supplemental ID; ID grammar, owner identity, both digests, canonical comment uniqueness. |
| R3-54 | External anchor reservation before database consumption | P27 | GAP | New explicit supplemental ID; reuse OPS02 witness-first signed one-use reservation, unknown burns. |
| R3-55 | Unknown outcome, migration and irreversible evidence retention | P58–61 | PARTIAL | New explicit supplemental ID; UNKNOWN explicit; no force drop; nonempty migration rollback denied. |

## Canonical inventory and no-duplication decision
- Installed first-party apps: platform_shell, library, marketplace, evidence, graph, core, verification, audit, profiles, content, media, notes, documents, search, ai_core, ai_ledger, music_studio, memory. Tree also has apps/financial_research, not listed in INSTALLED_APPS. No existing installed worker_deploy/worker_authority app. Do not introduce any installed app or Django migration at R3-B LAB: current default database may be SQLite or hosted PostgreSQL. Reuse vdeploy in isolated dedicated LAB database; no default or ai_ledger alias. Later operational provisioning is a separate authority decision.
- config/settings.py (1980858244a2aedc7f2cca2bf4db0e45e75bc84c): default from DATABASE_URL or SQLite; ai_ledger separate alias. config/settings_render.py (f7bd0263d6086338443697e209ee9cb49ab7ae9c) requires DATABASE_URL; ledger ssl_require. Sole configured router apps.ai_ledger.router.AILedgerRouter (672ad2667835c63073d4df1e105311174d71a244): shared ledger default, local limited to development, no cross-ledger relation, no nonledger migration on ai_ledger. Preserve unchanged.
- Governance: scripts/worker_release_governance.py (07814ccee992bcfc31cd18f12c291fa0327f3c98) validates exact main/check identity, owner login 13640226, User/OWNER, unedited grant, comment ID, revocation, SHA and Evidence.digest(), five-minute evidence and 30-minute grant (no future). Existing ID grammar [A-Za-z0-9][A-Za-z0-9._-]{2,79}. Do not replace validator. scripts/worker_release_preflight.py (62bae6371770a5583de7369dc6c9ef9d3c2b1650) additionally reads protected main, rules, CI, successful staging deployment; always exits HOLD with live trigger disabled even when preflight passes. LabJournal is disposable SQLite only.
- vdeploy existing prototype tables: stage, authority_epoch, service, generation_counter, evidence, authorization, revocation, transition_rule, operation, operation_event. operation is consumption + barrier (partial unique unresolved per service/environment), not a duplicate barrier table. Roles owner NOLOGIN, ingest, admit, reconcile, reader. Restricted definer paths already exist; harden rather than copy architecture. Keep synthetic services only.
- Existing native hosted receipts/anchor: scripts/worker_hosted_receipt_lab.py, worker_external_anchor_lab.py, worker_external_anchor_pg_lab.py, worker_operational_anchor_lab.py, worker_github_anchor_adapter_lab.py, worker_recovery_03b_pg_lab.py; docs/OPS02_EXTERNAL_RELEASE_ANCHOR_LAB.md (21f66e965833441d560221a0f07505bb61a9bc7d), docs/OPS02_OPERATIONAL_EXTERNAL_ANCHOR_LAB.md (c9bf02332aa89f4cc9263bd14f0bc8a0a83b003c), docs/OPS02_GITHUB_PROTECTED_ANCHOR_ADAPTER_LAB.md (fab8fa68501f5ec87d48d0bc9f1ff9c77b6bafcb). 03A signed synthetic observers, 03B binds two disposable real PG18.7 clusters and uses anchor.candidate. Reuse the witness-first permanent reservation, signed checkpoint and exact CAS/readback semantics. All resources on one runner, not independently provisioned trust domains. No GitHub Release asset immutability assumption; no real transport or signing key.
- Financial authority: apps/ai_ledger/call_authorization.py (2d07482aef35dc5e2e91003840f49704d2717647), bound_ledger.py (f60fc8561d64f498623635e4546c83f6299cf525), production_image.py (729f55f284165b138687f574b41a3cd6f8d036e7), existing recovery28B test (9f150e634ca29b8f17d0b5191b062e0d2ff045d8); apps/ai_core/image_generation/production_worker.py (608b623232fc3c46f65f97ae6fb366ed56615f4e), qualification_scope.py, production_preflight.py, policy.py, leases.py, providers.py; docs/operations/IMAGE_WORKER_RELEASE_RECONCILIATION_01.md. One-request owner grant, paid reservation, job/actor binding and append-only receipt remain independent. No new financial tables, financial imports into native deployment authority, paid calls, or change of flags.

## Mandatory P0 execution rules (retain all ten)
1. Durable exclusive unresolved operation; no takeover on timeout, generation, crash or unknown outcome.
2. GitHub revocation remains recognized; fresh provenance verified outside transaction, then native revocation and intent under same DB locks. Before intent block; after intent stop/reconcile. No cross-system atomicity claim.
3. Stable operation identity. UNKNOWN/IN_PROGRESS hold. Committed exact receipt and binding only; NOT_COMMITTED requires authoritative proof, not absence or application_name. No automatic retry.
4. NOLOGIN owner and restricted EXECUTE/view ACL only; no direct ORM DML or runtime owner roles. Fixed pg_catalog/pg_temp search_path, explicit qualified names, explicit GRANT/REVOKE incl PUBLIC.
5. Canonical full-field versioned hash including operation/auth/epoch/service/environment/SHA/evidence/generation, actor, time, type, state, sequence and predecessor. Serialized append; recompute, not link-only.
6. Reuse OPS02 witness-first anchor; commit and verify reservation before native DB consumption, bind full identity; external completion only after verified receipt. Any crash/ambiguous response burns slot; restore mismatch quarantines.
7. No force-drop or destructive rollback. Disposable cluster destruction is test cleanup, never a migration reverse on persistent evidence.
8. Typed deployment-only boundary; separate existing financial authorization, roles/aliases and call guards; no keyword-only check.
9. Deterministic races via observed PostgreSQL lock wait and explicit release ordering, bounded deadlines/joins and propagated thread exceptions.
10. Internal network with no published DB port or provider secrets, digest-pinned images and existing hash-pinned wheels, negative egress probes; preserve required CI.

## R3-B implementation contract and qualification boundary
LAB-only staged schema evolution atop vdeploy; don't activate Django settings or run migrate on hosted DB. First build constrained native DDL/ACL upgrade, explicit stage ordering, real database identity and bounded transactions. Close prototype gaps: its ingest role accepts caller-supplied actor/digest metadata; governance digest differs from its domain-prefixed evidence hash; native ID grammar narrower; +30s future tolerance differs; v_now captured before locks; unknown outcome infers NOT_COMMITTED from absence; readback does not verify same auth for existing op; reconciliation evidence not SHA-bound; delimiters omit stored time and fields from hash. Runtime integration must not elevate privilege or claim source authenticity from SQL alone. Existing authenticated synthetic observation/anchor contract before atomic DB admission; actual live observer and independent witness are not provisioned. R3-C/D/E/F remain separate gates.
R3-A source inventory, exact identity and matrix reconciliation complete at snapshot. Historical baseline CI verified. R3-B LAB candidate can be prepared on a review branch; qualification requires actual exact-candidate CI and native isolated PostgreSQL results. No merge authorization conferred. If main drifts, requalify baseline.
LIVE_RELEASE_HOLD=PRESERVED; LIVE_TRIGGER=DISABLED; PAID_PROVIDER_CALLS=FORBIDDEN; PRODUCTION_MIGRATION=FORBIDDEN; MERGE_AUTHORIZATION=NONE; DEPLOY_AUTHORIZATION=NONE.
