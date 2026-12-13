# AI-10-01: Model limits and safe input policy consolidation

Base: 54603aa6c1a7938cf988680b18543d8d14081b3a. Development only; no
live authorization, deployment, migration, environment or paid-provider change.

## Scope and evidence

The central model policy already exists in model_limits.py. A valid configured
policy can already admit more than 200 characters. Keep the existing legacy
200-character/2048-byte compatibility limit when widened input is not authorized;
do not infer a live model's context window or enable a paid route.

The repository-wide call-site audit used git grep: gateway.validate, global_router,
chat_page, global/conversation/streaming views, grounded and general-knowledge
engines, chat_jobs, context, output budget, OpenAI Responses provider and
ai_gateway_report. Explicit Phase A/B legacy routes retain their policy.

PR #712 implements an older bounded pilot; its production opt-in and
ledger/recovery prerequisites are already represented by the central policy.
PR #744 is an older registry proposal; replacing current provider_resolution
with its branch implementation would drop newer checks. Neither is merged or
closed by this PR. No multi-provider expansion is in scope.

## Contract

- One source for legacy numeric limits; explicitly diagnose missing input budget
  and disabled registry models using existing operator diagnostics.
- Preserve the existing bounded pilot for small windows and its provider-side
  context checks, including Stage 2 HTTP 413 before reservation. Preserve
  diagnostic conflicts when the pilot is selected. Legacy/pilot policy is
  not proof that a paid request is authorized or that a model is available.
  Full consolidation of context enforcement across non-Stage-2 pilot routes
  is a separate follow-up; this PR does not widen that compatibility path.
- Preserve the existing opt-in, ledger, recovery, authorization, emergency stop,
  output, request-size, citation and provider constraints.
- Check character and UTF-8 byte limits both before and after screening at
  provider boundaries. Queued jobs revalidate against current policy before
  provider construction or reservation correlation; do not silently truncate.
- API message-size errors retain error/reason/status and limit_chars; the new
  limit_utf8_bytes field is additive and is distinct from HTTP body limit_bytes.
  The existing composer already counts UTF-8 bytes for widened input.
- No new settings, dependencies, database changes or worker release changes.

## Verification and rollback

Use existing offline input/output, model-policy, context, provider, streaming,
job and production rendering regressions. Add tests for policy drift, byte
boundary/redaction expansion, missing input configuration and disabled model;
retain the existing small-window pilot regression.
The official CI matrix must pass before any later merge authorization.
Revert this PR to roll back code; no schema or live data rollback is required.
