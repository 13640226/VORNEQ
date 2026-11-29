# OPS-02 External Release Anchor — isolated protocol rehearsal

Base: 2aeeba07e78fdd36b29d059e863ea0ce78902a95.
No remote anchor branch, GitHub writes, Render calls, hosted DB changes or release trigger.

## Protocol
- A dedicated, synthetic Ed25519 witness key signs canonical, domain-separated
  checkpoints. Each binds the staging image worker service, sequence, prior
  checkpoint hash, authorization ID, SHA, epoch and evidence digest. Genesis
  (0), permanent reservation (1), and completion (2) are the only legal states.
- Witness and external anchor use distinct SQLite journals; FULL synchronous
  commit, BEGIN IMMEDIATE and exact compare-and-append serialize admission.
  Witness commits first, then anchor. Both chains/signatures must agree before
  a transition. A failure between commits burns the reservation, with no reset,
  reconciliation or retry path. This is not a distributed atomic transaction.
- No PostgreSQL write happens until the anchor reservation is committed and
  checked. Existing disposable PG18 fixtures write the witness and receipt
  stores. Only a matching receipt in both permits a completion checkpoint.
  All successful results explicitly retain LIVE HOLD.
- Missing/corrupt state, invalid signature, chain/sequence drift, stale
  checkpoint, competing authorization and different completion binding refuse.
  No implicit bootstrap when a journal is missing.

## Rehearsal
Two isolated PostgreSQL 18.7 containers use the existing hosted-lab schema,
roles and restricted writers. Back up both before consumption; perform one
successful competing authorization; verify signed sequence 0/1/2. Restore
both schemas transactionally using actual pg_dump/pg_restore and check that
the independent checkpoint journals still block old, competing and fresh
authorization IDs. Unit tests cover rollback of either journal, missing
witness, signature tampering, valid signatures with a broken predecessor or
sequence gap, append-only SQL guards, process restart/reopen and an interrupted
witness-to-anchor commit. The PG integration also restores the stale signed
anchor journal after both database restores and checks three further denials
while the simulated offline witness retains its committed history.
Test storage and keys are disposable.

## Required CI coverage
The existing required worker-hosted-integration (3.14) job retains all
previous stages and additionally executes the anchor unit suite on a networkless
container, then a fresh pair of digest-pinned PostgreSQL 18.7 containers on
a separate internal network. Python 3.14.3 and the existing hash-pinned CI
wheels are reused; the code and wheel mounts remain read-only, with UID 1001,
all capabilities dropped and no Docker socket or provider credentials.
The temporary state mount models the anchor and offline witness only.
Both pre-consumption dumps are checksummed and restored transactionally.
The required job fails if either prior hosted checks or any new anchor
phase fails. No new required-context name or ruleset change is needed.
All four disposable DB containers and both networks are cleaned by the
always-run step; the synthetic key/state directory is runner-temporary.

## Boundary and limitations
This is a local simulation of the external GitHub anchor and the offline
witness, not a GitHub integration or physical/offline hardware witness.
The two SQLite files are on one test host; the private key is in the
simulated witness directory, and the trusted public key in the anchor
directory. The test orchestrator can access both. Real independent trust
domains, out-of-band public-key pinning, protected signing, separately
controlled retention and durable external monotonic state are still required.
A coordinated rollback of both SQLite journals to their original valid
genesis (or compromise of all trust domains) is outside the protection
proved here. Do not equate signed history alone with an immutable anchor.
GitHub branch protection alone cannot protect against privileged settings
changes. A future adapter must enforce authenticated readback, CAS and
independent offline witness freshness, refuse unknown outcomes, and never
expose credentials or raw receipts in the public repository. No operational
key or service is provisioned. Hosted HBA, backup-domain independence,
platform-enforced restart barrier and runtime evidence remain unverified.
The original hard startup hold and trigger-disabled CLI remain unchanged.
