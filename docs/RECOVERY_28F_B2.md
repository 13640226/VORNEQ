# RECOVERY-28F-B2 — native destination, acknowledgement and rollback LAB candidate

Parent e84916061ed350666f13d083d32c4d3380360624 (PR #820).
Main 39dcbf4e3b0b514b97476b69b72017331614732d.
Parent exact-head CI 49085934875 SUCCESS; PostgreSQL 18.7 (180007) /
Python 3.12: 3847 total, 3823 pass, 24 skip, zero failures/errors;
two supplementary concurrency tests passed. All 11 active matrix/worker
jobs and Security 49085934816, Backup 49085934802, Global 49085934842
succeeded. Existing conditional Chat job skipped.

## Scope

New isolated native Django TransactionTestCase uses the actual 28C/28D
Django financial tables and source intent, destination receipt and
rollback receipt contracts. Existing TransferFixture guards exact
disposable names, private network, PostgreSQL version, synthetic mode,
no Render configuration, no live ledger URL, and durability. Trusted
fixture administrator establishes a source prepared intent/marker using
the historical lab helper; B1 source-prepare SQL is not integrated into
this new end-to-end fixture. Both boundaries use distinct, freshly created
NOLOGIN owners and separate issuer, writer and observer logins. The
disposable source and destination database identities are pinned.

Each database has a protected operation-specific admission function.
Before-state snapshot CAS under source/destination table locks, role,
database, grant, attempt, nonce, exact operation/body, backend PID, top
level transaction xid and wall-clock expiry are checked. Receipt and
consumption commit in the same transaction as the mutation. Direct DML,
sequence use, role assumption and unguarded mutate EXECUTE are revoked.
One admission per operation; any pending grant prevents further issuance.
No attempt replacement or automatic abort is implemented. Rollback of a
transaction leaves the separately committed admission pending and prevents
a new transaction from applying it. This is a conservative HOLD, not a
complete ambiguous-commit reconciliation protocol.

- Destination: require empty local financial inventory; derive the frozen
  destination account policy from the bound original source payload,
  enforce text history shape and cap, insert account, exact history and
  original transfer receipt atomically.
- Source ACK: recheck original source history, account, allocation,
  stored intent, digest, and exact destination policy/history/receipt
  supplied by the trusted LAB issuer. Update only prepared -> completed.
- Rollback: require prior local ACK and completed transfer, exact
  original source state and retained allocation. Check supplied destination
  receipt, immutable baseline rows, policy, finalized additional history,
  conservation and cap. Compute delta in SQL, compare exact plan JSON,
  atomically add rollback marker (only if nonzero), consumed_before and
  original 28D receipt. No automatic release/reactivation.
- Post-commit readback and replay denial are exercised. Historical
  inspection helpers independently calculate expected semantic receipts
  in the positive tests. Serialized payload bytes are issuer-supplied;
  native canonical byte generation is not proven.

13 new native test methods cover full destination/ACK/rollback sequence,
zero delta, wrong database binding, cap, missing remote receipt, changed
remote history, forged plan amount, rollback cap, transaction abort
fencing, DML/sequence/owner/function denial, rollback abort fencing,
foreign writer and local before-state drift. Existing B1, 28C, 28D and
28E tests retained unchanged. Native class is skipped on SQLite.

## Residual limitations and stop conditions

The cross-database readback uses the trusted disposable fixture admin.
SQL binds and checks the supplied remote evidence semantically but cannot
prove its authenticity, freshness or independent commit observation.
There is no Ed25519 verification bridge, independent observer service,
external anchor or recovery receipt authentication in this slice.
A trusted fixture can simulate finalized additional destination text
postings after ACK; this does not authorize an operational settlement
path. No complete source-to-destination B1 integration or actual product
command adapter. Locks are local to each DB; no distributed atomicity or
independent physical failure domains. No crash-injected process tests in
this new slice, only transaction abort; existing historical crash tests
remain. No assertion of malicious administrator resistance, post-apply
durability changes resistance, multi-account or provider/image coverage.
A malicious issuer may fabricate remote evidence. Pending/ambiguous
attempts remain HOLD; no replacement grant and no unsigned recovery.
F01/F02/F03 and F05/F06/F07 are not closed for the complete product.
No changes to Ed25519, live settings, product migrations, workflows,
paid processing, main or deployment. Candidate native tests are not
qualified until actual CI results are verified.

MERGE_QUALIFICATION=HOLD
OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
