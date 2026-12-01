# OPS-06B2A — GitHub observer transport candidate

Status: candidate; hosted execution remains NO-GO.
Stacked on PR #803 at b415bc68bab09c7fc10a69bb65e147c1317b818f.
Do not merge this stacked PR into its temporary base; after #803 merges,
retarget/rebase to main, recheck CI and obtain a fresh owner merge grant.

## Implemented boundary

scripts/ops06b_github_transport_candidate.py supplies a read-only HTTPS
client and an exact two-file GraphQL CAS input builder. Tests use synthetic
responses, no credentials or network. No GitHub mutation transport, key
minting, CLI, real grant, DDL, deploy or recovery entrypoint is provided.

Fixed HTTPS hostname, certificate/hostname verification, bounded timeout and
body, fixed GET paths, no redirects, no retry, reject pagination rather than
accept incomplete observations, reject duplicate JSON keys and nonfinite
values. Token is passed in memory; no environment access or logging.
Separate private repository identity, one-repository installation scope,
branch/ref agreement before and after observation, inherited ruleset
listing/details, visible bypass actors and effective rules are acquired.
The application repository named VORNEQ is explicitly denied.

The collector returns OBSERVATION_ONLY_NOT_AUTHORIZATION. A classic
protection 404 is ambiguous. Raw ruleset visibility is not equivalent to
policy acceptance. Neither token shape nor installation repository scope
proves App identity, permissions, expiry or exclusive writer confinement.
No evidence was collected from an actual anchor repository in this change.
The CAS builder only constructs expectedHeadOid and exactly two additions;
it does not verify signature or authorize execution.

## Required operational gates (not satisfied)

1. Owner explicitly authorizes a dedicated private anchor repository and
   separately governed trust domain; no reuse of the application repo.
2. Establish independent writer and observer GitHub Apps/installations,
   pin actual identities and authenticate issuance, exact repo/permission
   scope, expiry and key custody. Avoid general-purpose PATs.
3. Review full effective and inherited rules, bypass, classic protection,
   collaborator/admin privileges and writer confinement. Define exact
   policy and deny unknown/incomplete observations, not just missing rules.
4. Verify actual commit ancestry, tree/blob modes/content, signature and
   pinned genesis; implement authenticated complete history/readback.
5. Connect durable multi-grant witness to the real CAS, enforce global
   unique release/comment identities, exact manifest, signed outcome and
   independent nonrollback state. Do not retry uncertain writes.
6. Rehearse on an explicitly authorized disposable external anchor with
   synthetic grants only before contemplating a live migration release.
7. Fresh backup and restore, actual write barrier, exact schema plan, separate
   shared-ledger review, independently authorized migration then deploy.

No live mutation or key creation under this PR. No new dependency. Existing
offline CI adds the transport contract tests to its previous 85-test floor.
C02 hard stop and LIVE_RELEASE_HOLD unchanged.

References:
- https://docs.github.com/en/graphql/reference/commits
- https://docs.github.com/en/rest/repos/rules
- https://docs.github.com/en/rest/apps/installations
