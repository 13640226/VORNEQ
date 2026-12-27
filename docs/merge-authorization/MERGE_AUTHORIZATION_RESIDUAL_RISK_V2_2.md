# Merge Authorization Residual Risk Register V2.2

**Status: DESIGN ONLY**

| ID | Risk | Treatment | Residual status |
|---|---|---|---|
| RR-01 | App-specific ruleset binding not fully evidenced | Resolve integration_id 15368 to authoritative App identity and verify enforcement | UNKNOWN |
| RR-02 | Owner compromise defeats Owner-authorized controls | Out-of-band identity recovery, quarantine, backup key; second verifier is not mitigation | OPEN |
| RR-03 | Anchor outage prevents authorization | Disable authorization and block merge | OPEN fail-closed availability dependency; no Owner acceptance recorded |
| RR-04 | Anchor rollback/equivocation | Checkpoints, external receipts, quarantine and Owner recovery | OPEN until recovery independently verified |
| RR-05 | 1M-event chain walk-back cost | Periodic checkpoint every 1,000 events plus mandatory fresh exact-tip anchor before every CONSUME | Design proposal; performance unmeasured |
| RR-06 | Owner unavailable during quarantine | Keep quarantine; require Owner recovery | OPEN operational dependency; no Owner acceptance recorded |
| RR-07 | Base SHA changes frequently with Queue OFF | Require fresh authorization; Owner may later choose Auto-Reauth | OPEN operational cost; no Owner acceptance recorded |
| RR-08 | Race between final cancellation/hold/target readback and GitHub accepting the merge request; post-CONSUME revocation cannot atomically fence GitHub | Final pre-submit cancellation/hold/target readback, expected-head precondition where supported, at-most-once submission and exact outcome reconciliation | OPEN residual; stronger cancellation guarantee not provided without GitHub-side atomic fencing/gateway |
| RR-09 | RFC 8785 implementation divergence | Published vectors and independent implementations | Unverified until tested |
| RR-10 | Common-mode verifier/credential compromise | Independent administration and credentials | OPEN |
| RR-11 | Backup key and Owner key both compromised | Out-of-band re-enrollment and quarantine | Residual high-impact risk |
| RR-12 | GitHub API access does not expose branch protection to integration | Obtain authorized Admin readback | UNKNOWN |
| RR-13 | Anchor service fails after CONSUME commit but before GitHub submission | Require post-CONSUME anchor; do not submit; quarantine consumed authorization and never replay | OPEN availability/recovery risk; Owner recovery required |
| RR-14 | Base SHA changes after final pre-submit readback but before GitHub accepts the merge request | Re-read and compare base immediately before submission (MA-T81); GitHub merge sha precondition binds PR head only, not base; document no atomic base-SHA guard (MA-T83) | OPEN residual; cannot be eliminated by current documented merge API precondition or database fencing |
| RR-15 | Authorization expiry (MA-T03) depends on wall-clock time although event ordering is sequence-based | Define trusted UTC time source, explicit permitted skew/tolerance, boundary semantics and deterministic synthetic clock fixtures before implementation qualification | OPEN; no clock source or skew bound is verified in this design candidate |

## Governance

No risk in this register is Owner-accepted in this candidate. Any future risk acceptance requires a separate, explicit, traceable Owner decision record tied to the exact risk ID and candidate SHA. No entry here waives C02 or SC_07; OPEN_CRITICAL remains open. Documented operational consequences are not risk acceptance or qualification.
