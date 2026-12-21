# Approved design only
Authorization: OWNER-AUTH-544-R3-P-R8-20261221-01

NV01 Dedicated non-conflicting index; NV02 never modify Windows indices; NV03 authorized authority increments only; NV04 no automatic reset; NV05 independent epoch; NV06 quarantine after clear; NV07 rate limit; NV08 unknown result reconciliation, no blind retry; NV09 independent witness evidence; NV10 owner-approved recovery.

Key lifecycle: UNPROVISIONED -> PROVISIONED -> ATTESTED -> ACTIVE -> QUARANTINED -> RETIRED. Recovery requires a new epoch and independent authorization. ECDSA P-256/SHA-256 proposed; no silent migration from Ed25519. Hardware operations prohibited in this LAB. Joint rollback remains unresolved. No release qualification.
