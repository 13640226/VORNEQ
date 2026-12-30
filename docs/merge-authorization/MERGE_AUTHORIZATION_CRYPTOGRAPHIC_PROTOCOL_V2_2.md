# Merge Authorization Cryptographic Protocol V2.2

**Status: DESIGN ONLY — no keys generated, enrolled, rotated or used.**

## Canonical signed representation

Serialize the signed authorization payload using RFC 8785 JSON Canonicalization Scheme (JCS). Define a versioned domain-separation prefix, for example `VORNEQ-MERGE-AUTHORIZATION\0V2.2\0`, and sign the exact concatenation of the prefix and canonical UTF-8 bytes. The protocol must publish test vectors covering key ordering, Unicode, numeric edge cases, escaping, null/omitted fields and invalid duplicate keys. Independent implementations must produce identical canonical bytes and signatures.

The signed payload must include every security-relevant field: schema/policy version, repository identity, PR number, head SHA, base SHA observed, target branch, owner subject, authorization ID, generation, fencing token, issue/expiry times, nonce, idempotency key, allowed merge method and signing key ID. No security-relevant field may be added outside the signed envelope.

## Ed25519 key lifecycle

Enrollment requires explicit Owner identity proof and out-of-band verification of the public-key fingerprint. Keep an independently protected backup/recovery key. Rotation is authorized by the current trusted key only when that key is not suspected compromised.

If the old key is compromised, it MUST NOT authorize its own replacement. Recovery requires either a signature from a separately enrolled backup key or an out-of-band Owner verification ceremony with independently recorded evidence. Compromise triggers immediate quarantine/revocation of affected active authorizations and investigation of the compromise window.

Revocation records key ID, effective sequence, reason and evidence. Historical signatures remain verifiable against the historical trust state; revocation prevents future authorization, not retroactive rewriting of history.

## Verification

Reject unknown algorithms, key IDs, schema versions, non-canonical payloads, duplicate fields, invalid signatures, expired credentials and domain-separation mismatches. Key custody, backup, compromise drills and recovery remain unimplemented and unverified.
