# OPS-06B2C — Offline identity evidence hardening

Status: laboratory candidate, not operational authentication.
Base: 7f0937379591eb4faccb8c85b01af78296fc280a.

The owner-local identity audit script was reviewed separately. Its original
SHA-256 was 136826C1AA7EE8033B4D011C34E34940D1A93FC658DE6E45F4330FF21CAB9DB4.
The original file remains unchanged. This PR does not ship its credential
handling or bypass any restricted tool operation. No real identifiers,
private keys, installation tokens or private-repository details are embedded.

## Implemented offline evidence checks

- Explicit synthetic role-specific App, installation, owner and repository pins.
- Separate writer and observer identities; exact expected permissions.
- Compare both installation observations; reject broad repository selection,
  suspension, unexpected identities, missing fields and extra installations.
- Treat absent/null App visibility as UNKNOWN, never as private.
- A selected installation does not prove that exactly one repository is selected.
  Installation repository count and token scope remain UNVERIFIED.
- Validate synthetic ACL evidence, including protected parent and non-reparse
  file, ownership, no additional ACEs, and disabled inheritance.
- Compare complete expected provisioning Ruleset details and all six effective
  rules, including their source, exact branch conditions and zero bypass actors.
- Reject duplicate JSON keys, explicit nonfinite constants and oversized input.
- Always return authorization HOLD; no networking or credential handling.

## Limits and remaining gates

This is an offline evidence validator. It neither measures live filesystem
ACLs atomically at key use nor authenticates observations. It does not mint,
revoke, inspect or store tokens. Consequently token issuance scope, lost
response handling, revocation confirmation, actual App visibility and live
repository membership still require an independently authorized, supported
validation mechanism. The previous tool restriction remains in force.
No instructions to circumvent it are included.

The fixture's ACL fields cannot prove independent trust domains or protection
against privileged Windows users. A signed independent Witness, key custody,
authentic outcome evidence and real CAS remain unsatisfied. The empty anchor
repository and provisioning lock remain unchanged. No Genesis or live
authorization is created. Existing application C02 hard stop and
LIVE_RELEASE_HOLD are preserved.

## Tests

17 additional unittest cases cover positive fixture matching, unknown
visibility, pinned identity and permission drift, selected-installation
scope, missing/suspended evidence, identity separation, malformed JSON,
synthetic ACL checks, exact Ruleset and effective-rule comparison.
The existing offline anchor CI suite increases its floor from 101 to 118.
No dependencies added; no live integration entrypoint introduced.
