# D12-Q01-FIX-02C ? qualified evidence checkpoint (2026-12-09)

**HOLD: real PostgreSQL qualification blocked.** Documentary record only. This is not a release grant, new runtime qualification, operational migration, or deployment authorization.

## Completed and preserved evidence

- Baseline: `26de49423cdb021c125f121661d384711b154273`.
- Candidate / verified main: `d21a8f45da6ce61305764ffb4c2930b3c14482a7` (PR #824, four health-check files).
- Seven local manifests rehashed in the latest preflight: 4 + 6 + 8 + 61 + 150 + 138 + 2661 = 3028 verified entries, with overlap; zero mismatches. The original 4-file FIX-02C closure is unchanged.
- Regression evidence preserved: 7228 executions, 6981 passed, 247 skipped, zero failures/errors. Not rerun.
- Historical Outer Atomicity and native disconnect: scoped PASS on earlier runner, not new Dual Receipt runtime.
- C5 WAL recovery and recorded post-WAL integrity: scoped PASS; readiness 3/3 HTTP 200 in the recorded lab scope. No new WAL crash.
- FIX-02B pure decision model: 34/34 tests, historical PASS only.
- Exact six migration files: 6/6 local baseline/candidate/GitHub byte and blob binding. Candidate blob and SHA-256 independently verified again for this publication. See source-binding.json. Listed order is not a measured executor plan.

## Original local evidence manifest anchors

| Entries | SHA-256 |
| --- | --- |
| 4 | 0f9861a4eb875a6bb197fd64600da92f1c261275f171df9e9eed528d13a50e5c |
| 6 | 81ff206546516f8943e7929390be683bba9911be0bac8e72b47f9e1658c224a8 |
| 8 | f2ce06eae9c7060607539465017240ffe321a3cfae62ef9e04ac21c7f14cfe21 |
| 61 | 50a433769da262dcda66e9bd2e4caae26cacc1276c7576c79a4650309bcb16ad |
| 150 | e38bdaac93862f9c6231360a91565bfab95d1572a206d0183c670d8938551d62 |
| 138 | 0754825b66ba0f2c69eceb83a9799f147528867f937acb92a9602759313b70fc |
| 2661 | 51f89f56d3a0ebc91ac3198256812d115ad95f1d5e3432352dbb70ff81498376 |

Original FIX-02C files (local evidence retained, not published as raw operational artifacts):

- DESIGN_CLOSURE_SUMMARY.json: ee206f4756737ee146fbdce8116230086684985bcb2fcc517f022dd15da49a12
- G01_READ_ONLY_PLAN.md: 7d334ee76a6af179f64c13539f66fa853c6bfecaf482af3f845d3f3debc97351
- REVISED_CONTRACT.md: 80ed2e79f64288c80ee992ba30ca6b65c0d4b1bdcc4e432cba8db081a7b40fcf
- SOURCE_BINDING.json: 5c1cd777219e596de4e65a4887254a427e1292bc72a0b089e870a121136aded3

The published JSON is a normalized copy of the source-binding data, not a byte-identical archival file. The local manifest remains authoritative for original bytes. Hash references do not authenticate the evidence independently.

## Latest owner-approved design (not implementation)

The revised order supersedes the earlier design order: pre-transaction Grant/Source authentication; outer atomic; transaction-scoped advisory lock; four NOWAIT prelocks; exact baseline 86; grant expiry check; independent admission; original session continuity; six migrations; atomic completion with full xid8; pre-commit verification. Session-scoped lock removed from proposed design. Router and Django binding required, not yet implemented. Detector READ COMMITTED and post-lock coherent observation required. External XID elimination remains conditional. Restore replay defense and privileged-role threat-model decisions remain open.

## Explicitly outstanding

- R1, R2, R3: NOT EXECUTED. No new runtime runner or database detector created.
- C7 real detector, snapshot race, real concurrent admission, completion atomicity, unknown acknowledgments, integrated C8A and C8B, lock reacquisition and forward recovery: BLOCKED / NOT QUALIFIED.
- G01 read-only plan prepared, not qualified. Hosted identity, audit role boundary, restore replay defense, dependency parity, backup/rollback and owner governance still open.
- No repeat of full regression or WAL crash; no claim that skipped or deferred checks passed.
- Worker suspended and auto-deploy off in last direct Render verification. D12-04 conditional; M2, Ledger 0003, D09-R3b, D09-R4, D10 and Production outside scope.

No raw logs, credentials, real data, private device identifiers, executable lab harness or application changes included. No security-control bypass. No merge or deploy authorized by this record.

```text
FIX02C = HOLD_REAL_POSTGRESQL_QUALIFICATION_BLOCKED
DEPLOY_GO = NO
LIVE_RELEASE_HOLD = PRESERVED
```
