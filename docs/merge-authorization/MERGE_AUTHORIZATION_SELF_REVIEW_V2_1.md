# V2.1 Self-Review Record

**Status:** retrospective design record; not an implementation or qualification claim.  
**Baseline reported by requester:** V2.1 comprised D01–D10. The underlying D01–D10 source documents were not present in the inspected main tree at baseline `75d60bc2aebd4a01e35fa02826d59a5f3ca973ce`; therefore this record captures the supplied review findings and does not claim a line-by-line source audit. On 2026-12-26 the Owner supplied the MA-T01..MA-T50 D08 text from a verbatim DeepSeek conversation transcript, classified `RECOVERED_FROM_VERBATIM_TRANSCRIPT`. This recovers the text for comparison only; the original repository artifact/blob/SHA-256 and official baseline adoption remain UNKNOWN. The corresponding 50-row comparison is in `V2_1_TO_V2_2_MA_T01_MA_T50_CROSSWALK.md`.

## Contradictions recorded

| ID | Finding | V2.2 disposition |
|---|---|---|
| C-01 | App-specific required-check constraint asserted without supporting citation | Mark app identity / enforcement semantics UNKNOWN until independently verified. |
| C-02 | Competing sequence allocation methods | One serialized allocator: lock the authorization-sequence registry row; retain UNIQUE event constraints. |
| C-03 | Fencing-token monotonicity implicit | Strictly increasing per authorization; never reset or reuse. |
| C-04 | MERGED terminality unstated | MERGED is terminal; later revocation is audit-only. |
| C-05 | MERGE_FAILED retry semantics unstated | MERGE_FAILED terminal; retry requires a new owner authorization and incremented generation. |
| C-06 | Event chronology and sequence ordering conflict | State is derived from highest valid sequence_number, not commit timestamp/order. |
| C-07 | Idempotency isolation requirement omitted | SERIALIZABLE is mandatory for idempotency transactions; serialization failures retry the entire transaction. |

## Gap register

| ID | Severity | Disposition |
|---|---|---|
| SR-01 | HIGH | New authorization required after MERGE_FAILED. |
| SR-02 | MEDIUM | Checkpoint anchor every 1,000 events; each checkpoint is externally anchored. |
| SR-03 | HIGH | App-specific classification remains UNKNOWN pending verification protocol. |
| SR-04 | MEDIUM | Second verifier mitigates non-Owner compromise only; not Owner compromise or collusion. |
| SR-05 | MEDIUM | Fencing token monotonically increases and never resets. |
| SR-06 | HIGH | SERIALIZABLE required; retry whole transaction on serialization failure. |
| SR-07 | HIGH | Highest sequence_number resolves state; transaction serialization protects concurrent transitions. |
| SR-08 | LOW / OPEN — not Owner-accepted | QUARANTINE requires Owner recovery; Owner unavailability can prolong the lock. |
| SR-09 | MEDIUM / OPEN — not Owner-accepted | If anchor publishing/verification is unavailable, authorization is disabled and merge is blocked. |
| SR-10 | HIGH | MERGED terminal; post-merge revoke is audit-only. |
| SR-11 | LOW / OPEN residual — not Owner-accepted | Re-read and compare exact base/head before submission; GitHub merge sha precondition binds PR head only, not base. Post-final-readback base race remains residual RR-14 / MA-T83. |
| SR-12 | HIGH | Compromised old key cannot authorize its own replacement; use backup-key signature or out-of-band enrollment. |
| SR-13 | LOW | Require RFC 8785 test vectors and cross-implementation verification before implementation qualification. |
| SR-14 | MEDIUM / OPEN policy trade-off — not Owner-accepted | Queue OFF causes more re-authorization as base changes; Owner retains the policy choice. |
| SR-15 | Duplicate of C-07 / SR-06 | Consolidated; no separate control. |
| SR-16 | HIGH | Re-check anchor immediately before CONSUME; fail closed if stale or unavailable. |
| SR-17 | HIGH | At most one active authorization per (repository, PR, target SHA); replacement supersedes prior generation atomically. |
| SR-18 | MEDIUM | Anchor rollback triggers Owner notification and quarantine of all recent affected authorizations pending recovery. |

## Evidence boundary

The GitHub API read at this review confirmed main SHA, ruleset identity and 13 required status-check entries. It returned an `integration_id` for each check; this alone does not establish the asserted app_id semantics or independently prove enforcement behavior. Branch-protection API read was denied to the connected integration. No test, code, migration, workflow, runtime or deployment was executed or changed.

## Review conclusion

V2.1 design is **not qualified**. This record is transparency documentation only. All critical governance states remain open; this self-review does not close C02 or SC_07 and does not authorize implementation, test execution, merge or deployment.

## Transcript recovery boundary (2026-12-26)

The D08 MA-T01..MA-T50 summary was supplied by the Owner from a verbatim DeepSeek conversation transcript. This is not an original repository checkout, Git object, independently verified source hash, or proof of official adoption. The crosswalk records the recovered text and its comparison with V2.2; it must not be described as proof that the original file never existed or was never committed by any actor. No original SHA-256 is available in the supplied evidence.


## Authoritative disposition reference

Current design-level statuses for C-01..C-07 and SR-01..SR-18 are maintained only in `MERGE_AUTHORIZATION_C_SR_RESOLUTION_MATRIX_V2_2.md`. This is the single source of truth for F-07 status consistency; the Contract, Changelog and Acceptance Criteria link to the same matrix. This matrix is a documentation control, not verification evidence. No item is VERIFIED_CLOSED in this candidate. C02 and SC_07 are separate governance gates and remain OPEN_CRITICAL; they must not be confused with the numbered contradiction C-02.
