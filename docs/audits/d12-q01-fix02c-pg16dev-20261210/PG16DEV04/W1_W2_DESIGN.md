# FIX-02C DEV04 — external witness (W1, strengthened) + owner countersignature (W2)

Status: DEVELOPMENT_ONLY_PG16, synthetic LAB. No real key, token, GitHub write, live DDL/ACL or DATABASE_URL change.
The database administrator stays in the threat model. W3 (threat-model narrowing) is not used.

## Historical reuse check
- **D23, R4-FIX-07, R4-FIX-08, R4-FIX-09, R4-FIX-10:** NOT FOUND under these names, either in the full git history of
  13640226/VORNEQ (368 branches, all commit messages) or in the laptop evidence folders. The issue/PR API was not available
  to this session without push attachment. The only R4 artefact found is `docs/ai/R4-FIX14-release-candidate.md`, which
  covers runtime hardening and has no witness component.
- **Reused instead (same subject):** OPS-06B `scripts/ops06b_migration_anchor_lab.py` (PR #803) — two trust domains,
  Ed25519 hash chain, signer and genesis pin, global release/comment replay barrier, unresolved outcome = global HOLD, CAS,
  readback before confirmation, no retry or reset API. Also reused: OPS-02 `canonical()`/`digest()` (byte-identical
  format) and the C02 owner-comment authority pattern (`apps/core/c02_owner_release.py`: point-of-use fetch, author
  ID, edits, expiry).
- **Why a delta is necessary (proven, not assumed):** OPS-06B accepts only synthetic outcomes (`OUTCOME_NOT_PROVEN`), and
  its documentation lists "signed outcome evidence from actual DDL/transaction inspection" as missing. DEV03 showed that
  a database administrator can make the DB-internal detector return `AUTHORIZED_FINAL_92` (re-confirmed in DEV04:
  `W4_ADMIN_forged_db_alone_looks_final`).

## Protocol
1. **Two-comment grant (removes the circular dependency):**
   - C1 `GRANT_INTENT`: binding fields without `owner_comment_id`; the server assigns `id1`.
   - The owner signs `"VORNEQ_M1_STAGING_GRANT_V1\n" + digest(Binding(owner_comment_id=id1))`.
   - C2 `GRANT_SIGNATURE`: `{intent_comment_id: id1, binding_digest, key_fingerprint, signature}`.
   - Verification at point of use: both comments exist, author = owner ID, never edited, C2 after C1, C2 references C1,
     fingerprint pinned, signature valid, grant not expired.
2. **consumed** at the witness *before any database write and outside DB locks* (release, C1, C2, binding digest, admission event).
3. Runner steps 1–12 (CORE01, unchanged).
4. **precommit** at the witness *before COMMIT* (xid8, final history digest, final catalog digest, completion event).
   Any witness failure raises HOLD, and the outer transaction rolls back.
5. COMMIT (runner).
6. **outcome** by the independent observer, written only from database evidence (DEV03 detector + `pg_xact_status`):
   - committed only if the DB completion xid8 = the witnessed precommit xid8, the status is `committed` and the final digests are equal
   - aborted only if the witnessed xid is `aborted` or no precommit exists
   - anything else: HOLD, and nothing is written
7. **countersigned (W2):** the owner signs the exact committed outcome record.
8. **Final verdict** `FINAL_AUTHORIZED_W1W2` requires all of: DB detector final, intact and confirmed witness chain,
   matching consumption, xid8 equality DB = precommit = outcome, digest equality, committed outcome and W2 signature.

## What an attacker needs (residual risk, stated, not narrowed)
- **Forge an accepted release:** the database administrator role, plus the witness signing key and write access to both
  trust domains, plus the owner key (W2).
- **Deleting or editing evidence:** can only remove authorization (HOLD), never create it.
- **Collusion of witness-key holder, database administrator and owner key:** out of the protective reach of this protocol.

## Open for live (owner decisions, nothing created)
- **Real witness trust domain:** a separately governed anchor repository or service with its own writer credential
  (OPS-06B2 prerequisites). LAB = two SQLite files in separate directories with a synthetic witness key.
- **Precommit writes while DB locks are held:** the lock window is bounded by the witness timeout; a real-network
  timeout value has to be qualified.
- **Unconfirmed witness after a timeout following CAS:** global HOLD (as in OPS-06B). An authenticated manual
  reconciliation procedure is NOT designed.
- **Real GitHub edit/delete semantics** (`updated_at`, deleted comments, repository-admin power) are not verified. The
  LAB store emulates them.
- **PostgreSQL 18.7 qualification** of the whole flow, including C8B.
