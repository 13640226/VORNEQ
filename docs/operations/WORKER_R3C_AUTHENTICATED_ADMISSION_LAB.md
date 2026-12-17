# R3-C — authenticated governance / witness-first native LAB

Parent qualified draft PR #872: f51738d7d8cff7e2091efef81c056d1256b36cc9.
Parent tree: b5868214da311fcd11ed06eb3ddf47601923c0e0.
Parent exact-head Actions: 49938558890 / 49938558750 / 49938558717 / 49938558757 / 49938559161 / 49938558888 (success snapshot). These are **not** R3-C results.

## Scope and trust boundary
One synthetic, irreversible slot per disposable authority. Reuse existing
worker_release_governance, 03A observer validation, 03B observation fixture,
Ed25519 external anchor and native vdeploy tables, dual digests, receipt seal
and reader. No Django application, new financial authority or live adapter.
HMAC observer keys in fixtures and SQLite witness/anchor on a single runner
are synthetic, NOT proof of independent hosted observation. SQL trusts the
restricted ingest bridge to authenticate the external proof; a compromised
ingest role or signer can assert forged provenance. SQL enforces field/epoch/
operation binding and ACLs, not cross-domain signatures. LAB credentials are
fixtures, not independent production secrets. The stage must not be enabled
in a hosted environment.

## Ordering and failure contract
Authenticate two signed observations (canonical owner/CI/SHA/digest,
freshness, quiescence and actual synthetic cluster ID / epoch / reserved op).
Commit offline witness then anchor CAS. Read both heads; only then register
immutable native authorization and evidence in a separate committed transaction.
Revalidate before admission and hold on stale or divergent observations.
Admission locks service, authorization, generation, inserts operation/receipt
atomically. Stable op and singleton slot are constraints, not retry tokens.
Verify exact native receipt and reservation then complete external checkpoint.
A lost or failed call, divergent anchor, or uncertain commit MUST HOLD; there
is no automated retry/rearm or absence-based NOT_COMMITTED. R3-D must qualify
unknown commit and durable cross-process reconciliation. External checkpoint
completion is a separate commit and does not prove atomicity with PostgreSQL.

Revocation uses authenticated synthetic GitHub observation; only its committed
DB record is the local linearization point. Same service -> authorization ->
operation lock ordering as admission/intent. Before admission: burn reservation.
After admission before intent: RELEASED_NOT_SENT (authorization remains burned).
After intent: RECONCILIATION_REQUIRED, stop requested, barrier retained, no
actual send or cancellation. External GitHub changes not yet observed are not
instantaneously effective; this LAB is not a solution to cross-system TOCTOU.
Intent is a synthetic record only. No provider, financial or live effects.

## P0 / qualification boundaries
- P0 identity/CI: exact parent success above; new candidate CI pending.
- P0 provenance: canonical governance + authenticated synthetic observers;
  no claim of live GitHub authentication.
- P0 witness-first: no PG authorization/consumption before anchor reservation;
  interruption must burn the witness slot, no retry.
- P0 atomicity: local admission and receipt one transaction; explicit split
  transaction from external reservation/checkpoint (no distributed atomicity).
- P0 revocation: one lock order, stage-specific fail-closed results.
- P0 receipt/fencing: immutable reserved op, dual digest, sealed event snapshot,
  generation and composite FK; existing legacy API disabled.
- P0 unknown commit: HOLD only; R3-D tests/reconciliation undecided.
- P0 restore: local epoch/system identifier plus existing signed witness;
  independent non-rollbackable hosted anchor and restore-fault campaign open.
- P0 isolation: pinned PG18.7/full durability, internal network, no published
  port, restricted roles, no provider/live pathways; separate financial gate
  unchanged. No operational financial isolation qualification implied.
- P0 default-off/qualification: no production changes; no auto release, merge
  or deploy; final adversarial matrix, crash/recovery and product regression
  qualification remain R3-D/E/F.

Matrix workflow: four fresh disposable environments, each with forged observer,
wrong context/owner, stale/future evidence, unknown paid work, ACL and negative
egress checks. Separate orderings for revocation before admission, before intent,
after intent; witness interruption. These are sequential forced boundary
orderings, NOT deterministic concurrent race tests. Exact test identity uses
R3C_PASS markers and matrix scenario names. No R3-C PASS until executed logs.
No benchmark or full adversarial matrix qualification claimed.

LIVE_RELEASE_HOLD=PRESERVED; LIVE_TRIGGER=DISABLED; PAID_PROVIDER_CALLS=FORBIDDEN;
PRODUCTION_MIGRATION=FORBIDDEN; DEPLOY_AUTHORIZATION=NONE; MERGE_AUTHORIZATION=NONE.
