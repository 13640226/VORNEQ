# PR #943 — P0 S-06 read-only SHA revocation layer V1

Date: 2026-12-30. Parent: `a7005d3b7962371b7afe7084bc5051a41ac5445c`. Observed main: `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`.

**Scope:** candidate evaluator and tests only. No live marker creation, status trigger, storage, database, migration, workflow, ruleset, main, paid service, LAB, deployment or merge. This is a conservative read-only subset of the documentary S-06 v1.1 design, not approval of a storage architecture.

## CI regression on parent

CI run 52664423140 (exact parent Head) reported failures in test (3.11), test-postgres (3.11) test-postgres-18 (3.14) and test-postgres-18 (3.11); raw jobs 162980465354, 162980465380, 162980465397 and 162980465351 each identify the same failing test: `config.tests.test_governance_technical_controls.MergeAuthorizationOwnerBindingTests.test_owner_authorization_is_sha_bound`. The legacy fixture omitted the now-required immutable owner ID. The fixture is corrected to explicitly model owner ID 199411505 and an unrelated synthetic ID; additional negative tests deny missing/wrong ID. The security control is not weakened. Other matrix entries were cancelled or pending at that readback; no full parent CI PASS is claimed.

## Candidate behavior

The SHA-wide denial layer reads GitHub Commit Status history for the exact full SHA through the existing authenticated client. It never uses the combined/latest-only status endpoint to decide absence of a marker. A context equal to `merge-authorization/revoke` case-insensitively denies regardless of state or recorder; a returned marker's numeric status ID and recorder classification are logged without raw user-controlled text. An unknown or unauthorized recorder cannot turn a marker into an ALLOW.

Reads validate the fixed repository, full SHA, list and item shape, positive numeric status ID, uniqueness across pages, page size, pagination Link metadata (where present), and a bounded page limit. No URL from a response is followed. A full page is not evidence of exhaustion without a terminal read. Invalid or unavailable data, duplicate IDs, inconsistent pagination, or a page limit exceedance deny. The reader does not establish an atomic snapshot, API completeness under every adversarial condition, retention or immutability.

PR path: examine the exact known head before comment evaluation, again immediately before success publication, and after success publication. Merge-group path: inspect synthetic group and every member's exact head; re-read all before and after the synthetic result. Failure to re-read after success returns a failing Job and attempts publication of failure on the same known target. This does not make the success-to-failure interval atomic, nor invalidate an earlier success if failure publication fails. M-03 remains OPEN.

Missing marker is not a grant. Comment authority and authorization-ID tombstone semantics remain separately governed, and no new ledger or marker writer is implemented. No real marker is created for testing. A new Head and fresh authorization are necessary for continued work after a SHA marker; this candidate does not qualify platform durability or retention. SHA-wide deny is additive only: it never authorizes or relaxes existing checks.

## Local verification

Temporary directory, cleared environment, synthetic mock data, Python socket guard. 112 mocked evaluator test functions plus 4 owner-binding governance methods passed under Python 3.12.16 and 3.13.5. The latter four were run as the exact extracted class using standard unittest (these methods do not use Django fixtures); the full Django suite and GitHub CI must be read back separately on the new Head. Test counts are not LAB qualification. Tests cover case-insensitive marker, status-state/recorder independence, unrelated/empty history, paginated marker, duplicates, malformed pages/links, short nonterminal page, page limit, API errors, invalid target, initial/final/post-success denial, failed failure publication, and group target/member denial.

## Open limitations

S-06 CANDIDATE_READ_LAYER_IMPLEMENTED / MOCKED_TESTED / NOT_VERIFIED. No durable recorder, status event trigger, storage retention, event delivery/freshness, webhook ordering, recovery, authorized status-write lifecycle or actual gate qualification proven. H-01 and M-03 remain OPEN. S-01/S-03 remain unqualified. S-04 remains IMPLEMENTED_NOT_VERIFIED. Existing Ruleset is not changed. The previous report's classification of no marker reader refers to its own earlier parent only.

PR #943 stays OPEN / DRAFT; #933 remains OPEN. All standing operational holds preserved: LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; ARCHITECTURE_FREEZE=HOLD; PHASE_1=FAIL; RELEASE_GATE=NO_GO; MERGE_AUTHORIZATION=NOT_QUALIFIED; MERGE_GO=NO; DATABASE_GO=NO; MIGRATION_GO=NO; DEPLOY_GO=NO; LAB_AUTHORIZATION=NOT_GRANTED; C02=OPEN_CRITICAL; SC_07=OPEN_CRITICAL.
