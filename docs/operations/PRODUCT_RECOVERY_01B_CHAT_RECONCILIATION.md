# PRODUCT-RECOVERY-01B — Chat Runtime Model, Financial Tariff & Configuration Reconciliation

Audit session reference: 2026-12-13T19:10:13Z. Exact source baseline a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9, tree 971de28b9177527601f26711b77a5694f02b0748. Read-only control-plane and public provider documentation verification; no live shell, DB query, paid call, config change, deployment or migration.

## Parent evidence
- #820 merged; post-merge exact main [CI 49148234108](https://github.com/13640226/VORNEQ/actions/runs/49148234108) 11/11 active jobs success, conditional Chat job skipped; Security 49148233963 success. Raw PostgreSQL 18.7 (180007), Python 3.12 job 151188848922: 3999 tests in 584.659s, 24 skips, 3975 non-skipped successes, egress blocked; two additional tests in 0.388s.
- #858 open, exact head 2e4f290e889564cf68ad585100fbd9b70a73e555, four workflows successful, CI 49148284156 raw PG18.7 job 151188999198: 4005 tests, 24 skips, 3981 non-skipped successes; two supplemental tests. No merge in this stage.
- #859 (01A) open draft, exact head 6bc07dcbf82ed472bc0571408b1ca97d052dd3fa; four workflows success, CI 49149703816 raw PG18.7 job 151193536234: 3999 tests, 24 skips, 3975 non-skipped successes; two supplemental tests. Read docs/OPERATIONS_STATE.md and docs/FEATURE_FLAGS.md at exact head. 01B is a separate additive candidate based on main, not a competing stacked merge; do not overwrite 01A or stale its evidence. Existing CI only.

## Actual runtime identity and historical incident
Staging deploy dep-dcfcieegekts73al6fm0 and Production dep-dcfcjqom7kps73dv58cg still live on 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54. Production and Staging have direct OPENAI_API_KEY and VORNEQ_AI_PHASE_B_MODEL keys, and their respective approved-model keys. Production additionally lists OPENAI_BASE_URL, budget model, context/input/output token keys, emergency stop, recovery, authorization and follow-owner-deployment keys. Staging does not list the budget model/context/input/output keys directly; linked group and effective values UNKNOWN. This interface discloses key names only, not values. Key presence is not credential validity. Runtime model, provider entitlement, service tier, region, account prices and successful Chat response remain UNKNOWN. Prior 01A verified historical Production log 2026-12-12T16:09:17.598863Z HTTP 404 model_not_found (log 6c9894ab-1995-4213-87a8-18340bf7a881). No model name in that log; no inference that the current environment is still broken.

Compared main and deployed Git blobs: production_policy.py 4d1822fcf248ec04052041e02000234a992792bf, staging_policy.py bc9bc1c8544f6ee9750eaff93db504d5292113b0, model_limits.py 626f013b0070101d34a7b6f1716dffacb35a1dcd, model_selection.py 0c36efe1a287c6f9ac9defed2eadc7540d2db9a8, providers/openai_responses.py 03e75fb00c1dc1a9b81f3be34efab9755a73566e identical at both source snapshots. Ledger service differs (main ab76a876e986347d786cc3930f0a59c5a096af53 vs deployed bbc047fa28180dd15d68d8021d6fd0a690a47650); cost formula text unchanged. Git source comparison does not prove process identity or effective settings.

## Official provider evidence (2026-12-13)
OpenAI public deprecations table identifies shutdown date December 11 2026 for gpt-5-mini and its dated alias; recommended replacement gpt-6.1-terra. This establishes retirement and recommendation, not the actual model in historical log or current deployment. Public model card confirms Responses, streaming, structured output, 1,050,000 context and 128,000 max output; neither project access nor VORNEQ adapter compatibility is proven.

Sources:
- https://developers.openai.com/api/docs/deprecations
- https://developers.openai.com/api/docs/models/gpt-6.1-terra
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/guides/data-residency

Candidate comparison (public base rates, USD/1M tokens; not an account tariff or owner selection):

| Candidate | Standard input/output | Fast input/output | Standard source status |
|---|---|---|---|
| gpt-6-luna | 0.10 / 0.50 | 0.20 / 1.00 | public price only |
| gpt-6.1-terra | 1.00 / 5.00 | 2.00 / 10.00 | recommended replacement for gpt-5-mini |
| gpt-6.2-sol | 2.00 / 10.00 | 4.00 / 20.00 | public price only |

Model-specific long-context pricing and regional processing must be checked before approval. Terra model card: prompts above 272,000 input tokens use twice input and 1.5 times output pricing for the full request; regional processing premium 10% where applicable; Fast twice Standard. Data residency guide discusses Fast EU support for Terra/Luna and Standard/Fast for Sol; endpoint/mode-specific table must be applied, never assume EU endpoint implies a particular service tier or availability. Existing OpenAI adapter calls responses.parse with tools=[], store=False and max_output_tokens; no explicit service_tier in inspected parse calls. Do not silently activate Fast, alter region, or choose Standard without confirming project/endpoint compatibility.

## Reconciliation matrix
| Binding | Current | Required before operational admission |
|---|---|---|
| VORNEQ_AI_PHASE_B_MODEL | UNKNOWN S/P | approved exact provider model ID |
| VORNEQ_AI_STAGING_APPROVED_MODEL / PRODUCTION_APPROVED_MODEL | UNKNOWN | equals dispatch ID for environment |
| VORNEQ_AI_CHAT_BUDGET_MODEL | UNKNOWN | equals dispatch ID for extended policy |
| context/input/output limits and production extended opt-in | UNKNOWN | internally and provider-compatible, priced upper bound |
| BudgetAccount.model_id | UNKNOWN | same dispatch ID; account identity verified |
| BudgetAccount input/output µUSD/Mtok | UNKNOWN | conservative verified tariff for actual tier, region, long context and all billable features |
| emergency stop, remaining, reserved, uncertain, outstanding | UNKNOWN | known, sufficient and reconciled; no release bypass |
| existing conversation selected_model | per-record UNKNOWN | preserve immutable pins, no automatic substitution |
| effective provider response | UNKNOWN | separate authorized bounded multilingual smoke and reconciled settlement |

Source contracts: production_policy/staging_policy require exact approved model match; ledger service reserve_with_config rejects account.model_id mismatch before spend; model_limits.chat_limits validates budget-model equality, hosted recovery/ledger prerequisites and production opt-in. Its MAX_CONTEXT_TOKENS=1,000,000, so copying Terra's public 1,050,000 directly leads to legacy fallback; a conservative smaller approved cap is possible but must fit all reserves. Output may not exceed provider cap. Legacy fallback is not permission to spend, but changes user-facing limit behavior; operator must inspect policy source/conflicts before accepting an extended-budget plan. Existing pins reject model drift, blank pins remain server-managed. Do not change old pins or delete histories to recover service.

## Tariff and reservation scenarios
Existing service.worst_case_cost_micro estimates (input UTF-8 bytes + 2000 framing tokens) * input price plus max_output_tokens * output price, divides by 1,000,000, rounds up and applies 5/4 margin. Prices are integer microUSD per million tokens, e.g. $1/M = 1000000. It uses caller/account prices; it does not select tier or long-context pricing. Static pricing mismatch can underreserve; a 25% margin alone does not cover 2x or 1.5x multipliers. Include actual transmitted payload, history, instructions and reasoning tokens; verify tokenizer assumption, response usage and billed categories before relying on upper bound. No claim that all cache/tool fees are covered by existing function.

Illustrative synthetic calculations only, no current tariff inferred:
- 1000 input bytes and 2048 max output: Terra base short Standard assumed prices 1000000/5000000 => 16550 µUSD reserved ($0.01655).
- Same shape, conditional Fast +10% regional prices 2200000/11000000 => 36410 µUSD ($0.03641).
- 273000 input bytes and 2048 max output: conservative long-tier Fast + regional scenario 4400000/16500000 => 1554740 µUSD ($1.55474). Bytes are conservative bound, not actual token count; apply higher rate if threshold can be crossed. These are isolated illustrative inputs, not recommended production budgets.

Do not insert a ProviderTariff fixture to approve paid operations. BudgetAccount is existing legacy authority. ProviderTariff has version, verification, no active/pricing_version fields and separate fixture-bound contract. Existing ai_ledger status command uses select_for_update even for status and omits input/output prices; it must not be presented as a strictly read-only complete tariff audit. Do not run provision/stop/resume/record-external during this stage. Future authorized live audit should use explicitly read-only transaction, correct alias and DB identity, minimal projections, and redact account IDs/secrets. Existing audit_environment_parity --no-database is the redacted configuration mechanism; not executed because live shell unavailable. Need owner-side effective nonsecret model/approval/budget/tier/region values and ledger price/remaining/reservation aggregates. Never export credentials or connection strings.

## LAB qualification
Six additive SimpleTestCase methods invoke existing policy/price/pin functions only, no network/DB. Verify model mismatch and over-cap legacy fallback, immutable pin denial, exact integer reservation examples, and demonstrate low tariff underreserves relative to higher-rate scenario. No production model hardcode, policy change, pricing update or workflow modification. Fresh exact-head CI required. Historical aggregate CI does not qualify new tests or runtime.

## Next gate: 01B-R1 proposed
Obtain redacted operator readback in both environments (effective model/approved/budget equality, context, input/output limits, tier/region, credential presence, configured release ID). Use actual deployed SHA to check policy; verify project-specific model availability through separately authorized metadata-only route or owner dashboard, no generation. Verify legacy BudgetAccount via read-only DB identity and tariff evidence, outstanding balances and emergency stop. Prepare minimal explicit model/tariff/budget plan and rollback preserving existing reservations and pins; no automatic reuse or blind retry. Model choice, any financial account update and Staging smoke with strict maximum spend require separate owner authorization. No production smoke or deployment on basis of this report.

CHAT_RUNTIME=UNKNOWN
ACTIVE_MODEL_ID=NOT_VERIFIED
MODEL_REPLACEMENT_REFERENCE=VERIFIED_PUBLIC
LEDGER_TARIFF_MATCH=UNKNOWN
SERVICE_TIER_REGION=UNKNOWN
FINANCIAL_OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
DEPLOY_GO=NO
