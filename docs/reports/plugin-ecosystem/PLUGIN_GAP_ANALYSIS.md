# VORNEQ Plugin Ecosystem — Gap Analysis

**Date:** 2026-12-26  
**Baseline:** `c999077fd3d563b1d20c6d404c217f1f7b908fdd`  
**Status:** Source-level gap analysis; live DB and some runtime controls are BLOCKED/UNKNOWN.

## 1. Summary

The current VORNEQ AI Core source inspected here provides authenticated text generation, retrieval, provider resolution, paid-call ledger authorization and answer validation. It does not provide an identified MCP client or model tool-dispatch loop.

The provider registry and platform app registry must not be mistaken for a plugin execution system.

## 2. Capability matrix

| Capability | Current evidence | Status | Plugin implication |
|---|---|---|---|
| AI request entry point | Django AI endpoints under `/api/ai/v1/` | VERIFIED | Reuse only after a new controlled invocation boundary is designed |
| Authenticated actor | Django AuthenticationMiddleware and endpoint checks | VERIFIED in source | Actor identity can be passed as context, but tool authorization is not present |
| Provider/model registry | `provider_registry.py`, `provider_resolution.py` | VERIFIED | Provider metadata only; not plugin registry |
| TOOL_CALLING enum | Present in capability enum | VERIFIED | Vocabulary only |
| OpenAI text provider advertises TOOL_CALLING | Provider declares Text Generation and Streaming only | NOT PRESENT in inspected provider config | No current text-provider tool support established |
| Model tool-call parsing | No matching code found in targeted searches; provider requests use `tools=[]` | NOT FOUND IN INSPECTED PATH | Do not connect external tools to model responses yet |
| Generic tool dispatcher | No identified dispatcher or tool-result loop | UNKNOWN / NOT FOUND IN SEARCH SCOPE | Requires explicit design |
| MCP client | No MCP client dependency or source found by targeted searches | UNKNOWN / NOT FOUND IN SEARCH SCOPE | MCP adapter not available as verified existing capability |
| MCP server registry | No execution registry identified | UNKNOWN | Future curated server identity and endpoint registry required |
| Permission engine for tools | No tool-specific permission contract identified | NOT FOUND IN INSPECTED PATH | Must be independent of model output |
| Existing app capability registry | `PlatformRegistry` and `CapabilityDiscovery` | VERIFIED | Descriptive navigation/discovery only |
| User/tenant context | Provider scope is user-only; no org scope in resolver | VERIFIED | Multi-tenant connector use is not qualified |
| OAuth connected accounts | No connected-account lifecycle identified in scoped AI code | UNKNOWN | No live OAuth in first synthetic POC |
| User token vault | No per-user OAuth credential store verified | UNKNOWN | Do not store user tokens before approved design |
| Endpoint allowlist / SSRF boundary | No MCP outbound policy identified | UNKNOWN | Required before remote MCP |
| Input/output schema validation | Current AI response schemas exist; no MCP tool schema path | PARTIAL | New tool input/output contracts required |
| Invocation audit | Existing ledger and operational logs are for paid AI requests, not plugin invocations | UNKNOWN | Add invocation-specific audit design only after discovery |
| Rate/concurrency limits | Existing AI budgets and job controls | PARTIAL | Must define per-server/per-tool limits |
| Retry/idempotency | Existing provider paths use zero retries; no tool-specific idempotency contract | PARTIAL | Write operations excluded |
| Marketplace / developer portal | No current plugin marketplace verified | OUT OF MVP | Defer |
| SDKs | No plugin SDK verified | OUT OF MVP | Use upstream SDK if later needed |
| Database entities for plugins | No schema decision; live catalog unavailable | UNKNOWN | Reuse only after schema discovery |

## 3. Existing abstractions that may be reused

Potentially reusable, subject to owner review:
- Django authenticated request and session context;
- current provider registry vocabulary (not as execution authority);
- existing environment and release authorization patterns;
- existing ledger call-boundary pattern for paid provider operations;
- existing owner-scoped repository patterns for conversations and memory;
- existing observability middleware and safe operational logging.

These components do not remove the need for a tool-specific permission boundary, endpoint trust policy or invocation audit.

## 4. Minimum gap set before a synthetic POC

1. Locate or explicitly define the AI Core-to-tool request boundary.
2. Define immutable server identity and approved tool identity.
3. Define actor/tenant context and independent permission decision.
4. Define strict input/output schema and size limits.
5. Define timeout, concurrency and fail-closed behavior.
6. Define untrusted tool output and prompt-injection handling.
7. Define endpoint/egress allowlist and SSRF controls, even for a remote test server.
8. Define invocation correlation and secret-safe audit record.
9. Use one synthetic user, one isolated fixture and no production credentials.
10. Obtain separate owner authorization for implementation.

## 5. Deferred scope

Marketplace, public plugin submissions, ratings, payments, custom SDKs, multiple official connectors, custom vault, in-process sandbox, OpenAPI adapter and webhook subsystem remain deferred.

## 6. Conclusion

The safe next step is not plugin implementation. It is completion of the blocked identity/database/infrastructure evidence and an architecture decision tied to the verified AI Core request path.
