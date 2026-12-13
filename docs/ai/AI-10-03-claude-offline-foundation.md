# AI-10-03 — Claude Messages offline wire foundation

Status: offline candidate only; no live adapter, no SDK, no credential, no transport.
Base: 5363288c678f80e92179ccb0707c11097a0eae90 (PR #790).

## Decision (2026-11-30)
Select Claude Messages as a first candidate for a genuinely distinct protocol.
Sources:
- https://platform.claude.com/docs/en/api/overview
- https://platform.claude.com/docs/en/api/messages/create
- https://platform.claude.com/docs/en/models/overview
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/streaming
- https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- https://www.anthropic.com/legal
Alternatives: Gemini (https://ai.google.dev/gemini-api/docs and /pricing);
DeepSeek (https://api-docs.deepseek.com/api/create-chat-completion/ and
https://api-docs.deepseek.com/quick_start/pricing/). Both remain candidates.
No quality or cost benchmark was run. Actual contractual DPA, data residency,
retention configuration, model access and commercial pricing approval remain
NOT_VERIFIED for VORNEQ. No live model approval is implied.

## Audit
Provider registry and resolution do not authorize a paid call. paid_provider
constructs OpenAI by default; BudgetedProvider uses OpenAI-specific builders
for reservation input bytes and effective instructions. Ledger reserve checks
account.model_id (not a provider/model pair); call authorization binds
reservation ID and kind, not provider/model/request digest. Reusing these paths
for a second provider without redesign could misprice or misbind a call.
Do not modify them in this offline slice. Existing OpenAI behavior unchanged.

## Implementation
WirePlan carries exact serialized bytes and explicit pair; no authorization.
TextResult contains text and fixture usage only. Claude non-streaming Messages
codec serializes screened/redacted bounded text and checks model, role, content, stop reason,
response size, strict usage and safe typed errors. No production registry entry,
HTTP route, command, secret, transport, settings, migration or dependency.
The candidate model identifier follows public documentation, not API access.
Limits (200 input bytes, 128 output tokens) are deliberately lab-only; do not
apply to existing chat or infer provider context windows. No automatic fallback.
No grounding or citations are claimed. No real usage or monetary cost is recorded.

## Next separately reviewed slice
- Adopt immutable provider/model-bound request plan and hash exact dispatched
  bytes; account for full protocol overhead and effective instructions.
- Verify model-specific tokenizer/context bounds and pricing including cache,
  reasoning, tools, regions and fallback; prohibit unsupported billing features.
- Bind durable ledger reservation to provider, model, actor, purpose, request
  digest and tariff version; reserve before transport, settle known usage,
  retain uncertain reservations, release only proven not-sent.
- Preserve OpenAI's current reservation and response semantics with regression.
- Enforce no retry/fallback, fixed endpoint, no redirects, bounded response,
  timeout, redacted errors, request ownership and emergency stop.
- Streaming needs a separate state machine for message_start, content blocks,
  message_delta cumulative usage and message_stop; cancellation/incomplete
  streams without usage must remain uncertain. Not implemented here.
- Review DPA, data transfers, retention, access and exact pricing before any
  live adapter is enabled. No paid calls without separate owner authorization.
- Validate sanitized input, grounded schema/citation guard and no private data
  exposure before integration into Chat UI/API.
Rollback: revert this additive code only. LIVE_RELEASE_HOLD remains unchanged.
