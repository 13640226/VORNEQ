# Merge Authorization Threat Model V2.2

**Status: DESIGN ONLY**

## Assets

Owner signing authority; authorization payloads; ledger events and sequence registry; fencing/generation state; external anchors/checkpoints; GitHub PR/head/base identity; ruleset and check evidence; merge outcome receipts; backup keys and recovery evidence.

## Adversaries and failure modes

Consider compromised non-Owner evaluator, stale evaluator, compromised GitHub integration, ledger writer, anchor provider, signing key, backup key, compromised Owner, colluding verifiers, replayed request, duplicate request, concurrent revoke/consume, delayed or reordered events, anchor rollback/equivocation, API outage and partial crash.

## Controls and limits

- Signed SHA-bound Owner authorization and domain-separated JCS payloads mitigate forgery/replay but do not protect against a compromised Owner signing key.
- A second verifier can mitigate a compromised non-Owner evaluator or integration if independently administered and independently provisioned. It does NOT mitigate Owner compromise, shared credential compromise, collusion, or common-mode infrastructure failure.
- External anchors and checkpoints improve tamper evidence; they do not prevent an authorized actor from signing malicious content.
- SERIALIZABLE transactions, unique idempotency constraints, monotonic sequence and fencing mitigate races and stale writers; they do not resolve incorrect policy or compromised trust roots.
- GitHub rulesets constrain repository actions only to the extent verified in GitHub's authoritative configuration and enforcement surfaces.

## Owner compromise

If Owner compromise is suspected: disable authorization issuance; quarantine all active authorizations; preserve signed events and anchor receipts; revoke compromised key through independent recovery; re-establish Owner identity out-of-band; independently review the compromise window; require new generations. No second-verifier check may be represented as sufficient mitigation for Owner compromise.

## Residual risk

Common-mode compromise of Owner and backup key, GitHub platform compromise, malicious repository administrators, anchor provider collusion, and the final API-to-merge race remain residual risks. C02 and SC_07 remain OPEN_CRITICAL until their own closure evidence is independently accepted.


## Base-SHA external-boundary residual

The merge API's documented sha precondition applies to the PR head SHA, not the base SHA. A final base-SHA readback is required, but a base change after that readback and before GitHub acceptance remains a residual (RR-14 / MA-T83). No database isolation or fencing mechanism can be represented as an atomic GitHub base-SHA precondition.
