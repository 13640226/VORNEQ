# VORNEQ Provider Independence (INV-05)

Audit reference: 2026-12-13T18:49:25Z (audit session began; observations taken during this session)

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

| Capability | Primary source path | Alternative | Qualification |
|---|---|---|---|
| Chat | openai-text / providers/openai_responses.py | anthropic-text offline Claude codecs; mock text | configured runtime model/access UNKNOWN; no operational fallback |
| Image | openai-image | mock-image | mock not production substitute; worker suspended |
| Music | native Music Core V2 + C01 | none required | no external generation dependency for native composer |
| Financial research | native synthetic LAB | none required | no broker, no external market-data runtime |
| Voice | mock-voice | none qualified | catalog fixture, not speech provider |

## Existing registry / adapter

apps/ai_core/provider_registry.py exposes CATALOG.providers(), CATALOG.models(), configured_models(settings,environ); registry metadata is not authority, price or availability. apps/ai_core/provider_resolution.py checks capability, actor, environment, emergency stop and financial boundary; authorizes_paid_call always False. No silent routing/fallback; explicit provider_id required if ambiguous. Real paid boundary remains separate. Only legacy OpenAI text path can be selected in model_selection.py.

Anthropic exists as offline wire codec: providers/claude_offline.py (blob 07560f7ef1c5d7d15b9ed1da3e801498d1a634a1) and providers/claude_streaming.py (blob c3f7fa2eb8f08cea9ec58c944dc5a64d1225c050). Fixture model ID claude-sonnet-5-5 is code metadata, not verified API access. Bounded fixture SSE decoder; no network, transport credentials, registry activation or payment authority. UI inventory explicitly lab_only/selectable=False. Existing mock alternatives likewise not live providers.

## Proposed fallback policy
Do not introduce a parallel registry. Qualify explicit provider selection, region/data retention/DPA, model availability, token estimator, approved tariff, budget reservation and operational adapter separately. No automatic fallback, no price escalation or silent cross-provider transfer; present user with choice and approved cost bounds. Respect immutable conversation pin; new conversation or separately designed migration with user consent. Native capabilities need not have an artificial second provider. Mock is never silently substituted for real results. Actual provider availability and live credentials UNKNOWN (only direct key existence observed).
