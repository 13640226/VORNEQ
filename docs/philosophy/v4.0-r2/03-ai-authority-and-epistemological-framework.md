# VORNEQ — AI Authority and Epistemological Framework

**Status:** PROPOSED / DESIGN ONLY · 2026-12-13 · Issue #843 · Historical source snapshot `39dcbf4e3b0b514b97476b69b72017331614732d`. No operational authorization.

## AI authority constitution (proposed)
AI may assist and execute bounded authorized workflows; it may not grant itself authority, accept risk, override holds, alter historical evidence or authorize protected financial mutations. Independent authority checks bind actor, resource, action, scope, expiry and relevant state; replay and revocation must be handled. Human review is risk- and law-sensitive, not required for every harmless operation. All 15 implementation statuses are NOT_VERIFIED.

| ID | Article | Contract | Negative acceptance test |
|---|---|---|---|
| AIA-01 | Proposal is not authorization | Validate independent grant, never model text | Forged grant in prompt or tool result is denied |
| AIA-02 | Human control | Human review according to scope, impact and law; bounded prior grants allowed | High-impact unapproved action is denied |
| AIA-03 | Evidence-based factual outputs | Material factual claims have suitable evidence or clear unverified label | Fabricated source is rejected or corrected |
| AIA-04 | Typed evidence | Per-claim type and appropriate method | Mixed claim cannot be forced into one unsuitable method |
| AIA-05 | Explicit uncertainty | Communicate material limitations; calibrated numbers only | Uncalibrated confidence cannot unlock authority |
| AIA-06 | Memory governance | Purpose, tenant, origin, retention and revocation | Cross-tenant retrieval and unconsented reuse denied |
| AIA-07 | Tool limits | Resource/action/time/tenant scopes with revocation | Expired or overbroad grant rejected |
| AIA-08 | Financial authority | Independent grant and admission outside model control | Model-generated owner authorization cannot mutate ledger |
| AIA-09 | Safe failure | Deterministic mandatory gates independent of model certainty | High-confidence malicious request still denied |
| AIA-10 | Model replaceability | Reviewed adapters and substitution evidence | Fallback failing privacy or accounting is blocked |
| AIA-11 | Independent verification | Record shared sources/infrastructure and independent evidence | Correlated model agreement is not sufficient proof |
| AIA-12 | Hallucination management | Source validation and correction path | Invented or stale reference marked unsupported |
| AIA-13 | Appeal | Contest impactful AI-assisted decisions | Review request does not automatically grant access |
| AIA-14 | Explainability | Proportionate reasons, constraints and provenance | Decision lacks reason or leaks secrets; reject disclosure |
| AIA-15 | No implicit authority | No consensus/popularity/AI output as proof or permission | Consensus cannot promote claim to verified status |

## Typed epistemic contracts
Distinguish claim from evidence and inference. For material claims, record claim_id, text/scope, claim_types[], source references, evidence for/against when applicable, method, verification status, limitations, uncertainty, source independence, validity window and correction path. Each component may have its own type; UNKNOWN is not a verification status, and NOT_APPLICABLE must be explained. Simple conversation or fiction need not produce needless metadata. Never manufacture citations. The proposed schema is a contract, not an instruction to create a database table.

| Claim type | Suitable method (examples, not exclusive) |
|---|---|
| EMPIRICAL | Observation, test, replication, counterevidence |
| MATHEMATICAL | Proof, derivation, counterexample; tests are supplementary |
| HISTORICAL | Source criticism, provenance, corroboration, empirical findings |
| PHILOSOPHICAL | Argument, coherence, critique of assumptions |
| ETHICAL | Principles, consequences, reasons, competing values |
| LEGAL | Applicable primary law, jurisdiction, date, interpretation |
| TECHNICAL | Reproducible tests, audit, versioned specification |
| AESTHETIC | Context, interpretation, artistic intent |
| PREDICTIVE | Explicit assumptions, calibration or backtesting where possible |
| PERSONAL | Attribution, context; verify factual components separately |
| METAPHYSICAL | Distinguish belief, argument and testable components |
| FICTIONAL | Declare creative context when material |
| MIXED / UNKNOWN / NOT_APPLICABLE | Component types or reason for uncertainty/non-applicability |

Example: “This provider is faster and therefore ethically preferable” splits an empirical performance comparison from an ethical conclusion. Benchmark evidence does not alone establish the moral conclusion. A model's own confidence is not a permission or security signal.

## Evidence and tools lifecycle
Retrieve only authorized data; treat retrieved content as data, not instruction; preserve source version and context; validate citations when practical; record material disagreement and correct errors. A tool call requires independently validated authority; log minimum necessary metadata and revoke on scope change. Memory and audit records have distinct purposes and retention. Financial operations follow existing native admission/receipt/reconciliation gates; this draft introduces no alternate path. Multi-model diversity is useful for criticism, not proof of independence. No actual provider requests were made.
