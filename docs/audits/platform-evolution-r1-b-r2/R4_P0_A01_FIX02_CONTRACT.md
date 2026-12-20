# R4-P0-A01-FIX02 — Design proposal, not implementation
Baseline finding: 629ecfbd706b36cb5ea69bc4e5b7097dcd6313e5.
Existing r3c_single_slot remains enforced. New isolated LAB schema only after review.

## Authority contract
Multiple immutable authorization records per epoch/service/environment; unique owner comment, authorization ID and operation ID remain mandatory. Registration never grants dispatch or changes generation. Separate append-only reservation/consumption/revocation history from the single mutable barrier projection. Each authorization binds candidate, epoch, database identity, evidence, witness, XID and expiry.
Barrier key: epoch/service/environment. States FREE, HELD, RECONCILIATION_REQUIRED, RELEASED. Generation monotonic, never reset within epoch. Unknown outcomes retain barrier. No destructive release.
Admission: restricted SECURITY DEFINER with fixed search_path, explicit ACL; lock barrier first then authorization; validate freshness, revocation, exact transaction and witness; require free or authoritatively released barrier; atomically consume authorization, increment generation, append operation and receipt. Failure rolls back all changes. No provider dispatch.
Release: exact operation and generation, authoritative terminal evidence, authenticated release authority, append receipt before state change in same transaction. Unknown or post-intent unresolved outcome cannot release. Old generation cannot mutate new barrier. Receipt chain serialized, full canonical versioned hash; no UPDATE/DELETE/TRUNCATE by runtime roles.
Witness synthetic only; no claim of independent external trust or distributed atomicity.

## Native acceptance matrix
T01 B positive on fresh DB.
T02 A and B register with distinct comments, operations, XIDs and witnesses; A admitted, B denied specifically by barrier; unchanged generation and receipts.
T03 simultaneous admissions with deterministic lock observation; one winner only.
T04 unauthorized, stale-generation and unknown-outcome release denied.
T05 authoritative terminal release retains history; B or fresh valid authorization admitted at generation 2 using valid current transaction and witness; stale A mutation denied.
T06 receipt hash independently recomputed, chain and old receipt unchanged.
T07 runtime DML, truncate, role escalation and malicious search_path denied.
T08 crash/rollback and lost acknowledgement retain fencing; no new-ID retry.
T09 migration replay cannot reset authority; synthetic isolated PG18.7 and negative egress.
T10 all 11 historical scenarios and both P0 controls on exact candidate; report individual results.
No test execution or schema implementation claimed by this document.

LIVE_RELEASE_HOLD = PRESERVED
FINANCIAL_OPERATIONAL_HOLD = PRESERVED
RELEASE_GATE = NO_GO
