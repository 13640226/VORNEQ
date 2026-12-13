# VORNEQ-AUDIT-11Q — synthetic evidence checkpoint

Date: 2026-12-12. Scope: documentation and evidence digests only. Base main: 941cb5c8548f32d2b38c3ad2053fe3e31161cef4.

This is a provenance register, not runtime integration, product qualification, release approval, or a claim that the complete evidence archive is in Git. The synthetic LAB archive remains separate.

## Evidence package

- Filename: VORNEQ-AUDIT-11Q-authenticated-lifecycle.zip
- ZIP SHA-256: d399c5c943a6f76185a08da0250a76a004a2f5790f1398593d739a174014baec
- SHA256SUMS.txt SHA-256: 7243fbea672f965b0abe99ee5149a69a34d7038f91338a7e43d665696ee5974f
- 50 manifest entries verified against the extracted files and the ZIP; 51 ZIP entries including the manifest.
- Parent 11P: 53 manifest entries, 34 Python files retained byte-for-byte, 434 test identities retained.
- Parent ZIP SHA-256: 0e6cd24928db6a6fb99baf4012623775636c6fe544fa549e7da0f3cf76f5b827
- Parent manifest SHA-256: 3e8e5a96970e066cc16073158d99a6c548d4bc58ca12bf49fe3d33e36a32d7d6

The original archive, code and raw logs are not included in this documentation commit. Preserve the original archive externally; compare both hashes before extracting or using its synthetic inputs. The manifest is a catalog of the separate archive, not a manifest of this repository directory.

## Latest recorded synthetic regression

| Batch | Tests | Seconds |
|---|---:|---:|
| 1 | 148 | 21.979 |
| 2 | 185 | 8.483 |
| 3 | 128 | 13.621 |
| Total | 461 | 44.083 |

434 parent and 27 new unique test identities; zero failures, errors or skips in the three latest complete batches. One new test intentionally demonstrates an unresolved limitation. PASS_BATCHED is not a single-process full regression or product CI qualification.

## Findings and unresolved controls

The local signed lifecycle prototype records issue, supersession, revocation and consumption, verifies the mutable challenge projection against its event chain, and binds consumption to a proof digest and result anchor. The table-only resurrection scenario is rejected in the synthetic model. It does not archive the complete proof, automatically retain an external latest lifecycle floor, or establish independent key custody. Joint rollback with a stale floor remains undetectable. Full-history validation has not been qualified at maximum capacity. The prior process-group failures are preserved: latest diagnostic old supervisor 1/3 unexpected timeouts, pidfd 0/3, no late markers. Historical root cause is not established. Hard containment remains HOLD.

## Governance

- HISTORICAL_EVIDENCE_CLOSURE = PARTIAL
- OPERATIONAL_QUALIFICATION = HOLD
- LIVE_RELEASE_HOLD = PRESERVED
- DEPLOY_GO = NO
- ADMISSION_93 = HOLD; PENDING_89959 = HOLD
- EXTERNAL_TRUST = NOT_ESTABLISHED
- ACTUAL_RUNNER_INTEGRATION = NOT_DONE
- TOOL_CLEARANCE = NOT_ESTABLISHED
- REAL_RUNNER_EXECUTION = NOT_RUN
- TOP5_HASH_RECOMPUTE = NOT_RUN
- FULL_SCALE_600_MIB = NOT_RUN; FULL_SCALE_136254 = NOT_RUN

No real runner, migration, production mutation, merge authorization, risk acceptance or deployment is authorized by this record. No application, workflow, runtime, or security-setting changes are proposed. Next LAB: 11R, replicated lifecycle anchoring and full consumption-proof archival; independent trust and hard containment remain unqualified.
