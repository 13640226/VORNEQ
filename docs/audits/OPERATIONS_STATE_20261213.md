> **Historisch.** Stand vom 13.12.2026, unverändert archiviert am 25.12.2026. Aktueller Stand: `docs/OPERATIONS_STATE.md`.

# VORNEQ Operations State — PRODUCT-RECOVERY-01A

Audit reference: 2026-12-13T18:49:25Z (audit session began; observations taken during this session)
Verified by: ChatGPT operator via GitHub and Render read-only connectors; DeepSeek supplied review specification, not independent execution.

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

## Deployment state (INV-01)

| Environment | Commit SHA | Git tree SHA | Deploy finished UTC | Deploy ID | Status |
|---|---|---|---|---|---|
| main | a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9 | 971de28b9177527601f26711b77a5694f02b0748 | — | — | source snapshot, 1813 entries |
| staging | 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54 | 3acc2d93318f7b54200edf28333cde79a61549c9 | 2026-12-13T16:36:12.495527Z | dep-dcfcieegekts73al6fm0 | live, not suspended |
| production | 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54 | 3acc2d93318f7b54200edf28333cde79a61549c9 | 2026-12-13T16:39:04.059848Z | dep-dcfcjqom7kps73dv58cg | live, not suspended |
| image worker | f5006784e0728284e4acd4128548b3eda70a3528 | 1b611be6988a3d7cce872494d45715c9d04c961f | 2026-11-22T07:42:09.474996Z | dep-dc19p8ijnfac7385gq70 | suspended (last deploy marked live, not running proof) |

Render control-plane evidence: service/deploy readback for srv-dbm7dvc9v7es7393g70g, srv-dadn07eq1p3s73eccau0, srv-dc0gruuk1f9s739482p0. Auto deploy = no on all three. Git trees obtained independently from GitHub REST, not read from server filesystems. No health/HTTP authenticated smoke in this stage.

DRIFT = MAIN_VS_STAGING, MAIN_VS_PRODUCTION, WORKER_VS_WEB. Staging and production deploy SHAs match. Controlled releases are manual; precise reason for each non-deployment UNKNOWN. Different SHA is not by itself a failure; effective runtime identity, schema compatibility and release authorization are separate.

Full non-tree path/type/mode/blob comparison (both recursive trees untruncated): live 1762, main 1813; 51 additions, 8 modifications, 0 removals = 59 differing paths. Modified: apps/ai_core/budgeted_provider.py, apps/ai_core/chat_jobs.py, apps/ai_ledger/router.py, apps/ai_ledger/service.py, apps/core/environment_parity.py, apps/core/tests/test_env_classification.py, config/settings.py, templates/shell/app_base.html. Additions include durable ledger orchestration and fail-closed commands, synthetic tests, brand accessible-name test, ADR-022, historical audit archives. No new note inspector in main at this snapshot. Compare endpoint returned 404 in prior read; complete tree comparison independently recovered the inventory. Worker tree identity verified, complete worker-to-web path delta not evaluated.

Next sync plan (proposal, no scheduled deadline): first complete post-merge exact-SHA CI, confirm code-only scope and actual runtime configuration, reconcile model/tariff/budget and schema/migration compatibility, obtain separate owner Staging deploy authorization, verify staging, then separate production decision; worker remains separate and suspended. Do not equate different service roles with required SHA equality. Refresh this snapshot before release decisions; if older than 24h treat as stale.

## PR / CI evidence

- [#820](https://github.com/13640226/VORNEQ/pull/820) merged, exact head a7bedf300416ad84510a99bee691c42886a36f9a; main merge a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9, same tree as candidate. Candidate [CI 49145735787](https://github.com/13640226/VORNEQ/actions/runs/49145735787), Security 49145735695, Backup 49145735602, Quality 49145735610 all success. Raw PG18.7 / Python 3.12 job 151180838362: server_version_num=180007, egress blocked, 3999 tests in 746.846s, 24 skips, 3975 non-skipped successes, no failures/errors; two separate tests in 0.443s. 
- Post-merge main [CI 49148234108](https://github.com/13640226/VORNEQ/actions/runs/49148234108) in progress: 8/11 active jobs successful, three pending; conditional Chat job skipped. Security 49148233963 successful. Exact main CI not yet fully qualified. Branch-list API exposed these runs even when commit workflow list returned empty.
- [#858](https://github.com/13640226/VORNEQ/pull/858) open, non-draft, mergeable, head 2e4f290e889564cf68ad585100fbd9b70a73e555, base a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9, actual merge-authorization status success. CI 49148284156 in progress, Security 49148284123, Backup 49148284129, Quality 49148284198 success. No merge in 01A.
- Ruleset 28308775 active; 13 required contexts, bypass list empty. Source merge is not a deploy grant.

## Chat configuration (INV-02)

| Env | Runtime model | Provider path | Availability / successful response |
|---|---|---|---|
| staging | UNKNOWN | openai-text implemented; effective runtime UNKNOWN | UNKNOWN |
| production | UNKNOWN | openai-text implemented; effective runtime UNKNOWN | UNKNOWN |

Render exposes direct key names only, not values; linked environment groups not included. Both services have OPENAI_API_KEY and VORNEQ_AI_PHASE_B_MODEL keys; staging approved-model key and production approved-model key present in respective environments. Production has OPENAI_BASE_URL and budget-model/context/input/output keys; these values not visible. No key contents read. Registry is metadata, not reachability. Existing API is CATALOG.providers(), CATALOG.models(), configured_models(settings,environ); no list_providers() API in the inspected source. No provider lookup request, no paid call.

CHAT_RUNTIME_STATUS=UNKNOWN; ACTIVE_MODEL_ID=NOT_VERIFIED. No automatic model selection or fallback. Validate actual model IDs, approved-model equality, provider access, region, pricing, token ceilings and cost authorization before changing settings. A configured model is not proof of availability or a successful response.

## Conversation continuity (INV-03)

YES, optional immutable per-conversation pin: apps/ai_core/models.py AIConversation.selected_model (blank defaults to legacy server-managed selection), owner FK, UUID, AIMessage relation. apps/ai_core/model_selection.py require_dispatch_model rejects mismatched or unavailable pin; no silent automatic switch even after selection flag is disabled. User is instructed to start a new conversation if saved model unavailable. Existing blank pins follow server-managed path, not necessarily last-used model. No automatic migration established; live history/owner isolation not tested in this stage. Existing model selection, streaming and file-intake modules already present; review rather than duplicate.

## Ledger pricing and context (INV-04)

| Model | Input µUSD/Mtok | Output µUSD/Mtok | Pricing version | Compatible? |
|---|---|---|---|---|
| runtime configured model UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN / MISMATCH_POSSIBLE |

apps/ai_ledger/models.py BudgetAccount has model_id and input/output price fields; ProviderTariff has provider_id, model_id, version, verification, price/token bounds; no active field or pricing_version field. ProviderTariff contract currently fixture-scoped; not evidence of live OpenAI tariff. No live DB reads performed; validate authoritative account identity, model, input/output prices and current commercial evidence separately. apps/ai_core/model_limits.py checks budget model equals configured model and uses context/input/output values plus safety margin; MAX_CONTEXT_TOKENS=1000000, hard request bytes 2 MiB, legacy 200 characters/2048 bytes on invalid config. Provider-aware estimates are not actual billing. New model with larger context may require explicit contract revision, not blindly setting a value. Production extended opt-in and ledger/recovery prerequisites remain. No automatic pricing or token fix.

## Chat history (INV-07)

Historical failure independently observed in Render Production log ID 6c9894ab-1995-4213-87a8-18340bf7a881, 2026-12-12T16:09:17.598863Z: ai_provider_http_error, HTTP 404, error_code=model_not_found, error_type=invalid_request_error. Source logger apps.ai_core.providers.openai_responses. The line does not identify the model. Prior review reports gpt-5-mini retirement on 2026-12-11; date, model mapping and causal link NOT_INDEPENDENTLY_VERIFIED here. The prior 2026-12-13 post-deploy filtered log search returned no matching errors, not evidence of healthy Chat. Most recent known failure is historical; current FIXED/STILL_BROKEN=UNKNOWN. Need authenticated, separately authorized runtime evidence in FA/DE/EN; do not infer working from deployment or registry.

## Financial authority (INV-08)

PR #820 CODE_MERGED; OPERATIONAL_QUALIFICATION=HOLD; RISK_ACCEPTANCE=NONE. F01/F02/F03/F05/F06/F07 OPEN for complete product; see docs/financial/CONTROLS.md and historical B2/C2 reports. Default authority providers deny transfer/rollback, ACL installer denies, local ledger blocked outside development; this is source evidence, not proof of deployed behavior.

## Unknowns and risks

Runtime model, all effective flag values, live tariff/context compatibility, authenticated chat responses, actual deployment file/runtime identity and schema compatibility, worker full drift delta, post-merge CI completion, external provider availability, independent financial trust domain, browser/AT and large-score performance. See docs/FEATURE_FLAGS.md and domain qualification documents. Existing environment-parity audit (docs/operations/environment-parity.md) is the intended redacted read-only runtime mechanism; not executed here. Historical claims remain labeled. No source/governance policy is ratified by this draft.

LIVE_RELEASE_HOLD=PRESERVED
DEPLOY_GO=NO
