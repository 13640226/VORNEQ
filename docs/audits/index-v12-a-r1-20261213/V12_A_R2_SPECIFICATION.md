# Next stage — A-R2 native implementation design

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

STATUS: PROPOSED / separate owner authorization required. A-R1 does not authorize implementation.

Entry gates: finish dynamic startup inventory for flags off/on, exhaustive Index-relevant gate and route map, exact test collection/job evidence, full V4.1 source archive if byte-level extraction required, computed CSS/selector coverage, baseline browser/locale/theme evidence when separately authorized. Reconcile owner decisions on V4.2 content, guest layout, card mapping, signposting, and future features.

Design slices (no implementation):
1. Copy/layout-only Search clarification; preserve exact server gate, route name, no-JS behavior and IME.
2. Registry composition parity: 11 cards, 3 groups, stable identity/order, Discover route mismatch, filtered Library, orientation, Voice category mapping. Use existing declaration contract; if insufficient, propose smallest reviewed extension, not parallel registry.
3. Music distinction and continuation: two flags, noninteractive foundation, gated preview, Documents/Notes unchanged. Optional additions only with domain ACL/service proof.
4. Theme and catalog: verify existing routes, contrast, language and preference persistence; separate design PR if appropriate.

Acceptance plan: compare old/new rendered destinations and markup across guest, authenticated, disabled, history-only, stale, missing routes and both music flags; negative control for forged client state; preserve original test identities or map equivalent assertions, include native PostgreSQL/SQLite, browser keyboard/NVDA where applicable, all claimed languages/themes, query budgets and CSP; no synthetic result as live proof.

Rollback design: revert scoped code/markup with prior exact baseline preserved; feature disable is not complete rollback. No migrations in proposed initial slice. Stop on unauthorized links, missing controls, unknown gate, route mismatch, loss of test semantics, data leakage, side effects, resource insufficiency or unqualified runtime activation. No commit/push/merge/deploy/migration/paid request authorized.
