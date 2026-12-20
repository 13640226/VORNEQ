# VORNEQ — R2-R1-FINAL C1–C2 design acceptance register

Date: 2026-12-20. Repo: 13640226/VORNEQ. LAB branch: lab/m05-r4-native-qualification. Parent documentation candidate: `191e8e20094edd34d70c7a1865976d8468349c61`. WIP=1. This is a document registration, not a new executable qualification, independently signed owner approval, or operational authorization.

## Byte-bound review identity

- Exact original addendum: `C1_C2_DESIGN_ADDENDUM.md`, 30,855 bytes, SHA-256 `481e4eb17693649b3e99e9c23b166933d9c56b9b38e0529e5e3aab8fcf509499`.
- Original addendum ZIP SHA-256 `1e114901008e5b036ccdaca0e0d8c9fcc243b95865b430b5c67a8505b3b8c7aa`; 4 members, 3/3 manifest entries verified locally. Owner decision JSON SHA-256 `27da7e115f5ca81089592344a0209235b64788e86be5aaa191352f0e737e4862`.
- Original design ZIP SHA-256 `7b8aec148f1c21e65355eacfe4cd9353d743ef7d276341779b6a4c3ed56e27d1`; reviewed package `938ba79e7735d480c93a1436ec301077149cb78b7eb2237019351a7860ce3dd7`.
- The user supplied a Claude LLM review stating it received the original ZIP, verified the three internal manifest members and the 30,855-byte addendum's SHA-256, compared the prior rendered review copy (SHA-256 `9fb47ff5367087b083cbf294e380f2694fea5679830c951055c1337c4b19cb7f`, 30,361 bytes), found only Markdown formatting differences, and explicitly superseded that copy's verdict by the original addendum hash. The formatting-equivalence claim is REPORTED by the user-supplied reviewer, not a separate byte-level equivalence test by this agent; exact original bytes are locally verifiable. Reviewer reports no direct GitHub, Drive or runtime access.

## User-supplied, SHA-bound reviewer verdict

```
SOURCE = C1_C2_DESIGN_ADDENDUM.md
ADDENDUM_SHA256 = 481e4eb17693649b3e99e9c23b166933d9c56b9b38e0529e5e3aab8fcf509499
PARENT_CANDIDATE = 191e8e20094edd34d70c7a1865976d8468349c61
C1 = ACCEPTED
C2 = ACCEPTED
C3 = ACCEPTED (LAB design only)
DF-02 / DF-03 / DF-04 = ACCEPTED
DESIGN_ACCEPTANCE = ACCEPTED (LAB registration/verification design only)
RELEASE_GATE = NO_GO
LIVE_RELEASE_HOLD = PRESERVED_POLICY
FINANCIAL_OPERATIONAL_HOLD = PRESERVED_POLICY
```

Claude is an independent LLM reviewer of provided documents, not an independently authenticated human, service attestation, native execution or operational qualification. The verdict does not waive global inventory reconciliation, executable Freeze, precise fixture/source/SQLSTATE/candidate, independent native evidence, or explicit further authorization. The addendum above must remain byte-identical; this register is distinct and does not rewrite it. If GitHub readback differs, registration remains blocked. For a stage approaching live data, real keys or operational systems, reviewer requires an owner SSH/GPG-signed commit with exact risk acceptance and addendum hash; no such signed approval is conveyed here.

## Owner decision records — bounded design only

2026-12-20, explicit conversational response for C3: «بله، فقط ریسک باقیمانده طراحی LAB با حفظ HOLDها را می‌پذیرم». Accepted by the supplied reviewer solely for LAB design; not cryptographic signature. No production authorization. Prior private readback receipt hash `64f8e4c4dc9580f5ab47c630cc2a6dbe4e889e055b69c3cf5e7e456b8d18920c`.

2026-12-20, exact response to the question naming V2 hashes and limiting adoption to design only: «بله، V2 را فقط در سطح طراحی می‌پذیرم».
- Scope V2 SHA-256 `3d872aaf276a4bf36a6cf99dd5a9efcc9482ff0ff6ed86a6235212968a23e40a`.
- Inventory V2 SHA-256 `9734ddcc4440ee0e11d9bb724e05d77e8433055a437cfc0e061ceb78fa6bcc8c`.
- Scope V1 `7eb495b4fc20f8a1cec61e1bb533ed1e64ec7832eff8db1dabeda8521fe7bc72`; inventory V1 `8205f0949553aa9c5a15ce13364eade2c250510322218a2b59235af1ccba2989`; preserved as historical sources, not rewritten. Prior proposed separate V2 `34eddfcc...` is not the accepted V2.
- Read-only laptop verification already established both V2 files inside exact reviewed ZIP, 22/22 row digest and inventory matches, 54 unique inventory rows, 22 scoped + 32 deferred, changes only to oracles 008/010/011. Scope order and identity hash are documentary, not executable Freeze. The actual reviewed archive is preserved on the user's device, not uploaded with public repository registration. This register records hash references, not a reproduction of private archive contents.
- Owner acceptance is specific to these exact two design files and does NOT permit runtime changes, SQL/grant changes, code implementation, new test execution, merge or deployment. No expansion of LAB scope beyond 22 registration/verification rows. If any future executable definition changes, register a separate revision and its digest, never rewrite the accepted design artifacts without a new decision.

## CL-A1 and CL-A2 — mandatory clarification before executable Freeze

CL-A1: after PITR, restore or clone, local xid8 can recur. Local exact XID uniqueness is retained, but is not sufficient to prevent matching a stale witness. The independent single-use challenge, server-enforced W expiration (10s proposed LAB bound, not measured), independently authenticated incarnation and enforceable fence must all match concurrently. W expiry alone is not cross-restore security; no new incarnation inferred from restored data or local lease. Unknown/future/stale identity or fence denies; no reset, automatic release or operational retry. Tests remain synthetic; full XI restore qualification deferred.

CL-A2: R and V must each verify the owner's original signature from a governed owner public-key/policy source neither R nor V nor C can write, replace or select unilaterally. Shared key-registry write authority or compromised migrator/root/administrator can defeat both verification checks; that is explicitly outside the single-nonprivileged-role prevention guarantee and a residual risk to be tested/disclosed. Independently governed provisioning, expiry/revocation and observer evidence are required before qualification. No key material or credentials are provisioned by this register.

Additional reviewer clarifications (documentary requirements, not code):
- L3 witness W references already committed A/challenge/key context; no foreign-key or lock dependency on a not-yet-committed attempt row of T_A. Future bounded fixture must compare fresh separate READ COMMITTED statement visibility with a REPEATABLE READ snapshot acquired before T_V commit, with correct isolation readback. No admission/effect in registration-only TB-10 or implicit scope expansion. If these checks cannot fit into TB-10 fixture without adding executive scope, refer to next separate stage rather than silently broaden it.
- W verifier identity must be derived exclusively from authenticated database session identity, never from callable function input; reviewer suggests `DEFAULT session_user` and a rejecting trigger for mismatched explicit value. Default alone is insufficient. Constrained witness write and effective ACL tests are acceptance requirements; no schema or privilege implementation specified/applied here.
- META-01 first; not operating as privileged owners. TB-10 planned immediately before META-02, which verifies the oracle; unavailable V means TB-10 NOT_EXECUTED and other independently valid results may be recorded separately, but full 22/22 qualification is not achieved, and no gate goes green. No changes to hashed V2 executed by this register. MA-04, MA-06 still require exact catalog and named-table fixture readback. No fake PASS, no historical failure suppression.

## Actual CI readback, 2026-12-20 (not new R2-R2 execution)

| Run (attempt 1, exact parent head 191e8e20...) | Observed GitHub status | Limitation |
|---|---|---|
| 50576583860 | completed / success; Prototype job 156060220323, 15/15 steps succeeded | Prior restricted prototype; not new R2-R2 scope qualification. |
| 50576583818 | completed / failure; 12/13 historical jobs succeeded, failed job 156060220545 (`R3D p0_a01_barrier (PG18.7)`) | Actual log: `psycopg2.errors.UniqueViolation: duplicate key value violates unique constraint "r3c_single_slot"`. Subsequent migration verification skipped. SQLSTATE not explicitly printed; do not infer verified 23505. P0-A01 remains unresolved. |

These statuses were directly read via GitHub API before document registration; the reviewer had no direct repository access. Do not mix with new commit CI. No rerun or workflow change requested. Any existing automatic push-trigger CI is still the existing historical/prototype workflow, not authorization or evidence of new R2-R2 implementation.

## Governance after document registration

```
DESIGN_ACCEPTANCE = REPORTED_ACCEPTED_SHA_BOUND_LAB_DESIGN
C1_C2_C3_DF_02_03_04 = REPORTED_ACCEPTED_INDEPENDENT_DOCUMENT_REVIEW
SCOPE_V2_OWNER_ACCEPTANCE = ACCEPTED_CONVERSATIONAL_DESIGN_ONLY
GLOBAL_SEMANTIC_INVENTORY_FREEZE = BLOCKED
EXECUTABLE_TEST_FREEZE = BLOCKED
IMPLEMENTATION_AUTHORIZATION = NOT_GRANTED
R2_R2_NATIVE_EXECUTION = NOT_STARTED
NEW_R2_R2_TESTS_EXECUTED = 0
NEW_R2_R2_TESTS_QUALIFIED = 0
CF-03 = CRITICAL_NOT_QUALIFIED
P0-A01 = UNRESOLVED
LIVE_RELEASE_HOLD = PRESERVED_POLICY_NOT_RUNTIME_READBACK
FINANCIAL_OPERATIONAL_HOLD = PRESERVED_POLICY_NOT_RUNTIME_READBACK
RELEASE_GATE = NO_GO
WIP = 1
```

Next step: documentary Freeze reconciliation and separate executable authorization after exact definitions, approved scope, source assertion provenance, fixture and expected status/reason are resolved; global historical version/crosswalk remains incomplete. Neither registration nor reviewer acceptance is operational permission, a waiver of prior security action, or release approval. No merge, deploy, production access, financial action, constraint/ACL change or workflow edit.
