# VORNEQ Plugin Ecosystem — Phase 0 Final Report and Claude / DeepSeek Handoff

**Document ID:** VORNEQ-PLUGIN-ECOSYSTEM-PHASE-0-FINAL-REPORT-20261226  
**Date:** 2026-12-26  
**Repository:** `13640226/VORNEQ`  
**Source baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Review PR:** #930 — Draft / Open  
**Scope:** Read-only GitHub, source and Render discovery; documentation-only outputs  
**Implementation authorization:** NOT GRANTED  
**Database/migration authorization:** NOT GRANTED  
**Production/deployment authorization:** NOT GRANTED

---

## 1. Executive verdict

**Phase 0 status: PARTIAL — NOT COMPLETE.**

The GitHub source review and Render control-plane discovery were completed to the extent allowed by available tools. The current AI Core text-provider path was traced sufficiently to establish that the inspected Responses API adapter does not expose model tools: all inspected text generation/streaming requests use `tools=[]`, the OpenAI text provider does not advertise `TOOL_CALLING`, and the resolver's current scope is user-only.

Authentication and paid-provider controls exist for current AI functionality. They are not a plugin authorization engine.

The Render service and deployment inventory was observed. Production and Staging web services are live on the current main SHA, while the Image Worker and Privacy Purge Cron run older commits. An unresolved mismatch exists between the Cron's configured daily schedule and repeated executions shown in logs.

The PostgreSQL catalog inspection is **BLOCKED**: Production, Staging and AI Ledger databases have empty IP allowlists, and the read-only Render SQL connector cannot connect. No network setting was changed. Consequently, live role separation, table ownership, grants, RLS and migration state remain unverified.

**Decision:** Continue read-only evidence collection and documentation. Do not start Phase 2, add MCP code, create plugin tables, connect OAuth accounts, change Render configuration or deploy.

## 2. Repository and PR baseline

- Main SHA: `c999077fd3d563b1d20c6d404c217f1f7b908fdd`.
- PR #930 is open and Draft.
- Initial PR contained one documentation file; its branch was one commit ahead and zero behind main at the comparison observation.
- No submitted PR reviews or inline review threads were returned.
- Security Audit and Backup Restore Rehearsal workflows reported success.
- CI and Global Quality Verification were still in progress at the last job observation; some optional jobs were skipped.

PR #930 must remain Draft/Open for owner review. No merge was performed.

## 3. Existing AI Core architecture

The inspected request flow is:

1. Django routes the request under `/api/ai/v1/`.
2. AI endpoint checks environment/feature flags and authenticated actor.
3. Input size, JSON and CSRF controls apply.
4. Retrieval and question policy run.
5. Hosted paid-provider flow requires shared prepaid ledger availability.
6. `BudgetedProvider` wraps the paid text provider.
7. `OpenAIResponsesProvider` sends the request and parses a structured answer.
8. Local response/citation validation runs before the HTTP response.

This is not a tool execution loop.

### Tool-calling conclusion

- `Capability.TOOL_CALLING` exists as a vocabulary entry.
- OpenAI text provider advertises Text Generation and Streaming, not Tool Calling.
- `ModelSpec.tool_calling_supported` defaults to false.
- The inspected `generate_knowledge`, `stream_knowledge` and `generate` request paths use `tools=[]`.
- Targeted code searches did not locate an MCP client/server adapter, tool-call parser or generic tool dispatcher.

Status: **NOT IMPLEMENTED IN THE INSPECTED AI CORE EXECUTION PATHS**. Do not extend the architecture based on the enum name alone.

## 4. Authentication and authorization

Source evidence confirms:
- Django session authentication middleware;
- CSRF middleware;
- django-allauth account middleware/backend;
- authenticated AI endpoints;
- strict Staging actor policy (authenticated, active, staff, superuser and allowlisted);
- separate Production feature/actor/release policy;
- SHA-bound service release authorization;
- a paid-provider ledger reservation required before SDK contact.

The Production actor policy defaults in source to allowlist, but the actual live configuration value was not read.

The provider resolution scope is `user` only. Organization scope is rejected in the inspected code/tests. This is not a qualified multi-tenant plugin model.

## 5. Database and identity findings

Source models show user-owned AI conversations, messages, jobs, attachments and memory records. The AI Ledger has separate models and a separate database alias/router.

Render metadata confirms:
- Production PostgreSQL 18 instance available;
- Staging PostgreSQL 18 instance available;
- separate AI Ledger PostgreSQL 18 instance available;
- DR restore database available;
- three staging copies suspended.

**Live catalog verification BLOCKED** because the IP allowlists are empty. The read-only connector rejected all three relevant database connections. No SQL was executed and no allowlist change was made.

Therefore the following remain BLOCKED:
- database roles and memberships;
- relation ownership;
- grants/effective privileges;
- RLS flags/policies and runtime behavior;
- exact live table/column/constraint/index counts;
- live migration history.

Static models and migration files are not proof of live database state.

## 6. Render and operational findings

| Service | Latest observed deployment | Status |
|---|---|---|
| Staging Web | `c999077fd3d563b1d20c6d404c217f1f7b908fdd` | LIVE |
| Production Web | `c999077fd3d563b1d20c6d404c217f1f7b908fdd` | LIVE |
| Image Worker | `579856048e86c8fe462f3fccac185f8c83262309` | LIVE |
| Privacy Purge Cron | `49ef2953776714a19498c5ba87c41d51ffc470e7` | LIVE |

Auto Deploy was OFF for all four services.

A Production deployment failed on 2026-12-25 20:15 UTC with a non-zero exit; a later deployment on 2026-12-26 05:27 UTC succeeded. The later success does not erase the earlier event.

### Cron anomaly — owner attention required

Render service metadata reports the Privacy Purge Cron schedule as `17 3 * * *`. Events/logs show successful executions around 05:37, 05:42, 05:48 and 05:55 UTC on 2026-12-26, in addition to an earlier run around 03:17 UTC.

The sampled logs show:
- command: `python manage.py privacy_purge`;
- release marker: `49ef295...`;
- sampled purge counts: conversations 0, memories 0, sign-in records 0, sessions 0, accounts 0.

The cause of repeated execution is UNKNOWN. It may be manual triggering or a schedule/control-plane mismatch. Do not change the schedule or suspend the job in this assignment. Owner operations review should determine why the observed frequency differs from the configured schedule.

### Worker parity

The Image Worker is live on a SHA from 2026-12-16, while both web services run main SHA `c999077...`. This is a verified deployment identity difference, not proof of worker failure. Its code compatibility and release-hold posture require a separate owner-approved worker review.

### Health and telemetry limits

A 24-hour Render metrics window was observed. Web and worker instances were present, CPU/memory telemetry was returned, and DB connection counts were low. HTTP request metrics included 200, 401 and 404 responses. No HTTP latency series was returned. Health-path request logs were empty in the sampled interval and the available web fetch could not access the health URLs.

Render deployment state LIVE is not equivalent to verified application health. G08 remains UNKNOWN.

## 7. Security gate matrix

| Gate | Status | Current evidence / blocker | Blocks multi-tenant execution? |
|---|---|---|---|
| G01 DB role separation | BLOCKED | No live catalog access | YES |
| G02 Tenant isolation / RLS | BLOCKED | No live RLS/role tests | YES |
| G03 Historical requirements | UNKNOWN | Original 25-item source register not reconciled | Depends on affected scope |
| G04 RTO/RPO | UNKNOWN | No witnessed restore measurement in this pass | Production/data-bearing use |
| G05 Independent trust root | UNKNOWN | External anchor not independently verified | Production trust claims |
| G06 C02 / SC_07 / GOV_BREACH_01 | REPORTED | Prior reports only | Blocks affected high-risk scope until resolved/accepted |
| G07 P0-A VeraCrypt drift | REPORTED | Prior reports only | Depends on impact and evidence integrity |
| G08 Production stability | UNKNOWN | Limited 24-hour telemetry only; no seven-day review | Production readiness |

No gate is marked PASS or ACCEPTED_RISK based solely on documentation.

## 8. Required remaining Phase 0 work

1. Obtain live DB catalog evidence through an already authorized internal access route. Do not change Render IP allowlists without separate authorization.
2. Reconcile all DB roles, owners, memberships, grants and RLS using the actual application identities.
3. Verify current environment/feature/actor policy values without disclosing secrets.
4. Investigate the Privacy Purge Cron execution-frequency mismatch.
5. Review the Image Worker SHA divergence and establish its intended release/hold state.
6. Obtain authoritative backup/restore, RTO/RPO and external trust-anchor evidence.
7. Reconcile the original 25 historical requirements and the reported C02, SC_07, GOV_BREACH_01 and P0-A findings.
8. Complete full repository/tree and branch-protection/ruleset discovery if still required by the owner.

## 9. Phase 1 and Phase 2 decision

Phase 1 remains **CONDITIONAL GO for documentation only**, but the final architecture decision should wait for the missing DB/identity evidence and owner review of the Cron/Worker findings.

Phase 2 remains **NO-GO / NOT AUTHORIZED**.

No implementation code, migrations, new database entities, live OAuth, real connected accounts, external MCP execution, paid provider calls, merges or deployments are authorized.

## 10. Owner decisions required

- Confirm whether the Cron's repeated invocations are intentional or an operational anomaly requiring a separate remediation task.
- Confirm whether the Image Worker is intentionally held on SHA `5798560...` or requires a separately authorized parity review.
- Provide/authorize an existing read-only database access path; do not modify network allowlists as part of this discovery.
- Decide whether the remaining historical security/operations gates are to be independently reconciled in a separate read-only workstream.
- Review PR #930 and the seven discovery documents before approving Phase 1 architecture.

## 11. Claude / DeepSeek review instructions

Treat this report and its linked discovery files as evidence-bounded. Do not promote UNKNOWN/BLOCKED to VERIFIED. Do not infer database/RLS state from Django models or migrations. Do not infer health from Render's LIVE deploy status. Do not interpret TOOL_CALLING enum presence as an implemented tool-calling path.

Independent reviewers should:
1. challenge the source-level tool-calling conclusion against the exact cited paths;
2. validate the authentication and actor-policy interpretation;
3. assess the Cron schedule/log discrepancy and Worker SHA divergence without proposing unauthorized mutations;
4. review the DB access blocker and specify a read-only evidence collection method;
5. return a gate-by-gate assessment with exact evidence and remaining uncertainty.

## 12. Final recommendation

**CONDITIONAL GO:** continue read-only discovery and documentation.

**NO-GO:** plugin implementation, MCP connector execution, database changes, migrations, production credentials, production deployment and release changes.

`LIVE_RELEASE_HOLD = PRESERVED`  
`DATABASE_GO = NO`  
`MIGRATION_GO = NO`  
`IMPLEMENTATION_GO = NO`  
`PRODUCTION_GO = NO`

Phase 0 is **PARTIAL**, not complete. The project must remain fail-closed until blocked evidence is obtained and separately reviewed.


## Historical database context — REPORTED, not current

Earlier conversations contain a 2026-10-27 read-only inspection summary reporting `vorneq_production_db_user`, `CAN_CREATE_IN_PUBLIC=True`, and 80 of 80 tables owned by that role. The raw transcript was not preserved, and this result predates the current Render metadata's databaseUser label `vorneq_prod_app_rot_20261225`. A separate user-provided 2026-11-16 Render Shell snapshot reported a read-only transaction and zero AI migration/table counts for a narrow C02 check; it did not perform a migration or full catalog inventory.

These historical results are **REPORTED only**. They are not current evidence and must not be used to claim that the current role still owns all tables or retains create privileges. They make fresh role/ownership/grant verification more important. G01 and G02 remain BLOCKED.


## PR #930 merge-authorization status

A previously inspected PR head (`4324c21dd4cd7cf435c856c331b24f45846c7ccd`) had `merge-authorization=failure`. The current head (`e1b729e8f007e2ce421dfaef3dc689a0de821ce4`) returned no combined status contexts at the latest read; CI, Security Audit, Backup Restore and Global Quality runs were queued, while the Worker baseline job was skipped. The PR remains Draft. The checked-in `scripts/merge_authorization.py` explicitly publishes failure for a Draft PR (`draft PR is not merge-ready`) before evaluating owner SHA-bound authorization. Therefore a failure on a future status evaluation while Draft is expected fail-closed behavior, not an application test failure. The PR remains unmerged and Draft.
