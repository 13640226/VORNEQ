# Financial Authority Controls (INV-08)

Audit reference: 2026-12-13T18:49:25Z (audit session began; observations taken during this session)

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

PR #820 CODE_MERGED (merge a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9); exact candidate a7bedf300416ad84510a99bee691c42886a36f9a. All candidate workflows success; native PG18.7 job 151180838362: 3999 tests, 24 skips, 0 failures/errors, two supplemental tests. Main post-merge CI pending. No live DB, credentials, role catalog, or authority execution verified.

OPERATIONAL_QUALIFICATION=HOLD
RISK_ACCEPTANCE=NONE
LIVE_RELEASE_HOLD=PRESERVED

| Control | Code merged | Operational qualification | Evidence source (test declarations, not per-method execution proof) |
|---|---|---|---|
| NOLOGIN owner and restricted roles | YES, LAB | NOT_VERIFIED | test_recovery28f_source_admission.py: test_effective_acl_and_function_separation |
| SECURITY DEFINER boundary | YES, LAB | NOT_VERIFIED | same source admission class; B2 phase SQL |
| REVOKE direct DML | YES, LAB | NOT_VERIFIED | test_recovery28f_b2_phases.py: test_direct_dml_and_unguarded_function_denied_both_databases |
| Single-use attempt and transaction identity | YES, LAB | NOT_VERIFIED | source: test_missing_and_wrong_attempt_binding_denied, test_rolled_back_mutation_cannot_reuse_transaction_bound_grant |
| Durable intent / receipt | YES, source orchestration + fixtures | NOT_VERIFIED | durable_transfer.py, durable_rollback.py, B2 test_native_copy_ack_rollback_exact_delta |
| Ed25519 admission signature | YES, Python LAB COPY bridge | NOT_VERIFIED | test_signed_copy_bridge_native_commit_and_replay_denial, test_signed_copy_bridge_denies_wrong_key_tamper_expiry_and_body |
| Signed committed observation | YES, same-process LAB | NOT_VERIFIED | test_signed_observation_requires_commit_then_verifies_exact_state, test_signed_observation_rejects_wrong_key_challenge_expiry_and_drift |
| Replay protection | YES, LAB | NOT_VERIFIED | source test_exact_source_prepare_and_committed_grant_cannot_replay |
| Cross-DB recovery / rollback | PARTIAL source + synthetic | HOLD | historical 28C/28D and B2; no complete ambiguous-commit protocol |
| Runtime adapter and independent trust domain | NO qualified implementation | HOLD | transfer/rollback durable_authority default denies; ledger_install_guards denies; settings/router reject hosted local mode |

References: docs/RECOVERY_28F_A.md, RECOVERY_28F_B1.md, RECOVERY_28F_B2.md, RECOVERY_29A_SIGNED_AUTHORITY_LAB.md, RECOVERY_30_SIGNED_OBSERVATION_LAB.md; test paths under apps/ai_ledger/tests. B2 source 17 declared methods, B1 source 11. Source declarations and aggregate CI not independent proof of each operational control. B1 not integrated into B2 source prepare; fixture administrator trusted. Same cluster/process not independent authority. Issuer can supply fabricated remote observation, ACK can bypass signature bridge. No native SQL cryptographic enforcement, durable challenge consumption, signed rollback witness, complete ambiguous recovery, production adapter, physical fault-domain independence or multi-account/provider/image qualification. D23 quorum not reverified here and cannot be equated to financial authority.

## Open findings
F01/F02/F03/F05/F06/F07 OPEN for complete product per B2 limitations; all remain blockers to claiming full operational qualification; no reassignment of historical finding semantics. Need exact historical evidence reconciliation and explicit closure. 

## Negative test plan — all operational acceptance unchecked
| ID | Required behavior | Existing synthetic source evidence / remaining gap |
|---|---|---|
| NT-1 | expired grant denied | test_expired_grant_denied; exact operational clock not qualified |
| NT-2 | tampered grant denied | test_payload_tampering_denied; signed bridge tamper |
| NT-3 | replay denied | test_exact_source_prepare_and_committed_grant_cannot_replay; durable cross-domain challenge still open |
| NT-4 | wrong issuer denied | signed COPY wrong-key test; independent issuer authority open |
| NT-5 | concurrent admission one winner | test_eight_concurrent_issuers_only_one_admission, test_eight_writers_one_grant_only_bound_session_commits |
| NT-6 | kill after commit before ACK → uncertain/reconcile | historical crash tests; full native operational lifecycle not qualified |
| NT-7 | cross-DB commit failure recovery | B2 abort fencing, no full ambiguous recovery |
| NT-8 | unresolved reservation HOLD no blind retry | pending grant HOLD documented, production path unqualified |
| NT-9 | signature substitution denied | exact body/receipt/state signature binding in LAB, full negative case and SQL authority pending |
| NT-10 | ambiguous outcome HOLD no blind retry | no real broker or operational recovery proof |

These are proposed required scenarios, not a sufficient 10-test release gate. Require actual independent trust domain, native protected authority, durable readback and crash recovery, exact source/job IDs, runtime adapter, least privilege and separate owner decision. No activation even if all synthetic tests pass.
