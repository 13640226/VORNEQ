# R4-FIX-14: restricted-runtime hardening candidate

Status: DRAFT / OPERATIONAL HOLD. This is a deliberately bounded candidate,
not the integration or authorization of the FIN12 financial trust protocol.

## Transfer from FIX13

Base: 1ae1e94f7cd373a726db0fbe4bd282cce768ae76

The sealed local FIX13 laboratory reported 3,235 baseline PostgreSQL tests
(3,217 passed, 18 skipped), 110 ACL controls and 11 adversarial controls.
The separate integrated synthetic target reported 210 signed events, 105
intents, 105 terminal receipts, 288 signed observations, 12 recovery grants
and 66 durable SQL acknowledgements. These results are parent evidence,
not CI evidence on this candidate.

Parent master SHA-256:
fd5bf2fb867a9456bfe2d420dc2ebbe838fbd4c442809bc49a9d55d578a915bf

This candidate transfers only two runtime changes from the verified overlay:

- Fresh minimal actor projection at each image-worker authorization gate,
  rather than reusing a cached related user or reading password fields.
- Ledger settle/release writes limited to the six mutable terminal columns;
  preserve reservation identity and existing atomic/idempotent behavior.

Added regression tests exercise revocation after reservation, minimal actor
projection, missing actors, and exact terminal SQL write columns.

## Explicit non-scope / blockers

No live settings, owner grants, provider enablement, schema, role grants,
migration, deploy, paid request or workflow change. Existing image and
ledger enablement defaults and release gates are unchanged. No laboratory
environment marker, generated keys, evidence archives, tokens, database
credentials, fixed test roles, synthetic provider services or SQL authority
provisioning scripts are included in Git.

FIN12's synthetic Anchor, Observer, Recovery and ACK services still need
portable provisioning, independent trust boundaries, complete integration
with operational App/Worker/Gateway/Provider/Ledger, secure deployment
identity and crash/recovery qualification. Worker Claim and Heartbeat were
tested against synthetic ACL and fencing, but were not routed through the
Anchor. Host-level coordinated rollback and physical independence remain
unproven. This candidate cannot remove LIVE_RELEASE_HOLD.

Official SQLite/PostgreSQL CI and Security Audit must qualify the exact
candidate commit. A successful baseline regression is not evidence that
the FIN12 protocol is integrated. No merge or deploy is authorized by this
document.
