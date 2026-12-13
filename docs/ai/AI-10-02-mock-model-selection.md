# AI-10-02 ? Multi-provider & Model Selection (offline foundation)

Base: b38dbc58c03b30e14db2f900f2586e4c308ad7d4.

## Audit / PR #744

Reviewed registry, catalog, resolver, paid-provider construction, model limits,
staging and production policies, gateway report and actual resolver call sites.
PR #744 (c1e4bd6274dd) predates the V7 gateway: provider enablement, capabilities,
modalities, registered model checks, environment and actor validation already
exist in stronger form. No cherry-pick or merge of #744. The current resolver
must not be replaced by its preflight-only design. Production text remains
environment-configured and approval-bound; paid_text_provider resolves the
provider while trusted call sites pass the legacy configured model. Images
resolve the job model explicitly; voice mock has its own policy.

Gap: explicit, executable selection of independent text adapters with no
automatic fallback. Direct Registry.model previously did not refuse a disabled
provider. The shared resolution engine is reused, and model limits handles that
refusal without widening input. Existing production resolution signatures,
catalog entries, financial boundaries and feature gates are unchanged.

## Offline contract

Two synthetic provider/model pairs (mock-text-a/compact and
mock-text-b/detailed) use a separate fixture instance of the same Registry and
shared resolution engine, not a second production registry or gateway.
No external SDK, API, credentials, HTTP endpoint, database, saved preference,
conversation persistence, real token claims or paid activation. Local
development only, hosted runtime and emergency stop refused, explicit actor
and pair mandatory, no legacy escape in fixture resolution, no fallback after
failure. Input uses AI-10-01 screening and conservative fixture byte limits.

Run locally in the isolated development environment:

    python manage.py ai_mock_text --offline-lab --provider mock-text-a --model compact
    python manage.py ai_mock_text --offline-lab --provider mock-text-b --model detailed

Command uses a fixed synthetic actor and question, not authentication for a
public API. The output is labeled OFFLINE_MOCK and records the selected pair.
No live chat model dropdown or real external provider is enabled by this PR.
Those require separate review of per-model limits, persistence, policy,
verified pricing, ledger identity, adapter contracts and owner authorization.

## Tests / rollback

Check exact pair, ambiguity/mismatch, no network/ledger, no fallback, UTF-8
bounds, actor/environment/hosted/emergency gates, disabled provider and unchanged
production catalog. Run gateway/ledger/input/streaming regressions and CI.
Revert code only; no migrations or runtime settings change. LIVE_RELEASE_HOLD
remains unchanged.
