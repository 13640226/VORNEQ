# RECOVERY-29A — archival integration and version-qualified principle references

2026-12-13. Documentary scope only. Current main 3a4a5a6c51ff3bb4f7db89aca477eedd4d681e54; parent PR #845 0de268677db34c379895e85987a20fc05ebb0ea4; archive manifest 15/15 SHA-256 verified at parent in RECOVERY-29. This supplementary file is outside the immutable original manifest. It does not replace any of the 17 archived files.

Parent CI 49138333905, Security 49138333940, Backup 49138333884 and Quality 49138333914 succeeded. PostgreSQL 18.7 (180007), Python 3.12 job 151157192415: 3878 tests, 3854 non-skipped successes, 24 skips, no failures or errors; two separate tests excluded from that count. New archive-only commit requires fresh CI.

## Version-qualified reconciliation

Read PHILOSOPHY_V4_2_CANDIDATE.md at the parent and docs/philosophy/v4.0-r2/principles.json on pinned main. V4.0-R2 is the proposed design package already integrated via #844. Neither candidate is ratified by this archive. PHIL-01–10 are historically aligned in subject, not a byte-identical statement replacement. V4.2 PHIL-11–15 and V4.0-R2 PHIL-11–15 have different subjects; bare identifiers must not be used to resolve them.

| V4.2 historical ID and topic | V4.0-R2 related proposed IDs (non-equivalent mapping) |
| --- | --- |
| PHIL-11 durable user-directed context | PHIL-03, PHIL-07, PHIL-16 |
| PHIL-12 inclusive multilingual experience | PHIL-12, PHIL-15 |
| PHIL-13 economic independence and cost transparency | PHIL-17, PHIL-19, PHIL-23 |
| PHIL-14 transparent failure and safe recovery | PHIL-17, PHIL-20, PHIL-21 |
| PHIL-15 incident accountability and disclosure | PHIL-10, PHIL-19, PHIL-24 |

The table is a thematic crosswalk, not ID aliasing or complete semantic equivalence. R2 PHIL-11 typed epistemic appropriateness, PHIL-13 contextual reputation, PHIL-14 typed evidence and the additional R2 PHIL-16–24 must remain independently identifiable. V4.2's five clarifications overlap R2 themes (typed evidence, bounded delegation, accountable dependencies, readiness vs admission, and recovery) but do not amend R2. References must specify document version, ID and pinned source. Any future consolidated proposal must reconcile differences without deleting historical IDs or claiming owner adoption. No change to canonical product contracts or controls follows from this archive.

ARCHIVE_SCOPE = HISTORICAL_PROPOSED_DOCUMENTS_ONLY
CONTENT_RATIFICATION = NOT_ESTABLISHED
SEMANTIC_RECONCILIATION = PARTIAL
MERGE_AUTHORIZATION = NONE
OPERATIONAL_QUALIFICATION = NOT_ESTABLISHED
LIVE_RELEASE_HOLD = PRESERVED
