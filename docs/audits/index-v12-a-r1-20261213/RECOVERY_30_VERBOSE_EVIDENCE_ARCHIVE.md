# RECOVERY-30 — historical verbose regression evidence archive (#854)

Date: 2026-12-13. Owner requested completion and merge of remaining PRs. This is documentary source integration only, not a new product or operational qualification.

Original LAB commit: 49a8f8f93ed4635f0669de07586ab0af1ae87723
Original product parent: bbdff79b096498848d25499b14a2937dae1264b0
Current main: 174b7d41427123972fec92146cae8d24d905542b
Original evidence CI: https://github.com/13640226/VORNEQ/actions/runs/49119894706
PG18.7 / Python 3.12 job: https://github.com/13640226/VORNEQ/actions/runs/49119894706/job/151098560841
Security: 49119894730; Backup: 49119894736; Quality: 49119894691 (all successful).

RECOVERY-29 independently read the historical job log: server_version_num=180007, egress blocked, 3878 tests, 3854 non-skipped successes, 24 skips, no failures or errors; two additional tests in a separate invocation. The original LAB change was exactly one diagnostic line adding --verbosity 2 to scripts/ci_offline_tests.sh. The original immutable commit remains an ancestor of this archival candidate. The current main script and all other current main files are retained exactly, with no imported historical diagnostic change.

The historical workflow and logs are references, not a claim that all raw artifacts were independently downloaded and preserved. Historical results cannot qualify a newer source SHA. The newer merged product candidate #857 ran 3880 tests with 24 skips in the PG18.7/Python 3.12 job 151166973810. This archival addition requires its own CI and exact-head authorization.

No provider request, live migration, deployment, or operational risk acceptance.
LIVE_RELEASE_HOLD=PRESERVED.
