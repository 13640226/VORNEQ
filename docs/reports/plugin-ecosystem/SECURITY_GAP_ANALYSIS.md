# VORNEQ Plugin Ecosystem — Security Gap Analysis

**Date:** 2026-12-26  
**Source baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Status:** PARTIAL — application source and Render metadata inspected; live PostgreSQL catalog verification blocked.

## 1. Security conclusion

The existing AI text path has meaningful controls: Django authentication/session middleware, CSRF protection, environment/feature flags, actor allowlists, SHA-bound release policy, a shared prepaid ledger and a per-SDK-call ledger reservation check.

Those controls govern existing AI provider calls. They do not constitute a plugin permission engine and do not authorize remote MCP tools.

## 2. Authentication and authorization evidence

### Django request authentication

Source configuration includes:
- `django.contrib.auth`, sessions and messages;
- SessionMiddleware;
- CSRF middleware;
- AuthenticationMiddleware;
- django-allauth account middleware;
- django-allauth authentication backend;
- django-axes lockout middleware.

The inspected AI POST endpoints apply `csrf_protect` and require `request.user.is_authenticated`.

### Staging AI

`apps/ai_core/staging_policy.py` requires:
- staging environment;
- DEBUG disabled;
- explicit feature flags;
- expected Render Staging service ID;
- exact SHA release authorization;
- valid owner authorization reference;
- approved model match;
- provider credential presence;
- valid actor allowlist;
- actor authenticated, active, staff and superuser.

### Production AI

`apps/ai_core/production_policy.py` requires:
- Production environment and DEBUG disabled;
- separate Production AI flag;
- request recovery enabled;
- emergency stop absent;
- expected Production Render service ID;
- exact authorized SHA;
- owner authorization reference;
- approved model and provider credential;
- shared prepaid ledger availability.

The Production actor policy defaults in source to `allowlist`, with an explicit `authenticated` alternative. The live environment value was not read; do not assume which policy is configured.

### Paid provider call boundary

The text provider is constructed through `paid_provider.py` and hosted calls are wrapped in the budgeted provider path. `openai_responses.py` calls `require_authorized_paid_call("text")` before SDK contact. This is financial/provider authorization, not authorization for a user to invoke an external tool.

## 3. Data ownership and tenant isolation

The inspected AI Core models use owner references:
- `AIConversation.owner`;
- `AIChatJob.owner`;
- attachments derive ownership from conversation owner;
- memory records have an owner and optional conversation;
- the conversation repository filters queries by authenticated owner.

Provider resolution defines supported scope as `user` only and rejects organization scope in the inspected tests.

This supports application-level owner isolation in those code paths. It does not establish:
- PostgreSQL RLS enabled/forced;
- role separation;
- effective grants;
- cross-tenant database isolation;
- isolation for future plugin connected accounts.

## 4. PostgreSQL verification — BLOCKED

Render lists Production, Staging and AI Ledger PostgreSQL 18 instances as available. Their IP allowlists are empty. The Render read-only SQL connector rejected all three connections because its source IPs are not allowlisted.

No allowlist change was made. No SQL statement ran. Therefore live:
- roles and role memberships;
- table ownership;
- grants and effective privileges;
- RLS table flags and policies;
- schema/table/column counts;
- migration history

remain **BLOCKED**, not VERIFIED.

Source models/migrations are static source evidence only and cannot replace live catalog inspection.

## 5. Plugin-specific security gaps

| Control | Status | Required evidence before remote MCP |
|---|---|---|
| Independent tool authorization | NOT FOUND IN INSPECTED PATH | Permission decision enforced outside model output |
| Approved server identity | UNKNOWN | Administrator-controlled immutable endpoint identity |
| Outbound allowlisting | UNKNOWN | Explicit egress allowlist |
| SSRF protection | UNKNOWN | Private/link-local/loopback/reserved address denial; redirect and DNS-rebinding protection |
| MCP server authentication | UNKNOWN | Authenticated TLS endpoint and trust model |
| User OAuth token storage | UNKNOWN | Approved encrypted persistence, tenant binding and key custody |
| Refresh/revocation/deletion | UNKNOWN | Lifecycle contract and evidence |
| Input schema validation | PARTIAL | Strict per-tool JSON schema and pre-dispatch validation |
| Output schema/size validation | PARTIAL | Strict schema, byte cap and malformed response rejection |
| Prompt injection from tool output | UNKNOWN | Treat output as untrusted data; adversarial tests |
| Invocation audit | UNKNOWN | Unique ID, actor, tenant, server, tool, decision, timing, outcome |
| Rate/concurrency limits | PARTIAL | Per-user/server/tool quotas |
| Idempotency/replay | UNKNOWN for tools | Read-only MVP; no side-effecting tools |
| Secret-safe logging | PARTIAL | Existing provider logs are bounded; tool outputs require separate checks |
| Cross-tenant denial | BLOCKED | Live identity and DB-role negative tests |

## 6. Render operational evidence

Observed service metadata:
- Staging Web and Production Web are not suspended and have Auto Deploy disabled.
- Image Worker is not suspended and has Auto Deploy disabled.
- Privacy Purge Cron is not suspended and has Auto Deploy disabled.
- Web services accept inbound traffic from `0.0.0.0/0`; endpoint authentication remains essential.
- Production and Staging web deployments report the same main SHA `c999077...`.
- Image Worker reports live deployment SHA `5798560...`, older than main.
- Privacy Purge Cron deployment reports SHA `49ef295...`.

A failed Production deploy with non-zero exit was observed on 2026-12-25 20:15 UTC, followed by a successful Production deployment on 2026-12-26 05:27 UTC. This historical failure must remain in the incident/evidence review; the later success does not erase it.

## 7. Unresolved operational anomaly

The Privacy Purge Cron service metadata reports schedule `17 3 * * *`, but Render events/logs show repeated successful executions on 2026-12-26 at approximately 05:37, 05:42, 05:48 and 05:55 UTC, in addition to an earlier run at 03:17 UTC.

The observed logs identify command `python manage.py privacy_purge`, release `49ef295...`, and zero counts for conversations, memories, sign-in records, sessions and accounts in the sampled 05:37–05:55 runs.

The cause of the mismatch is UNKNOWN. It may reflect manual invocations or a schedule/control-plane discrepancy. Do not change the schedule, suspend the job or alter its configuration under this assignment. Owner operations review is required.

## 8. Primary security gate status

| Gate | Status | Reason |
|---|---|---|
| G01 DB role separation | BLOCKED | Read-only SQL connector cannot reach DBs; allowlist empty |
| G02 Tenant isolation / RLS | BLOCKED | Live RLS and effective-role tests unavailable |
| G03 Historical requirements | UNKNOWN | Original authoritative 25-item register not reconciled here |
| G04 RTO/RPO | UNKNOWN | No witnessed restore measurement in this discovery |
| G05 Independent trust root | UNKNOWN | External anchor not independently verified |
| G06 C02 / SC_07 / GOV_BREACH_01 | REPORTED | Prior reports only; authoritative closure evidence not inspected |
| G07 P0-A VeraCrypt drift | REPORTED | Prior reports only; root-cause evidence not revalidated |
| G08 Production stability | UNKNOWN | Only a limited 24-hour metrics/events window inspected; not a qualified seven-day review |

## 9. Recommendation

Do not implement plugins, connect real OAuth accounts, add remote MCP endpoints or create database migrations. First obtain authorized live database catalog evidence through an already approved internal route, investigate the cron execution anomaly and reconcile the existing high-priority governance gates.


## Historical database risk context — REPORTED

A prior 2026-10-27 conversation summary reported that the Production connection role `vorneq_production_db_user` could create in public and owned all 80/80 then-counted tables. The raw transcript is not preserved and the observation is stale. Render metadata now lists a different Production databaseUser label, `vorneq_prod_app_rot_20261225`, but that metadata is not a PostgreSQL role inventory. Do not treat either name as proof of the current role or privileges.

A separate 2026-11-16 user-provided Render Shell snapshot reported `transaction_read_only=on` and zero AI migration/table counts for a narrow C02 check; no migration was executed. This does not establish current schema state.

These are historical REPORTED signals only. G01/G02 remain BLOCKED pending current catalog and effective-role evidence.
