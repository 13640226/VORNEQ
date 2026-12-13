# OPS-02 GitHub Protected Anchor Adapter — offline contract lab

Base: 40b0c1d25ca97522985d9a5a8d4fddcbd568457f.
No real API transport, credential, repository, branch, ruleset or GitHub App
is provisioned by this module. Only synthetic fixture IDs are accepted.
The live release hard hold is unchanged.

## Reservation protocol

1. Read normalized fixture evidence through the simulated observer.
   Compare the exact repository identity, ref, effective ruleset, absence of
   bypass and writer/observer scope against a fixed reviewed lab policy.
   Missing, unknown or different evidence is HOLD.
2. Validate the pinned genesis, linear commit ancestry, exact checkpoint
   tree, Ed25519 signatures, monotonic sequence and external witness history.
   The simulated commit-verification flag is not an authenticated GitHub
   signature attestation. The fixture OIDs are synthetic, not Git object hashes.
3. Commit the one-use reservation in the simulated offline witness first.
   Re-read policy and the expected head before constructing one
   createCommitOnBranch-shaped input. Only the two checkpoint files may
   appear, with base64 encoded contents and expectedHeadOid.
4. Execute one fixture CAS under a lock. Verify the returned commit,
   freshly observed ref, parent, exact payload, policy and witness readback.
   A timeout or disagreement is HOLD and does not permit retry, even if the
   write might have succeeded. No completion or deployment is implemented.

## Required CI coverage

The existing worker-hosted-integration (3.14) required job retains all prior
PostgreSQL and Git tests, and includes the adapter suite in the same digest-
pinned, networkless Python 3.14.3 regression container. No new required context,
dependency, credential or live API is needed. The strict runner requires at
least 70 tests, no failures or skips and zero ResourceWarning. Additional tests
cover pre-write policy drift, a competing head after observation, extra
mutation paths and deletion attempts, signed but mismatched readback,
offline witness rollback, observer scope, and malformed history. Real API
normalization, authorization and atomicity are not established by this fixture.

## Operational prerequisites (not yet satisfied)

- Use a dedicated separately governed repository, not a branch alone as a
  security boundary. Pin the repository ID, ref, genesis, signer and
  effective policy in a trust domain independent of the writer.
- GitHub documents createCommitOnBranch with expectedHeadOid; installation
  tokens can be restricted to repositories and permissions. Contents write
  is repository-scoped, not branch-scoped. The sample writer has only
  contents write and metadata read; the separate observer has read-only
  administration, contents and metadata. No administration write or token
  is required or created in this lab.
- A real adapter must independently authenticate actual installation,
  token scope/expiry, actor, complete effective rules (including inherited
  and classic protections), and current repository/branch identities.
  Pagination, errors, incomplete visibility, and unknown rules must deny.
  The lab compares normalized observations; it does not fetch or normalize
  actual GitHub REST/GraphQL responses.
- Rulesets with deletion/non-fast-forward/linear-history/signature rules do
  not by themselves guarantee a single permitted writer or validate arbitrary
  signed checkpoint content. GitHub restrict-updates can require a bypass
  actor; this lab does not request or grant any bypass. Establish actual
  writer confinement with independently governed repository access before
  proposing provisioning. Do not weaken main's existing 13 required checks.
- Verify API response and fresh authenticated readback, including the complete
  exact tree and GitHub commit identity/verification, separately from
  checkpoint Ed25519 verification. Re-read effective rules; acknowledge
  observation-to-write race and administrator changes are not atomically
  excluded by expectedHeadOid alone. Independent witness remains necessary.
- The lab uses synthetic keys and SQLite witness on one host. It cannot
  prove physical separation, non-exportable signing, or resistance to
  coordinated rollback of all trust domains. No hosted HBA, trusted runtime
  evidence, restart barrier, or live migration authorization is established.

References:
https://docs.github.com/en/graphql/reference/commits
https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets
https://docs.github.com/en/rest/apps/installations
