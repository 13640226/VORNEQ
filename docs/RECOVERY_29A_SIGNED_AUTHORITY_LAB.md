# RECOVERY-29A / 28F-C1 — signed destination admission LAB candidate

Parent #820 b9092b947f1042d034a59e0bb5d7e0fa59d86e3f, main 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54.
Parent four workflows passed; CI 49138353135, PG18.7 (180007) Python 3.12
job 151157249903: 3993 tests, 3969 non-skipped successes, 24 skips, no
failures/errors; separate two-test invocation excluded. Existing conditional
Chat job skipped. This is parent evidence, not execution of C1.

This candidate adds a test-only Python Ed25519 verification bridge for the
existing disposable B2 destination COPY boundary. A separately generated
fixture signer supplies a domain-separated signed envelope. The verifier
uses a pinned public key, rejects wrong signatures, binds exact body and
local before-state digests, database pair, writer role/PID/top-level xid,
operation, grant/attempt/nonce and short expiry. Only after verification
does it open the existing scoped issuer connection. Native SQL retains
its snapshot CAS and single-use admission checks. Two additive native
test methods exercise signed copy/commit/readback/replay denial and four
negative admission cases. Existing product code and prior test methods
remain intact. No external keys or credentials, no live database or paid
calls; existing disposable-only guards remain mandatory.

Limitations: the signer and verifier share the synthetic test process;
the fixture still holds issuer credentials, and the original B2 issuer
function does not enforce a cryptographic signature in PostgreSQL.
This does not qualify separate physical trust domains, hostile issuer
resistance, native signature verification, remote ACK/rollback evidence,
fresh independent post-commit observation, ambiguous-attempt recovery,
or product integration. Existing B1/B2 gaps remain. Signed COPY is a
bounded first slice only. Fresh exact-head native CI required; no PASS
claimed for the new tests.

MERGE_QUALIFICATION=HOLD
OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
