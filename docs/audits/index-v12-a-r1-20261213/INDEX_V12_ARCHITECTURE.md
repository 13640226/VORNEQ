# Minimal Index V12 architecture candidate

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

## Design decision
Preserve Corporate and Product surfaces with shared constitutional identity and clear links where existing verified routes permit. No domain/URL restructuring inferred. Five visible regions including existing Shell header: (1) header/sidebar/drawer/bottom nav + Ctrl-K; (2) honest Search and separately gated Chat/history; (3) authenticated Continue your work with Documents and Notes, bounded domain-sourced optional future items; (4) categorized Capability Discovery; (5) existing Evidence/Marketplace footer and validated legal/about links. Guest retains static sign-in hint or equivalent explicit approved UX; no private data/query. No cosmetic fake buttons.

## Composition
Canonical PlatformRegistry -> existing PresentationDeclaration registry -> read-only domain adapters -> immutable request-local snapshot -> deterministic composition projection -> templates. No second registry or new app model. Discover uses named `discover` rather than blindly using manifest `home`; Library preserves type=libraryitem. Resolve missing routes fail closed. Existing Launcher (`apps/`, authenticated) can be considered for See all; verify semantics, auth and link wording before reuse. No new route required by A-R1. Do not make the entire Registry public.

## UX capability matrix
| Capability | Value | Dependency / risk | Design decision |
|---|---|---|---|
| Search label and existing AI entry | High clarity, low source churn | localization / gate preservation | first scoped PR candidate |
| Registry composition | Reduce duplication | distinct card identity/route/group | parity-first migration |
| Continue Documents/Notes | Existing utility | owner ACL, query bounds | preserve |
| Recent conversations/music | useful continuity | per-domain read adapters/gates | optional later |
| Jobs | recovery visibility | authoritative domain job projection | defer until proven |
| See all | discoverability | existing auth-only launcher | reuse after review; no fabricated route |
| Theme center | accessibility/preferences | existing seven palettes, contrast and persistence | progressive disclosure; separate scoped proposal |
| New agents/model selector/automation | potentially valuable | financial, authorization and recovery contracts | outside V12 baseline |

## Design system
Retain tokens.css -> theme-palettes.css -> shell.css -> scoped Index styles. No new CSS/JS framework. No dead selector deletion until full dependency and browser coverage. Preserve responsive drawer/bottom nav, logical properties, FA/DE/EN, focus management, reduced motion, forced colors. Distinguish semantic status colors from workspace identity. Use tested existing routes rather than speculative buttons.

## Admission projection
Readiness is not operational release proof; ENTRY_OFFERED permits navigation only. READ_ONLY must never enable inference. DENIED/UNKNOWN no destination; auth CTA distinct. Non-operational readiness has no actionable link. Do not display internal sensitive reasons. Errors distinguish empty, denied and temporarily unavailable; no fabricated activity. Do not introduce cross-user cache.

## Cost and qualification
No estimate without baseline. Capture guest zero domain DB queries, authenticated bounded queries, no provider/network or writes from presentation; benchmark browser sizes and all claimed locales/themes including accessibility and actual keyboard/IME. No numeric performance targets adopted. Full native DB/security/CI and exact test semantics are release prerequisites, separate from design authorization.
