# Merge Authorization Test Matrix V2.2

**Status: TEST DESIGN ONLY — NONE OF THESE TESTS WERE EXECUTED.**

This matrix defines MA-T01..MA-T72 as proposed cases. MA-T01..MA-T50 are baseline contract coverage to be reconciled against the authoritative V2.1 matrix before execution; the V2.1 source matrix was not present in the inspected baseline tree. MA-T51..MA-T60 are the initial ten V2.2 additions; MA-T61..MA-T72 add adversarial coverage for F-01, F-02 and F-03. Every test requires isolated synthetic data, no production credentials, and an authorized LAB plan.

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
| MA-T15 | Concurrent duplicate requests | Exactly one reservation |
| MA-T16 | Two concurrent sequence allocations | Distinct ordered sequence values |
| MA-T17 | Duplicate sequence number injected | UNIQUE constraint rejects |
| MA-T18 | Stale generation | Reject transition |
| MA-T19 | Stale fencing token | Reject writer |
| MA-T20 | Missing required check | Reject |
| MA-T21 | Failing required check | Reject |
| MA-T22 | Pending required check | Reject |
| MA-T23 | Wrong check integration identity | Reject/UNKNOWN |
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
| MA-T40 | Invalid state transition | Reject |
| MA-T41 | Event timestamp out of order | Sequence order remains authoritative |
| MA-T42 | Event payload tampered | Digest/anchor verification fails |
| MA-T43 | Backup restore missing events | Reconciliation detects gap |
| MA-T44 | Key rotation signed by trusted old key | Accept under valid non-compromise path |
| MA-T45 | Key rotation signed only by compromised old key | Reject |
| MA-T46 | Backup-key recovery evidence valid | Permit recovery workflow only |
| MA-T47 | Second verifier unavailable | Fail closed |
| MA-T48 | Verifiers share compromised credential | Detect common-mode limitation; no false assurance |
| MA-T49 | PR merged but receipt delayed | Reconcile exact GitHub outcome |
| MA-T50 | Owner unavailable during quarantine | Remain quarantined |
| MA-T51 | Two ACTIVE authorizations for same target tuple | Second issuance atomically supersedes prior generation; never two ACTIVE |
| MA-T52 | MERGE_FAILED authorization retried | Reject; require new authorization with generation +1 |
| MA-T53 | REVOKE event arrives after MERGED | State remains MERGED; append audit-only event |
| MA-T54 | Events commit/arrive out of chronological order | Highest valid sequence_number determines state |
| MA-T55 | Concurrent idempotency race under READ COMMITTED | Configuration/policy rejects this isolation level |
| MA-T56 | Same race under SERIALIZABLE | One durable outcome; loser retries whole transaction |
| MA-T57 | 1,000-event checkpoint boundary | Checkpoint digest and external anchor verify |
| MA-T58 | Anchor rollback after checkpoint | Notify Owner; quarantine all recent affected authorizations |
| MA-T59 | Anchor changes after initial check but before CONSUME | Immediate re-check detects change; consume blocked |
| MA-T60 | Owner key compromised during rotation | Old key cannot authorize replacement; backup-key or out-of-band recovery required |
| MA-T61 | Fewer than 1,000 events since periodic checkpoint; CONSUME requested | Force a fresh anchor receipt for the exact current ledger tip |
| MA-T62 | Event appended/revocation attempted during anchor publish | Shared stream gate serializes writer; anchored tip must equal tip at CONSUME commit |
| MA-T63 | Anchor receipt covers an earlier sequence or publisher response is ambiguous | Abort CONSUME; fail closed/quarantine as appropriate |
| MA-T64 | REVOKE commits before CONSUME commit | REVOKE wins; CONSUME rejected |
| MA-T65 | REVOKE arrives after CONSUME commit but before final GitHub submission readback | Record cancellation request; worker does not submit if observed |
| MA-T66 | REVOKE races after final readback and before GitHub accepts request | Record unavoidable external-boundary residual; never claim guaranteed cancellation |
| MA-T67 | Same idempotency tuple and same payload digest retried | Return original durable outcome; no duplicate event or side effect |
| MA-T68 | Same idempotency tuple reused with different payload digest | Reject conflict; no state mutation; audit conflict |
| MA-T69 | Same client_request_id used for different repository/PR/authorization scope | Distinct scoped identities; no aliasing |
| MA-T70 | Serialization failure followed by retry | Retry whole transaction with identical tuple and payload digest |
| MA-T71 | Retry exhaustion | Fail closed; preserve idempotency record and evidence; no new consume |
| MA-T72 | Post-CONSUME anchor unavailable/stale or fails to cover CONSUME event | Do not call GitHub; quarantine consumed authorization; never replay |

## Execution gate

No execution is authorized by this document. Before LAB execution, reconcile MA-T01..MA-T50 against the original V2.1 matrix, approve test identities and fixtures, isolate all credentials, bind the plan to a candidate SHA, and obtain separate LAB authorization.
