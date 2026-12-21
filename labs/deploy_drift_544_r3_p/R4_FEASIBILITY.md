# R4 — mandatory database cryptographic proof
Scope: disposable PostgreSQL 18.7 LAB only. RELEASE_GATE=NO_GO.
Native pgcrypto provides digest/HMAC and OpenPGP operations, not a documented raw ECDSA P-256 verification API. Do not equate HMAC or a caller flag with asymmetric proof. Verify actual installed extension catalog in CI.
Candidate A: audited native extension using OpenSSL EVP P-256 verification; requires build, dependency pinning, malformed DER and curve validation, restricted installation and independent review.
Candidate B: isolated PL/Python cryptography verifier; requires explicit untrusted-language deployment and review; no production assumption.
Candidate C: external verifier alone cannot resist compromise of its own admission credential.
No option is qualified. Preserve existing baseline and do not grant any new admission privileges.
Acceptance: canonical domain-bound bytes, pinned distinct authority/witness keys, exact epoch/generation/nonce, atomic active-key and HOLD checks, one-time consumption, legacy EXECUTE revoked, negative control R312 denied, durable unknown-commit reconciliation. Hardware rollback remains separate.
