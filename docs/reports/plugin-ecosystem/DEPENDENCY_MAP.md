# VORNEQ Plugin Ecosystem — Dependency Map

**Date:** 2026-12-26  
**Baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Status:** PARTIAL — source and Render metadata mapped; live DB catalog and environment-variable values not inspected.

## 1. Current AI text path dependencies

| Component | Depends on | Purpose / boundary |
|---|---|---|
| AI HTTP endpoints | Django URL routing, session auth, CSRF, environment settings | Authenticated request entry |
| AI Core orchestration | question validation, public retrieval, prompt safety, answer schemas | Grounded answer pipeline |
| Provider registry/resolution | provider/model metadata, feature flags, actor/environment context | Provider eligibility metadata; not execution permission |
| Paid provider construction | provider policy, environment detection, ledger availability | Sole construction boundary for paid text provider |
| Budgeted provider | shared prepaid ledger reservation/settlement | Financial authorization and accounting |
| OpenAI Responses adapter | OpenAI SDK, server-side API key, bounded timeout/output, no retries | External text generation; inspected requests use no tools |
| AI Ledger | separate DB alias, router, PostgreSQL ledger database | Durable prepaid budget and call reservation |
| Conversation repository | Django auth user and owner-bound AI conversation records | Per-user conversation ownership |
| Memory subsystem | auth user, consent and memory records | Per-user memory storage |

## 2. Current protocol/integration findings

- No MCP client SDK/dependency or MCP adapter was found in targeted source searches.
- No model tool-call dispatch path was found in the inspected AI Core source.
- Provider registry includes a `TOOL_CALLING` capability label, but the OpenAI text provider does not advertise it.
- `openai_responses.py` sends `tools=[]` for structured generation and streaming.
- Platform app capability discovery is read-only and descriptive; it does not execute providers or grant cross-app permissions.
- No verified OAuth connected-account store or remote MCP endpoint allowlist was found in the inspected scope.

## 3. Database topology

### Source-level configuration

`config/settings.py`:
- default DB is parsed from `DATABASE_URL`;
- a distinct `ai_ledger` DB alias is configured from `VORNEQ_AI_LEDGER_DATABASE_URL`;
- `apps.ai_ledger.router.AILedgerRouter` routes the ledger app to its configured alias.

### Render database inventory observed

| Render resource | Database | Status | PostgreSQL | Disk |
|---|---|---|---|---:|
| `vorneq-production-db` | `vorneq_production_db` | available | 18 | 15 GB |
| `vorneq-staging-db` | `vorneq_staging_db_9i8v` | available | 18 | 1 GB |
| `vorneq-ai-ledger` | `vorneq_ai_ledger` | available | 18 | 1 GB |
| `vorneq-dr-restore` | `vorneq_dr_restore` | available | 18 | 1 GB |
| `vorneq-staging-db-copy` | staging copy | suspended | 18 | 1 GB |
| `vorneq-staging-db-copy-2` | staging copy | suspended | 18 | 1 GB |
| `vorneq-staging-db-copy-3` | staging copy | suspended | 18 | 1 GB |

All listed databases showed no read replicas and no high-availability setting in the returned metadata. The live schema/roles could not be queried because the IP allowlists were empty. No network allowlist was changed.

## 4. Render service topology observed

| Service | Resource ID | Runtime type | Auto Deploy | Latest observed live SHA |
|---|---|---|---|---|
| `vorneq-staging` | `srv-dbm7dvc9v7es7393g70g` | Web | OFF | `c999077fd3d563b1d20c6d404c217f1f7b908fdd` |
| `VORNEQ` / `samankherad-staging-v2` | `srv-dadn07eq1p3s73eccau0` | Web | OFF | `c999077fd3d563b1d20c6d404c217f1f7b908fdd` |
| `vorneq-staging-image-worker` | `srv-dc0gruuk1f9s739482p0` | Background Worker | OFF | `579856048e86c8fe462f3fccac185f8c83262309` |
| `vorneq-conversations-purge` | `crn-dcmnss2vcj2c73b3vtlg` | Cron Job | OFF | `49ef2953776714a19498c5ba87c41d51ffc470e7` |

Web service build commands use dedicated staging/production build scripts. The image worker runs `manage.py run_image_jobs --loop`. The purge cron runs `python manage.py privacy_purge`.

## 5. Operational dependencies and observations

- Staging and Production Web latest deploys both use main SHA `c999077...`.
- Production had one observed failed deploy at 2026-12-25 20:15 UTC (non-zero exit), followed by successful deploy at 2026-12-26 05:27 UTC.
- Worker is live on a SHA from 2026-12-16; current parity with main is not established.
- Purge Cron reports schedule `17 3 * * *`, but logs show repeated successful runs about every 5–7 minutes in the 05:37–05:55 UTC sample. Cause is UNKNOWN.
- Sampled purge logs at 05:37, 05:42, 05:48 and 05:55 UTC report zero conversations, memories, sign-in records, sessions and accounts purged.
- A 24-hour metrics window showed one instance for Staging Web, Production Web and Worker. Peak sampled memory was approximately 195 MB for Staging Web, 268 MB for Production Web and 86 MB for Worker. Metrics are operational telemetry, not health/security qualification.
- Database active-connection metrics in the same window were low (Production 0–2, Staging 1, AI Ledger 0–1). This does not prove role correctness or database health.
- HTTP request metrics include 200 responses and small counts of 401/404 responses. No HTTP latency series was returned.
- Request-log filtering for `/health/` returned no matching records in the sampled interval; direct health endpoint access through the available web fetch was unavailable. Runtime health is therefore UNKNOWN.

## 6. Future MCP dependencies (not currently provisioned)

A remote MCP proof of concept would add dependencies on:
- maintained MCP client SDK;
- one isolated synthetic MCP server;
- approved endpoint identity/configuration;
- restricted outbound network path;
- strict schema and response-size validation;
- bounded timeout/concurrency policy;
- test fixtures and negative authorization tests;
- invocation audit and correlation IDs.

No new database entity or external service should be assumed until discovery and an owner-approved architecture decision establish a concrete need.
