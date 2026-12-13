# RECOVERY-28B-SPLIT — Read-only reconciliation and disposable ACL qualification

Source: PR #820 at 4c8ae152c53e0fe196dd2e402a62c85e9e561594. Base main: 1c6d70a25003a643131848244fd2735bd0a44ca4.

Scope: the shared-ledger read-only reconciliation command; its original report regression suite and 28A negative controls; three report-only tests extracted from the mixed local-ledger suite; 28B synthetic native ACL/authority test and its historical design note. Five source files are byte-identical to the source PR; two files are new (extracted tests and this scope note). Existing CI is reused without workflow changes.

The report is a diagnostic only: move_ready is a snapshot-local accounting precondition, not approval of any transfer or production cutover. No financial write command, ledger router, settings, service, job call-site, ACL installer, migration, or local ledger ADR is included. The test-only authority prototype is not a runtime authority or a production ACL policy. Shared ledger routing remains exactly as on main. No live execution, paid provider calls, migration, release, or risk acceptance is authorized.

PR #820 remains Draft at its original head, preserving all historical source, tests, and evidence. Its remaining operational work (financial authority integration, ACL installation, cross-database recovery, rollback, and deployment qualification) remains HOLD. Once this split is merged, reconcile the original PR against main without force-push and remove duplicate report-only tests by a separately reviewed follow-up. Previous source-PR CI evidence does not qualify this new candidate; require exact-head CI and separate owner authorization for merge. LIVE_RELEASE_HOLD=PRESERVED.
