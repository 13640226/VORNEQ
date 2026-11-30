# AI-10-03F — Production readiness and independent restore witness rehearsal

Base: 850388b2ae8663bd35eaff2beae9074aac7bd72e (PR #795).
Status: PUBLIC EVIDENCE REVIEWED / DISPOSABLE LAB ONLY / LIVE DISABLED.

## Public model and price snapshot (reviewed 2026-11-30)

First-party Claude API: claude-sonnet-5-5, published context 1M tokens and
max output 128K. Standard USD per million tokens: input 2, output 10,
5-minute cache writes 2.50, 1-hour cache writes 4, cache reads 0.10.
Sources:
- https://platform.claude.com/docs/en/models/sonnet-5-5/overview
- https://platform.claude.com/docs/en/about-claude/pricing

The price snapshot is not a commercial contract, project access check,
approved token estimator or tariff provisioning. The candidate model has
adaptive thinking; the existing text-only fixture codec is NOT proven
compatible with actual upstream requests/responses, thinking, new fields,
refusals or fallback billing. No real API call, token count or credential
inspection. The illustrative integer base-only calculation cannot authorize
a reservation. Exclude tools, cache, batch, premium modes, discounts, taxes
and fallback from any future initial pilot unless separately supported.
Verify current account price, model access and all billable categories before
issuing an approved operational tariff. Never convert fixture rates to live.

## Privacy and legal review

- https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
  Standard first-party commercial API inputs/outputs deleted within 30 days,
  with exceptions for longer-retention features, different agreements,
  usage-policy enforcement and legal obligations.
- https://trust.anthropic.com/faq
  Commercial content not used for training by default; feedback or explicit
  opt-in can change that.
- https://www.anthropic.com/legal
  Commercial Terms (listed 2025-06-17) and DPA (listed 2025-02-24), including
  EU SCCs, are available. Verify the actual agreement and service-specific
  terms for the VORNEQ legal entity and workspace.
- https://privacy.claude.com/en/articles/15425996-data-retention-practices-for-covered-models
  Covered-model retention rules may supersede ZDR; verify eligibility rather
  than assume a zero-retention contract or European-only processing.

No DPA acceptance, jurisdiction assessment, residency or ZDR verification
was performed for the project. Before customer data: document purpose,
lawful basis, data minimization, processor/subprocessor and transfer terms,
retention/deletion, user notice and rights, incident process and data
classification. Block sensitive content until separately reviewed. Do not
log prompts, responses, keys or provider error bodies in financial evidence.
Journal uses pseudonymous IDs/digests and financial metadata, not anonymous
data; access and retention still require governance. Only synthetic content
is used in these tests. No claim of GDPR compliance.

## Restore witness design and authorization

Existing OPS-02 worker external/operational/GitHub anchor labs were reviewed:
their domain, witness binding and fixed phase count are worker-specific.
Reuse the witness-first / CAS / signed append-only pattern, not the worker
authorization or key. New provider-specific domain and separate account
identity. No existing runtime paths changed. No migration.
The local-only VORNEQ_PROVIDER_RESTORE_WITNESS_LAB mode is catalogued as
informational tooling; parity snapshots report presence only. Do not set it
in Render or either hosted environment. The disposable PostgreSQL guard
remains mandatory independently of the mode.

A fixture identity pins journal UUID, account UUID, full-reserve lifetime cap
and Ed25519 public key. Two independent local SQLite files are created only
by explicit exclusive bootstrap, never opened with implicit creation. They
are outside both PostgreSQL DBs. Both histories must agree and signatures,
sequence and prior digest are checked. The witness commits first, the anchor
then compare-and-appends; any disagreement/missing store blocks. One pending
burn at a time; terminal state is signed only after matching actual ledger
receipt and totals. No retry, reset or re-credit. Full worst-case amount is
charged against independent cumulative fixture cap, even on known settlement.

The wrapper checks the prior signed HTTPS fixture grant, burns a slot, then
calls the existing loopback HTTPS dispatch (which revalidates the signed grant,
consumes the PostgreSQL receipt and settles). No external host can be called.
No result escapes until the terminal journal is acknowledged. A crash or
failed commit leaves a burned pending slot and blocks later dispatch. Before
any further burn, previously signed terminal receipts must match the current
database and all non-reserved receipts must be witnessed; account totals must
match rows. Reconstructing the pre-dispatch PostgreSQL snapshot cannot reuse
the old UUID or substitute a new UUID. If only one journal is also restored,
the pair disagrees. Test snapshots use actual PostgreSQL temporary tables and
transactional reconstruction of the provider account/receipt rows, not a
full cluster pg_restore. The old fixture paths remain deliberately unanchored
and cannot authorize live billing.

## Production HOLD

Both local journals live under a trusted test operator. A privileged operator
can replace both with a matching old history, steal the signer, or bypass the
wrapper. A signed chain alone does not detect joint rollback. The fixture
does not provide independent real infrastructure, cross-host consensus,
production key custody, full backup restoration, reconciliation workflow, or
an externally trusted head. No production trust root or paid grant exists.
Before enabling: provision an independent protected append-only CAS service
outside all restore domains, immutable pinned external identity/head, offline
witness and least-privilege writer/observer; run actual double-DB restore and
outage drills. Bind environment, release SHA, provider account/project,
commercial tariff snapshot, expiry, actor and exact request to a signed
operational grant, verified runtime identity and durable pre-dispatch
anchor; ensure no alternate paid path. Independently validate the commercial
contract and privacy checklist, funding, actual protocol and deployment
approval. All these project-specific blockers remain closed. No paid
requests, settings or Render changes. LIVE_RELEASE_HOLD remains unchanged.
