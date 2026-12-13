# OPS-02 Operational External Anchor — Git receive-side lab

Base: 184f33c797b5a89d6c1578e1d06ded0d7d9126d5.
No GitHub anchor branch or App created. No networked adapter, release trigger,
Render change, real signing key, live database operation or migration.

## Implemented boundary
- Real disposable bare Git repository, local file transport only. One dedicated
  ref, receive-side object checks, deletion/non-fast-forward denial and a
  pre-receive hook. Exactly one linear signed checkpoint append per push;
  reject unrelated refs, extra tree entries, multiple updates, oversized
  records, bad signatures and broken predecessor/sequence.
- Pin the Ed25519 public key hash outside the Git tree. The signer directory
  and SQLite witness journal are outside Git; the synthetic key is 0600,
  directory 0700, absent from checkpoint trees. No private key in commit
  payloads. SQLite transaction commits the reservation before a Git append.
- Two independent Git clients compete for a ref from the same expected parent.
  Native receive-pack ref locking plus parent checking implements local CAS.
  Require a newly accepted ref update and exact readback. An up-to-date
  response is not a new grant. No automatic retry after uncertain results.
- Read and verify complete signed history and compare it with the independent
  witness journal. Either side rolled back alone, missing key or witness,
  substituted public key, and a crash between reservation and append fail closed.
- Sequence 0/1/2 models one release slot only, not a general rolling ledger.
  The lab never turns a successful append into a deploy permission.

## Required CI and regression gate
The existing worker-hosted-integration (3.14) required check includes an
additional networkless step using the same digest-pinned Python 3.14.3 image.
No prior PostgreSQL/restore step or dependency control is removed. The Git
anchor suite uses only standard-library modules, Git and OpenSSL already in
that image; UID 1001, dropped capabilities, read-only source and no Docker
socket are retained. The entry point rejects egress and ResourceWarning
rather than hiding SQLite leaks. LabJournal and tamper-test SQLite connections
are explicitly closed after transaction completion. Regression includes stale
expected heads, extra tree entries, missing/substituted key, symlink/hardlink,
directory ownership/mode restrictions, ref rollback and competing writes.
These checks do not protect against a malicious administrator of the lab host.

## GitHub operational design (not provisioned)
Use a dedicated non-main ref or separately governed repository. Bind a
separately pinned repository ID, ref, expected genesis and public key identity.
Prevent deletion, non-fast-forward updates and nonlinear history; enforce
separately controlled writer identity and policy fingerprint. Keep main's 13
required checks and existing zero-bypass ruleset untouched. GitHub rulesets
are not arbitrary custom receive hooks. Evaluate precise effective rules,
available plan features and actor authorization before selecting the writer.
Do not add a blanket bypass for the anchor writer. Any restricted-update rule
exception would require separate scoped design and owner approval.

Candidate CAS API: GraphQL createCommitOnBranch with expectedHeadOid; verify
the actual returned commit, parent, exact payload, signatures and fresh remote
ref/readback. GitHub commit signing is distinct from the independent Ed25519
checkpoint signature. Do not equate API success with a release authorization.
An ambiguous response burns the reservation; no retry or repair path.
No real API mutation has been implemented or exercised.

Public documentation:
https://docs.github.com/en/graphql/reference/commits
https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets

## Trust separation still required
The local bare repository and simulated offline journal live in one temporary
directory on one test host and share the test UID. File modes and key pins
are not physical isolation or protection from that host administrator.
A future signer must use a separate administrative/storage domain, protected
non-exportable signing capability if available, separately pinned trust roots,
and non-rollbackable or independently retained monotonic state. Require fresh
offline witness evidence and authenticated runtime observations before any
admission. Coordinated rollback of all trust domains or compromise of the
signer is not solved by signatures. A valid old signature is not fresh
authorization. Receipt/witness DB restore anti-replay is covered by the prior
lab; this rehearsal tests Git-specific protection and does not rerun PG restore.
Never publish secrets or receipt contents in the public VORNEQ repository.
No live HBA fence, restart barrier, recovery authorization, or trusted runtime
evidence is inferred. LIVE RELEASE HOLD is unconditional and unchanged.
