# VORNEQ Plugin Ecosystem — Current Architecture Map

**Date:** 2026-12-26  
**Source baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Status:** PARTIAL — source architecture traced for the AI Core request/provider/identity path; runtime DB and secret configuration values remain unavailable.

## 1. Current AI request path

The source-supported text path is:

```text
Authenticated Django request
        |
        v
Django URL routing: /api/ai/v1/
        |
        +--> ask / ask-grounded / ask-global
        |
        v
Environment + feature flag + actor policy
        |
        v
Input validation + CSRF + request limits
        |
        v
Public-source retrieval / question routing
        |
        v
Paid text preparation and shared ledger gate
        |
        v
BudgetedProvider
        |
        v
OpenAI Responses adapter
        |
        v
Structured response validation / citation validation
        |
        v
HTTP response
```

This is a grounded text-generation path. It is not a tool invocation pipeline.

### Relevant source boundaries

- `apps/ai_core/views.py`: offline/public Phase A endpoint.
- `apps/ai_core/views_phase_b.py`: opt-in development/Staging grounded endpoint.
- `apps/ai_core/views_global.py`: global AI endpoint with distinct Production policy.
- `apps/ai_core/engine/grounded.py` and global orchestration: retrieval, provider call and answer validation.
- `apps/ai_core/paid_provider.py`: paid provider construction boundary.
- `apps/ai_core/budgeted_provider.py`: ledger-bound provider wrapper (referenced by paid-provider architecture).
- `apps/ai_core/providers/openai_responses.py`: external text provider adapter.
- `apps/ai_ledger/call_authorization.py`: per-call authorization context.
- `apps/ai_ledger/service.py`: durable budget/ledger service.

## 2. Tool-calling state

**VERIFIED for the inspected current text provider:** the OpenAI Responses adapter sends `tools=[]` for structured generation and streaming. The provider registry contains a `TOOL_CALLING` enum value, but the OpenAI text provider advertises only Text Generation and Streaming. `ModelSpec.tool_calling_supported` defaults to false.

No model-tool schema handoff, model tool-call parser, generic tool dispatcher, MCP client, MCP transport or tool-result loop was identified in the inspected source paths or targeted searches.

Therefore:
- model capability metadata is not tool execution;
- app capability declarations are not permissions;
- provider resolution is not execution authorization;
- no plugin should be wired directly into the current provider path.

## 3. Authentication and actor context

The source configuration includes:
- Django authentication app and session framework;
- SessionMiddleware;
- CSRF middleware;
- AuthenticationMiddleware;
- django-allauth account middleware and authentication backend;
- Django Axes lockout middleware.

The inspected AI POST endpoints apply CSRF protection and require authenticated actors.

Staging AI actor policy requires authenticated, active, staff, superuser status and membership in the configured user-ID allowlist. Production has a separate actor policy; its source default is allowlist, with an explicit authenticated-user policy alternative. The actual configured environment values were not read.

## 4. Authorization and paid provider controls

Production AI availability is guarded by source-level checks for:
- Production environment and DEBUG disabled;
- separate Production feature flag;
- request recovery enabled;
- emergency stop absent;
- exact Render production service identity;
- exact SHA-bound release authorization;
- owner authorization reference format;
- approved model match;
- provider credential presence;
- shared prepaid ledger availability.

The provider adapter independently requires an active ledger reservation before constructing/using the SDK client. This is a paid-provider control, not a tool permission engine.

The provider resolver currently limits its scope to `user`; organization/project scope is rejected in the inspected resolver.

## 5. Existing identity and owner-bound data

The inspected source models include:
- `AIConversation`: foreign-key owner using `settings.AUTH_USER_MODEL`;
- `AIMessage`: belongs to a conversation;
- `AIChatJob`: owner-bound and may reference conversation/messages;
- `AIConversationAttachment`: ownership derives from conversation owner;
- `MemoryConsent`: one-to-one user relation;
- `MemoryRecord`: owner relation and optional conversation relation;
- `UserProfile`: presentation profile related to the configured auth user;
- AI Ledger models: budget accounts, reservations, usage and tariff data.

The conversation repository requires an authenticated owner and filters conversation queries by that owner. This is application-level owner scoping. It does not prove PostgreSQL RLS or multi-tenant organization isolation.

## 6. Database topology from source and Render metadata

Source configuration defines:
- default database from `DATABASE_URL`;
- separate `ai_ledger` alias from `VORNEQ_AI_LEDGER_DATABASE_URL`;
- `AILedgerRouter` for the ledger app.

Render metadata exposes Production PostgreSQL, Staging PostgreSQL and a separate AI Ledger PostgreSQL instance, plus a DR restore database and several suspended staging copies. All relevant instances report PostgreSQL 18. The live catalogs could not be queried because the database IP allowlists are empty and Render's read-only SQL connector is outside those allowlists.

The source schema and migration files are not proof that those migrations are present in each live database.

## 7. Render topology observed

| Resource | Current observation |
|---|---|
| Staging Web | `vorneq-staging`, service `srv-dbm7dvc9v7es7393g70g`, latest live SHA `c999077...` |
| Production Web | `VORNEQ`, service `srv-dadn07eq1p3s73eccau0`, latest live SHA `c999077...` |
| Image Worker | `vorneq-staging-image-worker`, service `srv-dc0gruuk1f9s739482p0`, latest live SHA `5798560...` |
| Privacy Purge Cron | `vorneq-conversations-purge`, service `crn-dcmnss2vcj2c73b3vtlg`, deployed SHA `49ef295...` |

All four services had Auto Deploy disabled (`autoDeploy=no`, trigger `off`) in the service metadata read.

Staging and Production web services are public Render web services with inbound IP allowlist `0.0.0.0/0`; endpoint-level authentication and authorization remain necessary.

## 8. Architecture not established

- Live database roles, grants, ownership, RLS and effective privileges;
- exact environment variable values and live feature-flag state;
- actual Production/ Staging actor allowlist values;
- OAuth connected-account storage or revocation mechanism;
- MCP endpoint authentication and egress controls;
- plugin registry, installation lifecycle, tool invocation audit or tool permissions;
- runtime health response and complete incident/backup posture.

## 9. Architecture conclusion

The current architecture is a Django-based, authenticated, owner-scoped AI text and media platform with a separate prepaid ledger and descriptive app-capability registry. The inspected text AI provider does not expose model tools. A future plugin gateway would be a new security boundary and must not be inferred from provider metadata or platform-shell capability discovery.
