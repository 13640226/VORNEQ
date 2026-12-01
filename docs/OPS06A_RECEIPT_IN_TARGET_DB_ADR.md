# OPS-06A / ADR-006 — Receipt in target database

Status: PROPOSED — laboratory review only; hosted execution NO-GO.
Date: 2026-12-01. Reviewed base: f02de8824ff24e709076eab4495acb5619016517.
C02 hard stop and LIVE_RELEASE_HOLD remain unchanged.

## Decision and scope

Prefer the existing target application's audit table for a supplementary
local receipt, with an independently governed, durable external anti-replay
authority. Do not provision Copy 3 solely for this purpose while the alternative
is being validated. This is a proposed architecture, not authority to execute.
Keep Copy 3, its existing data, roles, ACLs and plan unchanged. Render human
support is pending; absence of a documented feature is not proof of impossibility.

The existing AuditEvent (apps/audit/models.py and audit.0001_initial) has a
database UNIQUE event_id UUID. The ORM's append-only guards do not protect
against privileged SQL, restore, or all bulk operations. There is no unique
owner-comment field or unique correlation_id. Use two domain-separated,
deterministic IDs, one for release identity and one for repository/owner-comment
identity; both inserted atomically in one independent transaction. Do not
derive either from mutable payload, SHA, plan or backup. Namespace must be
stable across versions; the external authority additionally enforces globally
unique authorizations across target databases. Bind both records to the full
authenticated manifest and anchor reservation. Never insert one and silently
ignore a conflict on the other. The new tests use synthetic IDs only.
No new migration, role, receipt table or runtime command is proposed here.

## Reviewed evidence and limitations

- OPS-05D local core: advisory lock, independent receipt connection, exact
  plan, table locks and rollback. Existing evidence 82e7f275.
- OPS-05E: owner and signed backup validation, short-lived grant, exact receipt
  set. Evidence 99f58bf3. Hosted entry point deliberately refuses execution.
- OPS-05F: 7c2b1f39, synthetic external CAS before local runner, timeout HOLD,
  rollback and replay after restore, stale public anchor rejection.
- scripts/worker_github_anchor_adapter_lab.py and
  docs/OPS02_GITHUB_PROTECTED_ANCHOR_ADAPTER_LAB.md (PR #788):
  fixture-only transport; no real repository, signer, credential, independent
  witness or complete effective-policy observation is established.
- The previous labs target the older main 06acbdba and three app migrations.
  They are not current artifact attestations. OPS-06A adds only the delta:
  two independent unique receipt identities, plan-independent lock, actual
  four-migration plan on the current code, and survival after DDL rollback.
  See apps/core/tests/test_ops06a_receipt_architecture.py.
- Old backups 00:36Z and 00:50Z have exceeded the earlier two-hour freshness
  proposal. They cannot authorize a live operation now.

## Release boundaries (explicitly separate)

Application schema, default alias, exact ordered candidate plan:
1. ai_core.0007_image_job_lease_recovery
2. ai_core.0008_conversation_selected_model
3. ai_core.0009_conversation_attachment
4. memory.0001_initial

Memory only references ai_core.0003; it need not depend on 0007-0009, but all
four are included in this candidate for the current release. Verify actual
MigrationExecutor graph and existing history afresh before any authorization.
No backwards steps or other migrations are allowed in this candidate.
Memory flags remain OFF. Do not infer safety from flags alone (ORM cascade
and account deletion may reference new tables even when features are off).

Shared ai_ledger.0003_provider_bound_ledger is a separate operation with
Production impact. Its physical tables/triggers and alias must be inspected
separately; default-alias migration history is not proof of ledger DDL.
No changes to ledger, uncertain reservations or existing gates are authorized.
A future deployment still needs explicit ledger compatibility evidence;
the app-only rehearsal does not prove complete deployment readiness.

## Proposed execution protocol (not implemented for hosted use)

1. Verify current source and artifact hashes, target resource/service/database
   identity, live release, full migration graph, authenticated owner comment
   (unedited, exact manifest), signed fresh backup provenance and restore proof.
   Retain the previous grant lifetime at most 15 minutes and backup age at
   most 2 hours as candidate ceilings, not an authorization; do not extend.
2. Establish enforceable application and worker cutover barrier and prevent
   unrelated migration/DDL entry points. An idle observation is insufficient.
   Acquire the fixed target-database advisory lock, not a plan-derived lock.
   Use bounded lock and statement timeouts; establish table-write barriers.
3. Validate complete independently observed anchor history and witness,
   authenticate actual policy, verify signer pin, reserve authorization by
   atomic CAS and authenticated readback. Burn before local receipt and DDL.
   An unavailable, ambiguous or stale anchor means HOLD, never fallback.
4. Insert both local receipts in one independent autocommit SQL statement
   after the fixed lock is acquired and before DDL. Lock the audit table only
   after this independent write to avoid self-deadlock. Validate exact receipt
   set, identity and full binding by readback. A failure burns the external
   grant; no retry or grant replacement until reconciliation.
5. Apply only the authenticated plan in one PostgreSQL transaction; recheck
   transaction identity, exact graph, constraint validity, legacy-data
   preservation (exclude only exact newly inserted receipt IDs), feature
   gates and artifact before commit. No generic migrate or workflow bypass.
6. Read back committed schema and data. Append signed outcome, never overwrite
   consumption. If commit/readback or outcome CAS is uncertain, quarantine
   target across processes and new grants until authenticated reconciliation.
   A new ID alone is NOT permission to resume after uncertain outcome.

## Threat-model delta

| Threat | Local audit receipt + external authority | Residual risk |
| --- | --- | --- |
| Local DDL rollback | independent receipt survives | external grant burned |
| Reused release or comment | both UUID constraints, atomic insert | external global uniqueness required |
| Different concurrent plans | fixed database-wide advisory lock | noncooperating writers need barrier |
| Target restored to pre-consumption backup | external authority rejects | local receipts lost |
| Anchor rollback or malicious writer | independent signed witness must reject | real isolation not proven |
| Compromised DB owner / raw SQL | external authority not controlled by DB | local integrity not absolute |
| CAS timeout / lost commit response | persistent HOLD, reconcile | no automatic retry |
| Coordinated rollback of all trust domains | not solved by either design | independent nonrollback trust needed |

Copy 3 would add defense in depth against target-only restore but creates
role isolation, backup and maintenance obligations. It cannot replace an
independent authority. The alternatives are not proven security-equivalent;
the target-DB option is conditional on the actual threat model and controls.

## Remaining operational acceptance gates (OPS-06B and later)

- Separate governed anchor trust domain, authenticated transport with exact
  expected-head CAS, complete rules/identity/readback, restricted writer and
  independent observer; pinned signer and nonrollback witness, no Gist.
- Durable global consumed-release and consumed-comment indexes, durable
  uncertain-outcome HOLD across process restarts and recovery.
- Trusted fresh backup/restore evidence on exact candidate source and schema.
- Real staging schema/role/identity and receipt retention verification;
  actual worker and application write barrier and safe cutover design.
- Exact app-only plan, independent shared-ledger review, owner-authorized
  scope and release; new isolated tests where evidence changed.
- No live execution until all applicable gates pass and owner issues a new
  explicit one-use migration grant. Deploy authorization remains separate.

This PR may contain docs and disposable tests only. No live migration runner,
real anchor call, key provisioning, live grant consumption, ACL change,
production/ledger change, service purchase, deploy or merge is authorized.
