# RECOVERY-29B — combined source integration scope

2026-12-13. Owner requested a combined commit/push/merge of remaining PR work. This candidate combines the exact source heads of #856 (ef1548557f4ebe733603b95e2bc49872b921dc97) and #845 (f44b429d876adc8d404f06ddd5be06070238ce4b) with no overlapping changes, on main 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54. The historical archive remains documentary only; no philosophical ratification. Existing tests are retained. The final combined candidate requires its own CI and exact-head merge authorization. Parent test results do not qualify it.

## Historical evidence disposition

PR #854 head 49a8f8f93ed4635f0669de07586ab0af1ae87723, evidence-only CI 49119894706, PG18.7 job 151098560841: 3878 tests, 3854 non-skipped successes, 24 skips, no failures or errors; supplemental two-test invocation excluded. Its only residual source change is a diagnostic verbosity switch in scripts/ci_offline_tests.sh relative to bbdff79b096498848d25499b14a2937dae1264b0. It is not imported. The branch and original PR remain as historical evidence. No fresh current-main test claim follows.

## Exclusions and gates

PR #820 head 5fc433b5864e41f82b0f5cfb79d21a12e21c0545 is excluded: financial authority, independent remote receipts, ambiguous transaction recovery and runtime integration remain unqualified. No financial runtime change. Actual browser accessibility tree and manual NVDA remain unqualified; the HTTP regression candidate is not AT certification. No workflow weakening or bypass. Original PRs remain until verified disposition. No live deploy, migration, paid processing or risk acceptance.

MERGE_QUALIFICATION=PENDING
LIVE_RELEASE_HOLD=PRESERVED
