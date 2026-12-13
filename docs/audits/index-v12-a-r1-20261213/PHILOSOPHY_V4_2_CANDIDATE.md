# VORNEQ Platform Philosophy V4.2 Candidate

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

STATUS: CANDIDATE / OWNER CONTENT REVIEW REQUIRED. The owner granted design-review authorization, not adoption of this new text or implementation.

## Mission and promise
**One Platform. Many Applications. Connected Possibilities.** VORNEQ connects intelligence, knowledge and creativity through independently governed applications, inspectable evidence and meaningful user control. It reduces the cost of establishing grounds for trust; it neither manufactures trust nor declares final truth. The constitutional line **VORNEQ — Trust Infrastructure** remains unchanged. Corporate and product expressions may differ without claiming unsupported market superiority. Discovery, creation, analysis, scoped verification and collaboration are product goals; each actual feature must disclose its maturity and limits.

## Fifteen principles (all historical IDs preserved)

### PHIL-01 — One platform, many applications
Domain apps own data, business rules and authorization.

### PHIL-02 — Interoperability without coupling
Reviewed, versioned contracts; no private-table access, hidden imports or implied cross-app sharing.

### PHIL-03 — Human-centered continuity
Shared navigation, identity and preferences with explicit consent and scoped access.

### PHIL-04 — Identity is not authorization
Authentication, entitlement, registry membership and app visibility never grant resource permissions.

### PHIL-05 — Discovery before dependency
Search and descriptive capability discovery do not silently become trust ranking, execution or authorization.

### PHIL-06 — Contextual trust and inspectable evidence
No universal trust score; verification has scope, method, evidence, provenance, time, uncertainty and limitations. Verification is not truth.

**V4.2 proposed clarification:** For consequential claims, identify the relevant claim type(s), scope, evidence appropriate to each type, and material uncertainty. Mixed or unknown types may be recorded explicitly; NOT_APPLICABLE is a reasoned applicability outcome, not a way to evade evidence. This is a normative requirement, not a mandated universal claim schema or assertion that all claims are falsifiable.

### PHIL-07 — User control and data responsibility
Explain privacy, export, correction, deletion, retention and shared-reference effects, subject to law and domain policy. Deletion is a domain-policy workflow, not an implicit cross-app cascade. Identity removal, app-owned content, shared work and references are evaluated separately. Where lawful and necessary, a minimized tombstone or anonymized record may remain; neither is presumed non-personal. Show material effects and available choices before confirmation.

### PHIL-08 — AI as a bounded ecosystem capability
AI assists research, creation and analysis with tenant isolation, domain authorization, provenance, explicit tool permissions, cost controls and human oversight. AI output is not verified evidence. Factual claims should carry inspectable provenance/status where feasible: verified (only after an explicitly scoped verification process), source-attributed (a source is cited but the claim is not necessarily verified), model-asserted (no independent source verification), or uncertain (insufficient/conflicting evidence). These are evidence-status labels, **not calibrated confidence probabilities**; never convert a citation into a truth guarantee. Present material distinctions accessibly in text and, where supported, voice.

**V4.2 proposed clarification:** Automation must operate within explicit, enforceable actor, resource, action, duration, budget (when applicable) and stop constraints. AI proposals never authorize actions. Delegation cannot exceed both the delegator’s valid authority and the explicit grant; renewal or expansion requires approval by the competent authority, not necessarily the platform owner. External effects require the owning domain’s checks; no automatic higher-cost fallback.

### PHIL-09 — Modular growth
Share primitives only on demonstrated cross-domain demand; prefer a modular monolith with extraction-friendly boundaries.

**V4.2 proposed clarification:** Document material external dependencies, control boundaries, residual risks and proportionate exit or continuity strategies. Demonstrate replacement only where a replacement is actually qualified; a plan is not proof of portability. Claims of coupling or architectural debt require dependency and ownership evidence, not file counts.

### PHIL-10 — Transparency and accountability
Inspectable decisions, proportionate audit trails and clear uncertainty; audit is not truth.

**V4.2 proposed clarification:** Present readiness independently from account-specific entry admission; do not imply execution, availability or verified release from navigation. Explain restricted, read-only, foundation, suspended and unknown states without exposing sensitive internal reasons. Evidence-status labels must not masquerade as confidence or truth.

### PHIL-11 — Durable user-directed context
Conversation/project continuity, export and deletion are product goals, not assertions of complete implementation; memory retrieval must respect user/tenant scope, retention and consent.

### PHIL-12 — Inclusive multilingual experience
Accessible, responsive, understandable FA/DE/EN experiences, with explicit quality validation and no unverified parity claims. Before production release, each feature claiming support for a target language must pass defined readability, accessibility and localization checks for that language; unsupported or incomplete locales must be clearly disclosed, not silently claimed as equivalent.

### PHIL-13 — Economic independence and cost transparency
Paid placement must be labeled and separated from organic discovery; payment, trust, verification and authorization remain independent. Paid AI usage and advertising are distinct revenue/accounting flows; whether a paying user sees advertising is a separate disclosed product-policy decision, not implied by payment. Before chargeable action, present a bounded estimate or price basis and obtain explicit consent or an unexpired, scoped pre-approved budget authorization. Show actual settled cost and unresolved/uncertain charges in user-facing history and a controlled ledger where supported. Never imply a guaranteed final price from an estimate. AI budgets and emergency controls remain enforceable.

### PHIL-14 — Transparent failure and safe recovery
Denials before execution should explain a bounded reason; timeouts, provider uncertainty, and post-effect persistence failures must not be misrepresented as definitely failed or free. Chargeable or side-effecting operations must not be blindly retried when their outcome is unknown; reconcile or use proven idempotency first. Safe read-only retries may be permitted by explicit policy. Under overload, prefer honest degraded service and actionable recovery guidance.

**V4.2 proposed clarification:** Plan recovery for consequential operations proportionate to effect: feature disable, configuration rollback, code rollback, database recovery, forward fix, compensating transaction, backup restore, or evidence reconciliation. Select applicable methods, record prerequisites, and test them. A feature flag is not an undo mechanism; not all operations can be reversed. Settled financial corrections preserve original records and use attributable compensating entries through reviewed financial authority; do not delete or overwrite settled history. Reconcile ambiguous outcomes before retry.

### PHIL-15 — Incident accountability and proportionate disclosure
Security/privacy incidents require bounded detection, recording, triage, remediation and notifications where applicable law requires them. Public disclosure timing and scope must reflect legal obligations and security risks; do not expose exploit details or private data merely to claim transparency.

## Architectural boundaries
Core owns reviewed primitives, never all domain state. Shell owns navigation/composition, not domain authority. PlatformRegistry remains canonical for installed apps. Descriptive Capability Discovery v1 is stable for current development only; ADR-012 executable v2 is proposed, typed, synchronous and read-only, not an unrestricted agent or plugin bus. Apps own authorization and data; infrastructure implements, not overrides, domain policy. Modular monolith with extraction-friendly boundaries remains the default.

## Non-collapsible distinctions
IDENTITY != AUTHORIZATION; CAPABILITY != PERMISSION; DISCOVERY != EXECUTION; SEARCH != VERIFICATION; VERIFICATION != TRUTH; REPUTATION != GLOBAL_TRUST_SCORE; ARTIFACT != DOMAIN_MODEL; REGISTRY != SERVICE_LOCATOR; WORKSPACE != DOMAIN_AUTHORITY; AI_OUTPUT != VERIFIED_EVIDENCE; INTEROPERABILITY != DATA_ACCESS; PAYMENT != TRUST; PAYMENT != VERIFICATION; CONTRACT_STABLE != PRODUCTION_VERIFIED; DOCUMENTARY_ACCEPTANCE != EXECUTION_AUTHORIZATION; UI_VISIBILITY != OPERATIONAL_ADMISSION; AI_PROPOSAL != AUTHORIZATION; FEATURE_DISABLE != COMPLETE_ROLLBACK.

## Adoption and measurement
V3.1 direction was accepted; V4.0/4.1 are proposed documentary extensions. This candidate preserves all statements and adds five clarifications only. Review traceability by applicable domain, using independent normative, design, implementation, test, verification and operational axes. No numeric KPI or market exclusivity claim is adopted. Measure usability, isolation, provenance, cost and recovery against actual baselines. Policies, schema changes, provider choices, legal procedures and technical enforcement require separate review/ADR and permissions. R1 inventory precedes implementation decisions; the operational tracks remain independent.

## Source hierarchy
- [docs/brand/constitution.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/brand/constitution.md)
- [docs/platform-philosophy-v3.1.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/platform-philosophy-v3.1.md)
- [docs/platform-philosophy-v4.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/platform-philosophy-v4.md)
- [docs/platform-philosophy-v4.1.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/platform-philosophy-v4.1.md)
- [docs/architecture/platform-contract.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/architecture/platform-contract.md)
- [docs/architecture/platform-app-contract.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/architecture/platform-app-contract.md)
- [docs/adr/001-vorneq-trust-infrastructure.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/adr/001-vorneq-trust-infrastructure.md)
- [docs/adr/010-installable-platform-app-contract.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/adr/010-installable-platform-app-contract.md)
- [docs/adr/011-app-launcher-capability-bus-workspace-shell.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/adr/011-app-launcher-capability-bus-workspace-shell.md)
- [docs/adr/012-executable-capabilities.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/adr/012-executable-capabilities.md)
- [docs/product/user-control-principles.md](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/product/user-control-principles.md)

Implementation, merge, deploy, paid calls and live migration authorization: NONE. LIVE_RELEASE_HOLD=PRESERVED.
