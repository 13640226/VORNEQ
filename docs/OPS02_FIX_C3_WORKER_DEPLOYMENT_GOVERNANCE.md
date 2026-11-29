# OPS-02 FIX-C3 — Worker release governance candidate

Baseline main: 8251067246daafb41336db2915ae81567b360be9.
Scope: implementation and isolated tests only. No live operations.

## Implemented

- Fixed staging Worker service, no production target. A grant is a single
  unedited owner comment with exact SHA and digest of independently verified
  evidence: `OWNER-AUTH-WORKER-DEPLOY <ID> staging-image-worker srv-dc0gruuk1f9s739482p0 @ <SHA> EVIDENCE <SHA256>`.
  `OWNER-AUTH-WORKER-REVOKE <ID>` permanently invalidates that ID. Multiple
  grants with the same ID are refused; actor and triggering actor must match.
- Evidence binds old deployment and SHA, persistent restart barrier, exact
  same-SHA staging Web service, backup/restore and 0007 schema receipt,
  complete process inventory, closed gates, no running or unknown paid work,
  zero unresolved reservations, auto-deploy off. Freshness: five minutes;
  grant: thirty minutes. These are policy inputs, not operational proof.
- Read-only owner dispatch verifies exact main, protection and strict
  official GitHub checks including Worker dependency parity, and same-SHA
  successful staging deployment receipt. No deployment permissions, secrets,
  Render calls, hook, activation flag, or trigger path. Even when GitHub is
  green, the workflow exits HOLD. No workflow dispatch during this PR.
- SQLite lab journal atomically consumes the grant and singleton service
  slot. Independent connections contend, one wins; restart, crash or unknown
  outcome never releases it. No clear/retry API. This local lab is NOT an
  operational database or a proof of distributed mutual exclusion.
- Hosted recurring execution and dedicated Worker one-shot commands have a
  hard startup HOLD before any queue claim, independent of feature gates.
  Existing local and Web one-shot contracts stay unchanged. Read-only audit
  remains available. Do not deploy this candidate to a Worker.

## Operational prerequisites still HOLD

A separate reviewed integration must establish an authenticated control-plane
source (not an owner assertion or editable JSON) for complete old-process
inventory, a durable external barrier that prevents restarts and every
legacy producer/consumer path, verified deployment identity, and current
Web runtime proof. Neither a queue count nor a cooperative advisory lock
proves an old unfenced Worker has stopped. If the platform cannot provide the
barrier/inventory, no live cutover is permitted.

An independently provisioned durable cross-run receipt store with atomic
consume and singleton fencing must replace the lab journal. A trusted
adapter must re-read grant, revocation, actual old/new identities and barrier
immediately before a single trigger; maintain the barrier through cutover;
handle ambiguous trigger outcomes with HOLD, no automatic retry; and verify
new process, queue and mock E2E before a separate gate-open authorization.
The hard startup HOLD may only be replaced by reviewed trusted admission.
Receipt source, issue location, credentials and recovery policy require
separate owner approval. Do not loosen Web governance or use its hook.

C3 is a tested fail-closed foundation, NOT a completed hosted release path.
0007 migration, old-worker drain, runtime configuration, deploy and paid
activation remain independently authorized future operations.
