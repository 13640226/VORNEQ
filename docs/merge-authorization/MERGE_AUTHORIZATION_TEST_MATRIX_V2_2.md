# Merge Authorization Test Matrix V2.2

**Status: TEST DESIGN ONLY — NONE OF THESE TESTS WERE EXECUTED.**

This matrix defines the MA-T01..MA-T82 identifier range. Within that range, 80 cases (all IDs except MA-T48 and MA-T66) are executable design cases; MA-T48 is NON_EXECUTABLE / RESIDUAL pending an observable independent-attestation and custody-root verification mechanism, and MA-T66 is DOCUMENTED RESIDUAL ONLY (not an executable pass/fail case). MA-T83 is an additional documented residual scenario, not an executable case. MA-T01..MA-T50 are reconciled against the Owner-supplied V2.1 D08 transcript; original repository provenance and official V2.1 baseline adoption remain UNKNOWN. MA-T51..MA-T72 cover V2.2 additions and protocol corrections PC-01..PC-03 (not DeepSeek source findings F-01..F-11). MA-T73..MA-T79 map the seven parser/API/ledger/anchor coverage gaps; MA-T80 is a separate stream-gate lease case and does not cover V2.1 MA-T46. MA-T81 and MA-T82 are defined executable design cases in this candidate; both remain NOT_TESTED and require separate LAB authorization before any execution. MA-T83 documents the post-final-readback base-SHA race. Every executable case requires isolated synthetic data, no production credentials, and separate LAB authorization.

| ID | Preconditions | Expected result |
|---|---|---|
| MA-T01 | Valid synthetic Owner key and payload | Signature verifies |
| MA-T02 | Altered signed field | Signature rejected |
| MA-T03 | Expired authorization | Reject |
| MA-T04 | Wrong repository identity | Reject |
| MA-T05 | Wrong PR number | Reject |
| MA-T06 | Changed head SHA | Reject |
| MA-T07 | Changed base SHA under Queue-OFF | Require fresh authorization |
| MA-T08 | Wrong target branch | Reject |
| MA-T09 | Missing Owner signature | Reject |
| MA-T10 | Unknown key ID | Reject |
| MA-T11 | Revoked key | Reject new authorization |
| MA-T12 | Invalid signature bytes | Reject |
| MA-T13 | Replayed nonce | Idempotent reject/no second consume |
| MA-T14 | Duplicate idempotency key | One durable outcome |
| MA-T15 | Concurrent duplicate requests with identical idempotency tuple/payload | Exactly one durable idempotent outcome; at most one CONSUMED transition; no RESERVED authorization state |
| MA-T16 | Two concurrent sequence allocations | Distinct ordered sequence values |
| MA-T17 | Duplicate sequence number injected | UNIQUE constraint rejects |
| MA-T18 | Stale generation | Reject transition |
| MA-T19 | Stale fencing token | Reject writer |
| MA-T20 | Missing required check | Reject |
| MA-T21 | Failing required check | Reject |
| MA-T22 | Pending required check | Reject |
| MA-T23 | Fixture `FIX-T23-CHECK-INTEGRATION`: expected synthetic integration ID 90001 for the required context; variants present (a) ID 90002, (b) null, (c) missing identity | Reject before consume in every variant; reason `WRONG_INTEGRATION` for (a) and `UNKNOWN_INTEGRATION` for (b) and (c); retain raw fixture evidence; never infer app identity from context name alone |
| MA-T24 | Ruleset unavailable | Fail closed |
| MA-T25 | Ruleset changed after evaluation | Re-evaluate; reject stale evidence |
| MA-T26 | Owner revoke before consume | Reject consume |
| MA-T27 | Consume wins serialization race | Single consume; reconcile outcome |
| MA-T28 | Anchor unavailable | Authorization disabled |
| MA-T29 | Anchor digest mismatch | Quarantine |
| MA-T30 | Anchor stale | Reject |
| MA-T31 | GitHub merge returns definitive success | Record MERGED |
| MA-T32 | GitHub merge returns definitive failure | Record MERGE_FAILED |
| MA-T33 | GitHub merge outcome ambiguous | Reconcile; never blind replay |
| MA-T34 | Evaluator crashes before consume | Full re-evaluation required |
| MA-T35 | Evaluator crashes after consume commit | Idempotency readback; no replay |
| MA-T36 | Ledger read unavailable | Fail closed |
| MA-T37 | Ledger write fails | No consume |
| MA-T38 | Serialization conflict | Retry whole transaction |
| MA-T39 | Retry budget exhausted | Fail closed and alert |
| MA-T40 | Invalid state transition, including variants from RECOVERY_CLOSED to ACTIVE or CONSUMED, from QUARANTINED to ACTIVE or CONSUMED, and replay of a closed authorization | Reject every variant; no state mutation |
| MA-T41 | Event timestamp out of order | Sequence order remains authoritative |
| MA-T42 | Event payload tampered | Digest/anchor verification fails |
| MA-T43 | Backup restore missing events | Reconciliation detects gap |
| MA-T44 | Key rotation signed by trusted old key | Accept under valid non-compromise path |
| MA-T45 | Key rotation signed only by compromised old key | Reject |
| MA-T46 | Backup-key recovery evidence valid | Permit recovery workflow only |
| MA-T47 | Second verifier unavailable | Fail closed |
| MA-T48 | Two verifier identities may share a compromised credential/key-custody root, but no observable attestation/custody-root mechanism is specified | NON_EXECUTABLE / RESIDUAL: do not claim `COMMON_MODE_DEPENDENCY_DETECTED`; exclude from executable denominator; verifier independence remains UNKNOWN pending a specified and independently verifiable mechanism |
| MA-T49 | PR merged but receipt delayed | Reconcile exact GitHub outcome |
| MA-T50 | Quarantined attempt: (a) Owner unavailable while operator, evaluator and timeout paths attempt release; (b) explicit evidenced Owner recovery decision | (a) Quarantine remains; every non-Owner/self-release attempt is denied and audited; no automatic timeout release. (b) Transition only to terminal, non-consumable RECOVERY_CLOSED |
| MA-T51 | Two ACTIVE authorizations for same target tuple | Second issuance atomically supersedes prior generation; never two ACTIVE |
| MA-T52 | MERGE_FAILED authorization retried | Reject; require new authorization with generation +1 |
| MA-T53 | REVOKE event arrives after MERGED | State remains MERGED; append audit-only event |
| MA-T54 | Events commit/arrive out of chronological order | Highest valid sequence_number determines state |
| MA-T55 | Isolation-policy negative test: a state-changing/idempotency operation is configured to run under READ COMMITTED | Reject before mutation with `ISOLATION_LEVEL_NOT_ALLOWED`; assert no ledger event, idempotency row or side effect. Classified as a configuration-policy test, not a concurrency race |
| MA-T56 | Same race under SERIALIZABLE | One durable outcome; loser retries whole transaction |
| MA-T57 | 1,000-event checkpoint boundary | Checkpoint digest and external anchor verify |
| MA-T58 | Anchor rollback after checkpoint | Notify Owner; quarantine all recent affected authorizations |
| MA-T59 | Anchor changes after initial check but before CONSUME | Immediate re-check detects change; consume blocked |
| MA-T60 | Owner key compromised during rotation | Old key cannot authorize replacement; backup-key or out-of-band recovery required |
| MA-T61 | Fewer than 1,000 events since periodic checkpoint; CONSUME requested | Force a fresh anchor receipt for the exact current ledger tip |
| MA-T62 | Event appended/revocation attempted during anchor publish | Shared stream gate serializes writer; anchored tip must equal tip at CONSUME commit |
| MA-T63 | Fixture `FIX-T63-ANCHOR-RECEIPT`: ledger tip is (stream S, sequence N+1, digest D2); variants: (a) receipt for (S,N,D1), (b) missing nonce, (c) queued-only publication, (d) wrong stream, (e) (S,N+1) with a digest other than D2 | Abort CONSUME in every variant and preserve receipt/response. (a)-(c): authorization stays ACTIVE with no state mutation. (d)-(e): transition ACTIVE to QUARANTINED |
| MA-T64 | REVOKE commits before CONSUME commit | REVOKE wins; CONSUME rejected |
| MA-T65 | REVOKE arrives after CONSUME commit but before final GitHub submission readback | Record cancellation request; worker does not submit if observed |
| MA-T66 | DOCUMENTED RESIDUAL ONLY — REVOKE races after final readback and before GitHub accepts request | Not an executable pass/fail test. Record RR-08, the exact external API boundary, and the absence of an atomic GitHub-side cancellation/fencing primitive. Do not count as a test execution case |
| MA-T67 | Same idempotency tuple and same payload digest retried | Return original durable outcome; no duplicate event or side effect |
| MA-T68 | Same idempotency tuple reused with different payload digest | Reject conflict; no state mutation; audit conflict |
| MA-T69 | Same client_request_id used for different repository/PR/authorization scope | Distinct scoped identities; no aliasing |
| MA-T70 | Serialization failure followed by retry | Retry whole transaction with identical tuple and payload digest |
| MA-T71 | Retry exhaustion | Fail closed; preserve idempotency record and evidence; no new consume |
| MA-T72 | Post-CONSUME anchor unavailable/stale or fails to cover CONSUME event | Do not call GitHub; quarantine consumed authorization; never replay |
| MA-T73 | SHA input is abbreviated, too short, malformed, non-hex, or has invalid length | Reject before authorization lookup/consume; no network side effect and no state mutation |
| MA-T74 | PR is closed (including closed between evaluation and final submission readback) | Reject/no GitHub merge request; record exact PR state and fail closed |
| MA-T75 | Required-check/status pagination is truncated, has a missing next-page response, duplicate cursor, or inconsistent total | Treat evidence as incomplete; reject/no consume; never infer all checks passed |
| MA-T76 | Authorization envelope/header is malformed, duplicated, ambiguously encoded, or contains invalid field framing | Reject parser input deterministically; no fallback parsing, no authorization lookup side effect, no consume |
| MA-T77 | A delayed SUCCESS from an older evaluator/generation arrives after a newer evaluation or policy/head change | Reject stale result using evaluator run identity, generation, head/base and freshness binding; no state mutation |
| MA-T78 | Read path is served from a stale replica while authoritative primary tip is newer | Consumer must use authoritative primary/linearizable read path; stale replica evidence is rejected; no consume |
| MA-T79 | External anchor presents two conflicting valid-looking descendants/forks or broken checkpoint ancestry | Detect equivocation/ancestry failure; stop authorization, preserve both receipts, quarantine affected range and require Owner recovery |
| MA-T80 | Gate lease expires during anchor publication; a new worker attempts to reacquire and continue | Old fencing token is rejected; new gate lease gets a strictly greater token; old attempt aborts; fresh exact-tip anchor and full re-evaluation are required. No RESERVED authorization state is created |
| MA-T81 | Authorization binds base A; after CONSUME but before the final pre-submit readback, the synthetic PR base changes to B | Final readback detects B != authorized base A; do not issue any GitHub merge request; persist mismatch/quarantine evidence; CONSUMED remains durable and is never replayed. This tests the pre-readback detection path only |
| MA-T82 | Queue-OFF policy receives a synthetic merge_group/candidate-SHA context, or a merge attempt supplies an API sha precondition that differs from the exact Owner-authorized PR head | Reject the candidate path before submission; no merge request unless the exact candidate/head is separately authorized. Do not treat an unexpected merge_group event as authority under Queue-OFF. V2.2 MA-T35 remains the post-CONSUME evaluator-crash case |
| MA-T83 | Base SHA changes after the final pre-submit readback but before GitHub accepts the merge request | DOCUMENTED RESIDUAL ONLY. GitHub merge REST API sha precondition binds the PR head SHA, not the base SHA; no atomic base-SHA precondition is documented. Record RR-14; do not claim T81 or a database fence closes this interval |

## Execution gate

No execution is authorized by this document. The 50-case crosswalk is a transcript-based design reconciliation, not provenance verification. Before any LAB execution, approve test identities and fixtures, isolate all credentials, bind the plan to a candidate SHA, and obtain separate LAB authorization. MA-T48 is non-executable/residual; MA-T66 and MA-T83 are documented residuals, not executable tests. No test in this matrix is PASS until actually executed with evidence.
