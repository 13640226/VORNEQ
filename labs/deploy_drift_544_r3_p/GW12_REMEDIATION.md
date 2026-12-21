# GW12 remediation contract

Run 50703822039 / candidate 1e62e9dd865b658977ea3084024a514059b60065: CI success means the known unsigned admission negative control reproduced. Independent artifact verification pending.

RELEASE_GATE=NO_GO. No operational changes authorized.

Required design: revoke legacy direct admission from gateway principals; only a protected verifier may authorize consumption. Verification must bind canonical payload, epoch, generation, nonce, authority and three distinct pinned witness keys. Key lifecycle and HOLD must be checked atomically with consumption. A caller-supplied verified flag or shared gateway credential is not proof. No fallback to legacy path. Unknown commits require durable reconciliation, never automatic retry.

Acceptance: unsigned direct calls denied; valid signed admission accepted exactly once; invalid signature, missing/duplicate witnesses, stale generation, revoked keys, HOLD and replay denied; deterministic revocation races; effective privilege readback with independent logins. Existing negative control remains evidence of the defect until a replacement candidate passes the denial oracle. Hardware anti-rollback remains separate and open.

Design only; no claim of implementation or qualification.
