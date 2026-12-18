# R3-D — Deterministic native revocation races and bound transaction reconciliation (LAB initial qualification)
Parent PR #872: f7887ca24f50f2e7c5eb3e329969b160be1e14bd; tree 6a7e55da09e361a1fda4ca450169c6eee30079fb.
Exact parent seven workflows SUCCESS from GitHub: CI 49942470163; R3C 49942470277;
R3B 49942470254; R2A 49942470143; security 49942470183; backup 49942470134;
quality 49942470189. These are parent results, not candidate results.

## Native design
Forward-only disposable PG18.7 (full durability, prepared transactions off), fresh
R3-C reference rows only; refuse any preexisting evidence or replay. Extend
the existing immutable authorization with full xid8, never a parallel journal.
The bridge allocates the top-level transaction XID before witness reservation,
binds it into the signed synthetic observation context and irrevocable signed
witness proof, then registers the immutable native attempt in a different
transaction while the exact XID is in progress. The admission transaction
must be the same top-level XID. No new operation, takeover, retry, rearm or
release on any ambiguous or negatively resolved result. Existing revocation
and intent lock ordering retained. Full receipt seal now includes attempt_xid.
No legacy xid-less registration. Only narrow reader may inspect attempt
through the authority API. SQL trusts the LAB ingest bridge for authentication;
SQL alone does not verify the external signatures. Role passwords are synthetic
fixtures, not independent operational trust credentials.

Readback checks exact op, auth, comment, SHA, dual digests, epoch, actual
database system identity, XID, reservation head and proof. External anchor and
offline witness are checked before and after the read, including the original
reservation head. PostgreSQL pg_xact_status(xid8) reports retained status of
recent transactions; it may return NULL for old state. See PostgreSQL 18 docs:
https://www.postgresql.org/docs/18/functions-info.html section 9.27.8.
- COMMITTED: exact bound xid committed + recomputed receipt chain, matching
  admission event + generation. Not a deployment result.
- NOT_COMMITTED: exact bound xid aborted **and** no operation/receipt/generation
  change in the one-shot slot. Burn remains; no retry.
- IN_PROGRESS: exact bound xid active and no visible local operation.
- UNKNOWN: mismatched authority/attempt, unavailable status/network, or
  committed xid without matching receipt. Fail closed. Never infer absence
  from application_name or missing receipt alone.
The readback does not mutate or complete the external checkpoint. The ordinary
synthetic success fixture completes it only after exact initial receipt check.
Reconciliation is bounded and returns UNKNOWN/HOLD on unavailable evidence.
This slice retains an in-memory immutable attempt descriptor in the observing
coordinator for executor-death tests. It does NOT prove independent coordinator
restart recovery, durable hosted descriptor storage or restore-resistant
authority identity. R3-E must qualify a truly independent anchor and restore
protection. No implication of live GitHub authentication or cross-system
atomicity. The ACK fault proxy is loopback-only inside disposable internal
network, targets fixed private LAB DB, suppresses the server CommandComplete
COMMIT frame before it reaches libpq.

## Exact scenario identity / correspondence to original R3-A matrix
All scenario names below are proposed executable CI matrix identities; PASS
requires new candidate logs, not historical assertions.
| Matrix job | R3-A IDs / exact expected result |
|---|---|
| revoke_wins_admit | 21,23: observed lock wait, revoke first; exact XID aborted, no consume |
| admit_wins_revoke | 23,25: observed lock wait, admission first; release-before-intent with sealed stop |
| revoke_wins_intent | 22,23: observed lock wait, intent denied; consumed ID stays burned |
| intent_wins_revoke | 24,25: observed lock wait, simulated intent first; RECONCILIATION_REQUIRED, sealed stop |
| lost_ack | 26,27,29,30: actual server COMMIT response suppressed; client exception and exact committed receipt; no retry |
| death_before_commit | 26,28,31: SIGKILL executor before commit; aborted XID and no receipt; burned |
| death_after_commit | 27,32: SIGKILL executor after commit acknowledged locally, before external completion; not lost ACK |
| disconnect_before_commit | 28,30: real backend termination before COMMIT, authoritative aborted XID, no retry |
| lock_timeout | 46: observed waiter and SQLSTATE 55P03; rollback, no mutation |
| deadlock | 45: privileged fixture induces inverted locks, actual 40P01, one victim and exact outcome, no retry |
| adversarial | 09,18,19,29,37,38,40,42,43,48,49,50,53,55 (partial): exact readback substitutions; runtime ACL, no xid replay, default-off/hosted refusal, deployment descriptor rejected by existing typed paid guard, committed xid without receipt UNKNOWN |
Every job asserts negative egress and pinned version/durability; no published
DB ports; prior R3C matrix and R3B receipt/constraint pipeline rerun independently.
One slot per fresh isolated database; no destructive rollback other than CI
disposable resource cleanup. No inflated count: reference IDs indicate
coverage relationships; not all assertions of each ID qualified here.
Outstanding R3-D qualification: receipt tamper/corruption fixture, full malicious
search_path and composite FK substitution rerun on evolved schema, deterministic
freshness under lock delay, different-service/concurrent independent slots
(current singleton intentionally cannot model), real PostgreSQL shutdown/crash
recovery and retained barrier, aged-XID expiry and coordinator restart durable
descriptor. Typed paid-to-deploy negative test and full 55-row evidence mapping
remain incomplete; actual restore/independent anchor R3-E, full unified R3-F.
No operational qualification claim, no production migration.
LIVE_RELEASE_HOLD=PRESERVED; LIVE_TRIGGER=DISABLED; PAID_PROVIDER_CALLS=FORBIDDEN;
PRODUCTION_MIGRATION=FORBIDDEN; DEPLOY_AUTHORIZATION=NONE; MERGE_AUTHORIZATION=NONE.
