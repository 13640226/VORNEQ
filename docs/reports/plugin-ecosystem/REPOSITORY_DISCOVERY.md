# VORNEQ Plugin Ecosystem — Repository Discovery

**Date:** 2026-12-26  
**Repository:** `13640226/VORNEQ`  
**Default branch:** `main`  
**Observed main SHA:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Discovery branch:** `docs/plugin-ecosystem-independent-review-20261226`  
**Status:** PARTIAL — GitHub source inspection completed for the scoped AI Core paths; full repository inventory and external state remain incomplete.  
**Mode:** Read-only source inspection; documentation commits only on the review branch.

## 1. Executive result

The GitHub repository and main-branch baseline were accessible. The current main tip observed was commit `c999077fd3d563b1d20c6d404c217f1f7b908fdd`, created 2026-12-25 17:31:45 UTC.

The Plugin Ecosystem review PR is **#930**, open and Draft. Its initial branch contained one documentation file (429 added lines). The branch comparison against main reported one commit ahead and zero behind at the time of comparison. The PR had no submitted reviews or inline review threads at the time inspected.

The source review found:
- an AI Core provider/model registry and provider resolution layer;
- authenticated, CSRF-protected AI endpoints;
- a paid-provider boundary requiring ledger authorization;
- a text provider adapter whose inspected request paths explicitly use `tools=[]`;
- platform app capability declarations that are descriptive and do not authorize execution.

No MCP client, MCP server adapter, generic model tool dispatcher or tool-call parser was found in the targeted GitHub code searches. This is a bounded search result, not proof that no related code exists anywhere in the repository.

## 2. GitHub evidence

| Item | Observed value | Status |
|---|---|---|
| Repository | `13640226/VORNEQ` | VERIFIED |
| Default branch | `main` | VERIFIED |
| Main SHA | `c999077fd3d563b1d20c6d404c217f1f7b908fdd` | VERIFIED |
| PR | #930, open, Draft | VERIFIED |
| PR branch | `docs/plugin-ecosystem-independent-review-20261226` | VERIFIED |
| PR changed files at initial review | One file: `docs/reports/VORNEQ_PLUGIN_ECOSYSTEM_REVISED_REVIEW_20261226.md` | VERIFIED |
| Initial PR delta | 1 commit ahead, 0 behind | VERIFIED at comparison time |
| PR reviews / inline threads | None returned | VERIFIED at inspection time |
| Merge | Not performed | VERIFIED |

Main commit subject: merge PR #929, public names and documentation refresh.

## 3. Source files inspected

All paths below were fetched from the main SHA above. Blob IDs are included to make the source observations reproducible.

| Path | Blob SHA | Discovery finding |
|---|---|---|
| `apps/ai_core/views.py` | `25a560abc9fa3b45065ef57a65ddde8e6190034c` | Phase A endpoint: environment-gated, authenticated, CSRF-protected, public-source-only |
| `apps/ai_core/views_phase_b.py` | `4bb14d1951dbaea91df538019ee9e0f3ac54c7f7` | Development/Staging grounded endpoint; authenticated and staging actor-allowlisted |
| `apps/ai_core/views_global.py` | `8f0c8c04bc5478b8835a22d40311cdf412b7b525` | Global AI endpoint; separate staging/production policy and ledger path |
| `apps/ai_core/urls.py` | `65e5bc6fe6e2d9d54253ecf8150ff17037f4febc` | AI routes include ask, ask-grounded, ask-global, chat, conversations, attachments and request status |
| `apps/ai_core/providers/openai_responses.py` | `57927cda35ad74d6d7262aacf62fdfbdf882a163` | Responses API adapter; all inspected generation/streaming requests use `tools=[]` |
| `apps/ai_core/provider_registry.py` | `e022d419df1e62e31e22d035a86dc71bdbeb7bac` | Capability enum contains TOOL_CALLING, but configured OpenAI text provider advertises Text Generation and Streaming only |
| `apps/ai_core/provider_resolution.py` | `7aa795389c292d3bf7be06bff75250d0e34cbecd` | Provider resolution is metadata/eligibility; current scope is `user` only |
| `apps/ai_core/staging_policy.py` | `bc9bc1c8544f6ee9750eaff93db504d5292113b0` | Fail-closed staging policy, exact service/SHA/owner grant/model/key checks, strict actor allowlist |
| `apps/ai_core/production_policy.py` | `4d1822fcf248ec04052041e02000234a992792bf` | Production AI default-off policy with service/SHA/owner/model/key/recovery/ledger checks |
| `apps/ai_core/paid_provider.py` | `a9ed29603bfd2c23dd8d3cab01374d0b6bef3256` | Sole construction boundary for paid text provider; hosted provider wrapped by BudgetedProvider |
| `apps/ai_ledger/call_authorization.py` | `2d07482aef35dc5e2e91003840f49704d2717647` | SDK call requires active structurally valid ledger reservation |
| `apps/platform_shell/registry.py` | `be8c29070f17b86de62d47594cb0782e24b45da1` | AppManifest capabilities are descriptive declarations |
| `apps/platform_shell/capability_discovery.py` | `7bf3d0c096ffa6bfaba794e7444ffeaefc535b3c` | Read-only discovery of app capability declarations |
| `config/settings.py` | `7e992563a2ab95a736523c51467b911aee7169b3` | Django sessions/auth/CSRF middleware; separate AI ledger database alias and router |
| `apps/ai_core/models.py` | `dbb47d308a6cc5b9d2e309e0d9bef323f1cdb2f7` | Owner-bound conversation, message, job and attachment models |
| `apps/memory/models.py` | `6d45c2669c0b9b91370bc545573f689efb5bb9bf` | User consent and owner-bound memory models |
| `apps/ai_ledger/models.py` | `310a8fb76e7385430ccd5299bbbb900439a3df8d` | Separate ledger models: accounts, reservations, usage and tariffs |
| `apps/ai_ledger/router.py` | `672ad2667835c63073d4df1e105311174d71a244` | Routes ledger app reads/writes through configured ledger alias |
| `apps/ai_core/conversations/repository.py` | `14888615a7ce14a7baaf8713d02565e8b12b9656` | Conversation repository filters by authenticated owner |

## 4. Search coverage and limits

Targeted GitHub code searches were made for:
- `tool_calls`, `tool_choice`, `execute_tool`, `dispatch_tool`, `available_tools`;
- `MCPServer`, `FastMCP`, `mcp.client`, `modelcontextprotocol`;
- `MCP client`, `Model Context Protocol`;
- OAuth token, permission checks, tenant identifiers and RLS terms.

No MCP/tool-dispatch source result was returned by these targeted searches. Search indexing and query semantics are not exhaustive. Therefore the correct status is **NOT FOUND IN THE INSPECTED SEARCH SCOPE**, not a universal proof of absence.

Direct inspection of the full 542-line `openai_responses.py` showed:
- `generate_knowledge` uses `tools=[]`;
- `stream_knowledge` uses `tools=[]`;
- `generate` uses `tools=[]`;
- the provider registry's OpenAI text provider does not advertise `Capability.TOOL_CALLING`;
- `ModelSpec.tool_calling_supported` defaults to false.

This supports a strong conclusion that the inspected current text-provider execution path does not implement model tool calling.

## 5. CI and PR state

At the last workflow observation for the PR head commit:
- Security Audit: success;
- Backup Restore Rehearsal: success;
- Worker hosted integration: success;
- Worker dependencies (Python 3.14): success;
- Global Quality Verification: in progress;
- CI matrix jobs: in progress;
- Worker R3D2 hosted PostgreSQL baseline: skipped;
- Chat recovery R3D/related optional job: skipped.

These are GitHub workflow observations only. They are not Plugin Ecosystem security qualification and do not prove production runtime security.

## 6. Not verified

- Complete recursive repository tree inventory and branch-protection/ruleset readback;
- full AI Core call-path audit outside the inspected paths;
- live environment-variable values (intentionally not read);
- production database schema, roles, grants, ownership or RLS;
- runtime identity configuration values;
- exact health endpoint response;
- complete incident, backup and recovery evidence;
- complete external-integration inventory.

## 7. Conclusion

Repository discovery is **PARTIAL**. The AI Core source findings are sufficient to reject the assumption that a current MCP/tool gateway already exists in the inspected provider path. They are not sufficient to close the external database, infrastructure or operations sections of Phase 0.
