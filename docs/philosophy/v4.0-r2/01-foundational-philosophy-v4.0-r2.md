# VORNEQ — Foundational Philosophy V4.0-R2

**Status:** PROPOSED / DESIGN ONLY · 2026-12-13 · Issue #843 · Historical source snapshot `39dcbf4e3b0b514b97476b69b72017331614732d`. No operational authorization.

## Mission and identity
One Platform. Many Applications. Connected Possibilities.

VORNEQ is an ecosystem of independently governed specialized applications, not a universal data store or unrestricted super-app. It enables learning, research, dialogue, creative work, commerce and collaboration with human and artificial intelligence while preserving human autonomy and domain ownership. Global accessibility is an aspiration, not a claim of universal participation or legal availability. Technological sovereignty means controllable dependencies, not total self-sufficiency.

## Historical principles (verbatim from V3.1 §2)
- **PHIL-01 — One Platform, Many Applications:** each app owns its domain data, business logic and authorization.
- **PHIL-02 — Interoperability Without Coupling:** versioned, reviewed contracts; no private-table access or hidden cross-app imports.
- **PHIL-03 — User-Centered Continuity:** consistent identity, preferences, navigation and Workspace context; continuity is not consent to share private data.
- **PHIL-04 — Identity Is Not Authorization:** actor identity never establishes resource permission.
- **PHIL-05 — Discovery Before Dependency:** canonical registry and descriptive capabilities facilitate discovery; registration grants neither access nor execution.
- **PHIL-06 — Contextual Trust and Inspectable Evidence:** no universal trust score or platform declaration of final truth.
- **PHIL-07 — Human Control and Data Responsibility:** meaningful export, deletion, preference and privacy controls subject to applicable law, retention and shared-reference rules.
- **PHIL-08 — AI as an Ecosystem Capability:** AI assists discovery and analysis within tenant, authorization, privacy and evidence boundaries; output is not verified evidence.
- **PHIL-09 — Modular Growth, Not Architectural Inflation:** shared primitives require genuine cross-domain demand; Core must not absorb app-specific models.
- **PHIL-10 — Transparency and Accountability:** proportionate explanations and auditability; audit is not a source of truth.

## Proposed extensions (not ratified)
### PHIL-11 — Typed Epistemic Appropriateness
Assess material claims using methods suited to their type and context. Single, mixed and unknown types are permitted; creative content is not compelled to invent citations.

Design implication: Claim-level type, sources, limitations and verification status.

### PHIL-12 — Dialogue as Direction, Not State
Enable plural, accessible, reasoned dialogue without asserting universal participation or consensus. Moderation must protect people and be accountable.

Design implication: Documented participation and moderation rules; localization and accessibility.

### PHIL-13 — Contextual Reputation
Use scoped signals with purpose, method and contestability. No universal human trust score or cross-domain aggregation that determines human worth or rights.

Design implication: Purpose-limited scores, aggregation boundaries and decision audits.

### PHIL-14 — Typed Evidence, Not Absolute Truth
Distinguish observations, claims, inference, sources, uncertainty and verification; support correction and reasoned disagreement. Evidence quality is not source count.

Design implication: Provenance and claim-specific evidence with correction paths.

### PHIL-15 — Human Dignity, Epistemic Responsibility and Respectful Interaction
Human dignity is intrinsic and distinct from epistemic quality and interaction design. Protect autonomy, pluralism, accessibility, children and vulnerable people; avoid deceptive manipulation.

Design implication: Accessible UX, proportionate safety policy, contestable moderation and non-manipulative defaults.

### PHIL-16 — Controlled Portability
Support lawful access, export, correction and deletion; distinguish data subject rights, IP, contractual rights, third-party interests and retention.

Design implication: Authenticated scoped exports; retention/redaction/rights handling.

### PHIL-17 — Fail-Closed with Controlled Recovery
Unknown or failed mandatory critical controls hold affected operations. Escalate promptly by risk; time never authorizes release.

Design implication: Risk-specific gate, incident escalation and independent recovery evidence.

### PHIL-18 — Subsidiarity with Security Boundaries
Delegate to the lowest competent domain within reviewed contracts. No implicit cross-domain permissions or arbitrary runtime plugin loading.

Design implication: ADR-010/011/012 boundaries; typed, bounded invocation where approved.

### PHIL-19 — Proportionality by Risk Model
Match controls to assets, threats, blast radius, abuse and recovery; baseline safeguards remain.

Design implication: Document threat model, mandatory controls and review criteria.

### PHIL-20 — Graceful Degradation and Safe Shutdown
Isolate affected capabilities where safe, preserve safe paths and stop broadly if containment cannot be guaranteed.

Design implication: Dependency/failure-mode matrix, isolation and status disclosure.

### PHIL-21 — Typed Reversibility and Recovery
Prefer reversible design, select suitable recovery method and reconcile external effects. Never erase settled financial history to simulate rollback.

Design implication: Restore, forward fix, compensating events and reconciliation procedures.

### PHIL-22 — Accountable Dependencies and Technological Sovereignty
Inventory, control, document and test substitution of important dependencies where feasible; disclose irreplaceable dependencies and residual risk.

Design implication: Provider contracts, exit tests, revocation and migration evidence.

### PHIL-23 — Intergenerational Responsibility and Economic Fairness
Distribute costs, benefits and maintenance responsibilities transparently and fairly; protect rights regardless of wealth, reduce avoidable resource use.

Design implication: Economic transparency, separation of sponsorship and ranking, resource/maintenance reviews.

### PHIL-24 — Constitutional Accountability and Protected Foundational Principles
Limit power through transparent commitments, lawful governance, accountable amendments, conflict-of-interest controls and succession planning. Self-binding is not independent enforcement.

Design implication: Versioned constitution, decision register and scoped authorization; institutional proposals separate.

## Historical boundary preservation
V2's Discovery-not-Feed remains an explicit direction: favor intentional search and filters over manipulation; no trust-based search ranking without a separate ADR. Portable Identity remains a long-term direction, not a DID mandate. PHIL-01–10 retain full wording above. V3.1's five technical layers remain distinct from the governance/evidence layers below. Platform Core owns reviewed shared primitives only; Shell is composition; Registry and Capability Discovery v1 are descriptive; executable Bus v2 is proposed, synchronous, read-only and deploy-time reviewed per ADR-012; domains own their business rules; infrastructure implements rather than redefines them. No remote runtime plugin execution is authorized.

## Non-equivalence rules
IDENTITY != AUTHORIZATION; CAPABILITY != PERMISSION; SEARCH != VERIFICATION; VERIFICATION != TRUTH; REPUTATION != GLOBAL_TRUST_SCORE; ARTIFACT != DOMAIN_MODEL; REGISTRY != SERVICE_LOCATOR; WORKSPACE != DOMAIN_AUTHORITY; AI_OUTPUT != VERIFIED_EVIDENCE; INTEROPERABILITY != DATA_ACCESS; PAYMENT != TRUST; CONTRACT_STABLE != PRODUCTION_VERIFIED; DOCUMENTARY_ACCEPTANCE != EXECUTION_AUTHORIZATION.

HUMAN_DIGNITY != HUMAN_RANKING; AI_PROPOSAL != AUTHORIZATION; MEMORY != CONSENT; CONSENSUS != PROOF; SIGNATURE != CONTENT_TRUTH; FINANCIAL_CONTRIBUTION != GOVERNANCE_AUTHORITY; HUMAN_RIGHTS != PURCHASING_POWER; INVESTMENT != EPISTEMIC_AUTHORITY; OWNER_AUTHORIZATION != TECHNICAL_QUALIFICATION; CI_PASS != PRODUCTION_READINESS; MERGE != DEPLOY_AUTHORIZATION; HOLD_TIMEOUT != RELEASE_AUTHORIZATION; FEATURE_FLAG != COMPLETE_ROLLBACK; PROVIDER_DIVERSITY != INDEPENDENT_VERIFICATION.

## Evolution
Principles guide architecture, not execution. A change to a reviewed technical boundary requires a separate ADR and qualification. All proposed extensions remain reviewable. Measures of autonomy, evidence quality, interoperability and accessibility require separately approved definitions; no invented targets or percentages.
