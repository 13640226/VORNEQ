# VORNEQ — Philosophical Threat Model and Conflict Resolution

**Status:** PROPOSED / DESIGN ONLY · 2026-12-13 · Issue #843 · Historical source snapshot `39dcbf4e3b0b514b97476b69b72017331614732d`. No operational authorization.

## Threat registry
The 30 historical threat topics remain explicit. Primary groups aid navigation, not elimination. Secondary relationships are expected (e.g. Financial Authority Capture relates to governance and commercial capture); no threat is claimed mitigated. Proposed owner is the relevant domain with governance escalation; actual ownership remains pending. Test evidence is not present. For each threat, threats.json records scenario, protected asset, actor class, preventive/detective/response controls, governance, evidence requirement and residual risk.

| ID | Threat / group | Scenario | Prevention | Detection | Response | Residual risk |
|---|---|---|---|---|---|---|
| THR-01 | Epistemic Capture / Knowledge | Single source treated as final authority | Source diversity, disclose exclusivity | Source dependency audit | Qualify or correct affected claims | Exclusive evidence may remain |
| THR-02 | Platform Capture / Power | One operator can deny access or control core infrastructure | Scoped authority, export, exit plans | Concentration and access audit | Restore access or qualified migration | Central components remain |
| THR-03 | Commercial Capture / Economy | Payment covertly changes organic ranking or policy | Separate paid placements and governance grants | Ranking and sponsorship audit | Remove influence, correct labels | Market pressure |
| THR-04 | Governance Capture / Power | Privileged actor weakens foundational safeguards | Versioned decisions, conflicts and independent review | Amendment and authority audit | Hold unsafe change, review | Owner dependency |
| THR-05 | Ideological Capture / Knowledge | A worldview suppresses reasoned dissent | Pluralistic source and moderation rules | Review disputed moderation patterns | Correct rules and review decisions | Cultural bias |
| THR-06 | AI Authority Capture / AI | Model grants itself powers or settles contested truth | Independent authority and typed evidence | Grant and decision trace audit | Revoke scope, contain affected paths | Automation dependence |
| THR-07 | Identity Lock-In / Power | User cannot move eligible identity/data | Documented export and open formats | Round-trip and completeness tests | Fix export and assist migration | Network effects |
| THR-08 | Evidence Manipulation / Evidence | Forged or selectively altered evidence used in decision | Provenance, integrity and independent verification | Signature and content consistency checks | Quarantine, correct and reconcile | Compromised source |
| THR-09 | Commercial Bias / Economy | Sponsor influences answer or recommendation | Separate commercial and epistemic systems | Compare sponsored and organic behavior | Disclose and remove bias | Indirect incentives |
| THR-10 | Privacy Erosion / Privacy | Data reused beyond declared purpose | Minimization, scope and retention | Data-flow and purpose audit | Restrict, erase where lawful, notify if needed | Inference risks |
| THR-11 | Surveillance Expansion / Privacy | Monitoring grows into disproportionate tracking | Purpose limits and access controls | Telemetry and access review | Disable unnecessary collection | External legal demands |
| THR-12 | Monopoly Formation / Economy | Network effects and exclusive dependencies exclude alternatives | Interoperability, fair access and exit | Concentration and dependency review | Reduce exclusivity where feasible | Network effects |
| THR-13 | Human Autonomy Loss / Autonomy | Defaults or AI pressure remove meaningful choice | Opt-out and meaningful human control | UX and decision impact review | Restore choice and correct design | Habit and dependence |
| THR-14 | Founder Dependency / Power | Founder absence blocks critical decisions | Documented succession, recovery and delegation | Continuity exercise | Invoke approved succession process | Unresolved legal ownership |
| THR-15 | Mission Drift / Power | Incremental policy changes undermine mission | Versioned philosophy and impact review | Mission-to-change traceability | Reassess and reverse where safe | Gradual drift |
| THR-16 | Provider Lock-In / Power | Provider-specific state prevents safe substitution | Portable contracts and substitution tests | Dependency and migration drills | Qualified migration or disclose hold | Unique provider capabilities |
| THR-17 | Financial Authority Capture / Finance | Execution actor acquires admission or settlement authority | Independent DB-enforced admission and role isolation | ACL and transaction audit | Stop protected mutations, reconcile | Infrastructure admin compromise |
| THR-18 | Audit Manipulation / Evidence | Audit trail altered or suppressed | Scoped append-oriented records and independent integrity checks | Gap, digest and cross-source checks | Preserve originals, investigate and reconcile | Compromised signing authority |
| THR-19 | Artificial Consensus / Knowledge | Correlated AI outputs are mistaken for proof | Independent source and method checks | Correlation and provenance review | Label disagreement and uncertainty | Shared training data |
| THR-20 | Algorithmic Manipulation / Autonomy | Ranking steers behavior covertly | Purpose-limited ranking, non-deceptive UX | Behavior and ranking audits | Disable or revise ranking | Subtle influence |
| THR-21 | Constitutional Manipulation / Power | Amendment procedure used to bypass protected commitments | Explicit change record and review | Diff and authorization check | Hold unqualified change | Limited independent enforcement |
| THR-22 | Model Dependency / AI | One AI model failure disables workflows | Reviewed adapters and graceful degradation | Provider failure/substitution test | Disable unsafe capability or qualified fallback | Fallback quality variance |
| THR-23 | Cultural Domination / Knowledge | Language or cultural defaults exclude perspectives | Localization, pluralism and accessible participation | Review language and moderation coverage | Correct design and translation | Incomplete cultural coverage |
| THR-24 | Accessibility Exclusion / Autonomy | Disabled users cannot exercise rights | Accessible UI and alternative support | Assistive technology and user testing | Remediate barriers | Device and context variance |
| THR-25 | Knowledge Monoculture / Knowledge | Repeated sources narrow available knowledge | Diverse provenance and critical inquiry | Source overlap review | Add or disclose missing perspectives | Unequal source availability |
| THR-26 | Unaccountable Automation / AI | Agent executes outside delegated scope | Bounded grants, revocation and deterministic checks | Tool/action trace review | Revoke, contain and reconcile | External side effects |
| THR-27 | Evidence Laundering / Evidence | Unverified AI output presented as independent evidence | Provenance chain and evidence status separation | Trace source ancestry | Correct status and downstream decisions | Undisclosed upstream origin |
| THR-28 | Metric Manipulation / Evidence | Selective reporting inflates performance or coverage | Structured denominators, raw evidence and reproducibility | Recompute metrics and inspect exclusions | Correct report and repeat test | Measurement blind spots |
| THR-29 | Security Theater / Evidence | Superficial checks substitute for real security | Threat-driven behavioral and adversarial qualification | Independent negative-test review | Withdraw claim and repair test | Unknown attack paths |
| THR-30 | Philosophical Dogmatism / Knowledge | Philosophy insulated from criticism | Open critique, versioned reasoned amendments | Review dissent and changes | Reconsider principle with evidence | Institutional inertia |

## Conflict resolution procedure
Identify affected people, purpose, legal obligations, authority, alternatives, threats and rights; establish a minimum protection; choose the least intrusive effective measure; record reasons, dissent and evidence; enable review; verify outcomes. The responsible domain handles ordinary decisions; cross-domain/constitutional issues require scoped governance review. No balancing permits bypassing mandatory law or critical gates.

| Conflict | Minimum protection and proposed resolution |
|---|---|
| Information freedom / privacy | Minimize and redact personal data; lawful access review |
| Transparency / security | Explain decisions without leaking sensitive controls; scoped independent review |
| Portability / audit | Provide eligible extracts and protect third parties; preserve justified evidence |
| Immutability / correction | Correct with linked version or compensating event; lawful deletion separately |
| Speech / safety | Protect reasoned expression; proportionate action on harmful conduct with review |
| Sovereignty / interoperability | Reviewed contracts and controllable dependencies, not isolation |
| Innovation / security | Test in bounded LAB; no bypass of critical gate |
| Autonomy / responsibility | Informed choices; prevent unauthorized impact on others |
| AI autonomy / human authority | Bounded delegation, revocation and independent admission |
| Profit / mission | Transparent pricing, no purchase of trust or constitutional authority |
| Efficiency / auditability | Keep essential evidence; optimize without weakening assurance |
| Fail-closed / availability | Contain, preserve safe paths and escalate; no time-based release |
| Ownership / accountability | Record decision and conflicts; legal and technical limits persist |
| Universal access / cultural plurality | Localize, avoid imposing one worldview; uphold basic protections |
| Memory / privacy | Purpose-bound retention and user controls |
| Usability / security complexity | Accessible safe defaults; no unnecessary burden or hidden bypass |
| Speed / quality | Risk-based qualification, no reduction of required coverage |
| Historical evidence / erasure | Minimize identifying details and retain only justified records |
| Creative freedom / IP | Respect rights and licenses; transparent provenance and dispute review |

## Recovery and review
Contain immediately where necessary; preserve evidence lawfully; assess affected scope and notify appropriate parties when required; select recovery method; independently validate controls and reconcile financial/external effects; obtain distinct authorization before activation. A deadline triggers escalation, not release. Documented control does not establish effectiveness.
