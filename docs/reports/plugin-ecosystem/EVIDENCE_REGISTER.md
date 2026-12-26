# VORNEQ Plugin Ecosystem — Evidence Register

**Date:** 2026-12-26  
**Repository:** `13640226/VORNEQ`  
**Source baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Purpose:** Record reproducible primary evidence and preserve UNKNOWN/BLOCKED status.

## Status definitions

- **VERIFIED:** directly observed in primary evidence.
- **REPORTED:** carried from prior reports, not independently revalidated.
- **UNKNOWN:** evidence unavailable or insufficient.
- **BLOCKED:** verification prevented by access or prerequisite.
- **NOT IMPLEMENTED:** absence established by a sufficiently broad documented inspection. A search with no results alone is insufficient.

## Evidence items

| ID | Evidence source | Identity / method | Finding | Status / limitation |
|---|---|---|---|---|
| E-001 | GitHub repository metadata and commit search | `13640226/VORNEQ`, main SHA `c999077fd3d563b1d20c6d404c217f1f7b908fdd` | Main source baseline confirmed | VERIFIED — source tip only |
| E-002 | PR #930 metadata | Draft PR, branch `docs/plugin-ecosystem-independent-review-20261226`, open | PR open, no reviews/threads returned; initial compare 1 ahead/0 behind | VERIFIED at inspection time |
| E-003 | PR file list and patch | `list_pr_changed_filenames` and patch retrieval | Initial PR added one 429-line Markdown file | VERIFIED |
| E-004 | Provider adapter | `apps/ai_core/providers/openai_responses.py`, blob `57927cda35ad74d6d7262aacf62fdfbdf882a163` | Inspected structured generation and streaming paths use `tools=[]` | VERIFIED source observation |
| E-005 | Provider registry | `apps/ai_core/provider_registry.py`, blob `e022d419df1e62e31e22d035a86dc71bdbeb7bac` | TOOL_CALLING enum exists; OpenAI text provider advertises Text Generation and Streaming only | VERIFIED source observation |
| E-006 | Provider resolution | `apps/ai_core/provider_resolution.py`, blob `7aa795389c292d3bf7be06bff75250d0e34cbecd` | Scope set contains `user`; organization scope rejected in inspected tests | VERIFIED source observation |
| E-007 | Staging actor policy | `apps/ai_core/staging_policy.py`, blob `bc9bc1c8544f6ee9750eaff93db504d5292113b0` | Actor must be authenticated, active, staff, superuser and allowlisted | VERIFIED source rule; live env values unknown |
| E-008 | Production policy | `apps/ai_core/production_policy.py`, blob `4d1822fcf248ec04052041e02000234a992792bf` | SHA/service/owner/model/key/recovery/ledger gates | VERIFIED source rule; live env values unknown |
| E-009 | Paid provider and call guard | `paid_provider.py` and `apps/ai_ledger/call_authorization.py` | Hosted text provider requires ledger-bound call authorization | VERIFIED source rule |
| E-010 | Django settings | `config/settings.py`, blob `7e992563a2ab95a736523c51467b911aee7169b3` | Django sessions/auth/CSRF middleware; separate AI ledger DB alias and router | VERIFIED source configuration |
| E-011 | Owner-bound models | `apps/ai_core/models.py`, blob `dbb47d308a6cc5b9d2e309e0d9bef323f1cdb2f7`; `apps/memory/models.py`, blob `6d45c2669c0b9b91370bc545573f689efb5bb9bf` | AI conversation/job and memory records are owner-associated in source | VERIFIED source model design; no live RLS conclusion |
| E-012 | Platform app registry | `apps/platform_shell/registry.py`, blob `be8c29070f17b86de62d47594cb0782e24b45da1` | Capability declarations are descriptive and do not authorize execution | VERIFIED source observation |
| E-013 | Render workspace/service inventory | Render workspace read-only list; service IDs in DEPENDENCY_MAP | 2 Web, 1 Worker and 1 Cron service found in scope; Auto Deploy off | VERIFIED at inspection time |
| E-014 | Render deployments | `list_deploys` and `get_deploy` | Staging/Production Web live on c999077; Worker live on 5798560; Cron deployed on 49ef295 | VERIFIED deployment metadata, not app health |
| E-015 | Render Postgres inventory | Render list/get Postgres | Production, Staging and AI Ledger databases available, PostgreSQL 18 | VERIFIED metadata |
| E-016 | Render SQL access attempt | Read-only `query_render_postgres` against Production, Staging and AI Ledger | All three refused because IP allowlist is empty | BLOCKED — no SQL executed; no network config changed |
| E-017 | Render service events | 2026-12-25 12:00Z to 2026-12-26 12:30Z | Production failed deploy (non-zero exit) then later successful deploy; Staging successful deployment | VERIFIED event history |
| E-018 | Render Cron service metadata/logs | Schedule `17 3 * * *`; logs around 05:37–05:55 UTC | Repeated successful privacy_purge runs about every 5–7 minutes; sampled deletion counters zero | VERIFIED observations; cause UNKNOWN |
| E-019 | Render service metrics | 24-hour window ending 2026-12-26 12:30 UTC | One instance; bounded CPU/memory and low DB connection counts | VERIFIED telemetry; not security/health qualification |
| E-020 | Render request logs / health | `/health/` request-log filter; external health URL fetch | No matching request logs; web fetch inaccessible | UNKNOWN runtime health |
| E-021 | GitHub Actions for PR head | Run IDs `51949359437`, `51949359452`, `51949359468`, `51949359480` | Security Audit and Backup Restore success; CI and Global Quality still in progress at last observation; some jobs skipped | VERIFIED at observation time |
| E-022 | MCP/tool source search | Targeted searches for MCP client/server, tool_calls, tool_choice, execute_tool, dispatch_tool | No matching source results returned | NOT FOUND IN SEARCH SCOPE; not proof of repository-wide absence |
| E-023 | Live DB roles, grants, ownership and RLS | PostgreSQL catalog query blocked by empty IP allowlist | No catalog output available | BLOCKED |
| E-024 | RTO/RPO, independent trust root and governance incidents | No authoritative current evidence obtained in this pass | Status cannot be closed | UNKNOWN / REPORTED per original gate register |

## Reported items carried forward

The previously reported PE-B01–PE-B13 items remain REPORTED/UNKNOWN until each is reconciled with its authoritative source. This discovery does not close the reported database ownership/RLS findings, historical 25 requirements, P0-A VeraCrypt drift, C02/SC_07, GOV_BREACH_01, trust-root, issue-triage, cron release or dependency exception findings.

## Evidence integrity

No production credentials, API keys or environment-variable values were read. No SQL was executed. No database or Render settings were changed. No deployment, migration, test or provider call was initiated for this discovery.


## Historical database evidence from prior conversations — not current verification

| ID | Historical source / date | Previously reported observation | Status / limitation |
|---|---|---|---|
| E-025 | Prior read-only Django/psql inspection, 2026-10-27 | Reported database `vorneq_production_db`, role `vorneq_production_db_user`, `CAN_CREATE_IN_PUBLIC=True`, `OWNED_TABLES=80`, `TOTAL_TABLES=80` | REPORTED — raw transcript not preserved; stale; no current SHA or role inventory |
| E-026 | User-provided Render Shell output, 2026-11-16 | `C02_DB` reported `vorneq_production_db`, `transaction_read_only=on`, `C02_AI_MIGRATIONS=[]`, `C02_AI_TABLE_COUNT=0`, `C02_MIGRATION_GO=False`; no SQL/migration executed | REPORTED historical snapshot — narrow C02 check, not a full schema/role/RLS inventory |

Render metadata in the current discovery lists Production database user `vorneq_prod_app_rot_20261225`. This is a Render resource metadata field, not a `pg_roles` query and not proof of effective application privileges. The historical October role name must not be treated as the current role. The historical evidence increases the priority of current role/ownership verification but does not close G01.


| E-027 | PR head status and `scripts/merge_authorization.py` | Prior inspected head `4324c21dd4cd7cf435c856c331b24f45846c7ccd` had `merge-authorization=failure`; current head `e1b729e8f007e2ce421dfaef3dc689a0de821ce4` returned no combined statuses at the latest read. PR remains Draft. | VERIFIED — the checked-in gate explicitly publishes failure for a Draft PR before evaluating owner comment authorization. Current head check is pending/not yet surfaced; no current failure is claimed. |
