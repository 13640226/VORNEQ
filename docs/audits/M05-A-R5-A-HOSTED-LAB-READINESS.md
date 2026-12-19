# M05-A-R5-A — Hosted LAB readiness evidence registration

Date: 2026-12-19 (UTC evidence snapshot).  
Scope: LAB-only positive synthetic database readiness and candidate identity. This is not a product-release authorization.

## Immutable identities

| Record | Value |
|---|---|
| Audited candidate SHA | `6f8c668c9b4100ef36e784e4e4aeb66e42d2b6fd` |
| Candidate tree SHA | `b246521a4a476076282e4ae9e7cc6cb2b6643ae5` |
| Canonical blob SHA | `66af4772b6be60c32d34953005d5f3583bc56d65` |
| Workflow commit SHA | `797d525b3d39cb3ae283f214419fd39f64d0ed31` |
| Workflow branch | `lab/m05-a-r5-a-hosted-evidence` |
| Run / attempt | [50548570146](https://github.com/13640226/VORNEQ/actions/runs/50548570146) / 1 |
| Job | 155972235800 |
| Artifact | 17333767832 (1,247 bytes) |
| Archive SHA-256 | `1da11feaed3c62afc0b70a1f0497904ae2785abf6ea0a29694e2d86338576b5a` |
| Local verification record SHA-256 | `6eb4728ca97866c24f43d852fb921a65b010caf8e1bf0a1f59d640bd39c75793` |

## Verified results

- Run and job completed successfully.
- Candidate commit, tree, canonical blob and SHA-256 matched the audited values.
- Isolated synthetic PostgreSQL 18.7 baseline: successful positive commit/rollback readback; durability configuration recorded enabled.
- No published ports; container network mode none in the recorded baseline.
- ZIP downloaded, independently recomputed SHA-256 matched GitHub's published digest; both declared member digests matched.
- Raw ZIP and verification record preserved separately in the owner's Library; GitHub artifact expiry reported as 2026-12-26 22:34:53 UTC.

## Qualification boundary

| Gate | State |
|---|---|
| Hosted LAB readiness | PASS |
| Evidence byte integrity | PASS |
| Exact-candidate R3 semantic assertions | NOT QUALIFIED (0/55) |
| Exact-candidate P0 semantic assertions | NOT QUALIFIED (0/10) |
| Independent external attestation | NOT VERIFIED |
| Authoritative operational HOLD readback | NOT RUN |
| Release decision | NO_GO |

The candidate application code and dedicated semantic assertion suite were not executed by this readiness job. The synthetic baseline cannot be promoted into application or security qualification. This documentation commit does not alter the workflow, Candidate, Main, deployment settings or runtime. No merge/deploy authorization is issued. LIVE_RELEASE_HOLD policy remains preserved, with operational readback pending.
