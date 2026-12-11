# Workflow architecture inventory — exact snapshot

Scope: main and FIX05E-R1 parent; read-only inventory. Classification is a routing decision for the new synthetic pilot, not a judgment that all workflows are safe or optimized.

| Existing workflow | Classification / handling |
|---|---|
| ci.yml | Already parallel Python/DB matrix; repeated pinned download/install/copy; keep unchanged, reuse validated dependency design in pilot. |
| security.yml | Security gate; preserve. |
| quality-verification.yml | Independent quality gate; pinned dependency and node_modules preparation; future cache eligibility needs separate audit. |
| backup-restore.yml | Restore verification; isolation and durability preserved. |
| lighthouse-unit-test.yml | Separate browser/unit scope; preserve. |
| ai-staging-sdk-preflight.yml | SDK preflight; no live change. |
| audit-search-index-staging.yml | Staging read/audit; outside synthetic pilot. |
| benchmark-staging.yml | Staging benchmark; outside synthetic pilot. |
| profile-narrow-window-poc.yml | Staging profiling; outside synthetic pilot. |
| profile-search-phases-staging.yml | Staging profiling; outside synthetic pilot. |
| profile-search-tail-staging.yml | Staging profiling; outside synthetic pilot. |
| dr-staging-rehearsal.yml | Recovery/environment authorization; preserve. |
| inspect-database-identity.yml | Operational identity guard; preserve. |
| inspect-production-db-identity.yml | Operational identity guard; preserve. |
| inspect-production-migration-preflight.yml | Live preflight; preserve. |
| inspect-staging-migration-preflight.yml | Live preflight; preserve. |
| inspect-staging-smoke.yml | Operational smoke; preserve. |
| migrate-production-db.yml | Live migration; excluded. |
| migrate-production.yml | Live migration; excluded. |
| migrate-staging.yml | Live migration; excluded. |
| seed-staging.yml | Live data mutation; excluded. |
| deploy.yml | Deployment/authorization; excluded. |
| deploy-watch.yml | Operational watch; excluded. |
| merge-authorization.yml | Owner authorization; preserve. |
| worker-release-preflight.yml | Worker release gate; preserve. |
| music-fix05c-r2-lab.yml | Sequential independent hosted LAB. |
| music-fix05d-lab.yml | Sequential independent hosted LAB. |
| music-fix05e-lab.yml | Sequential independent hosted LAB. |
| music-fix05e-r1-lab.yml | Sequential full qualification; run 48692556103 not modified or cancelled. |

CI and lab source observations: standard hosted runners, digest-pinned images and wheel hash-lock verification in CI; synthetic LAB offline image setup; sequential loops and per-sample source copies in R1. The pilot changes only new scripts and workflow. No automatic changes to live operational workflows, no cache of live data, credentials, backups, logs from real users, or financial ledger states. Other domains (AI/audio/image/financial/D-series) require independent workload adapters and domain-specific equivalence before migration. No claim of full history audit of local-only experiments.
