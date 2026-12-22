# Production deployment history — interim screenshot review

Review date: 2026-12-21. Source: owner-supplied Render Events screenshots, historical interval 2026-11-18 through 2026-11-25. Evidence class: SCREENSHOT_OBSERVED, not independently verified provider API evidence. Times are dashboard-local as displayed; timezone unverified. Raw screenshots withheld from public repository for confidentiality.

## Observations
Historical trigger labels: Triggered via Deploy Hook; Triggered by you via API; Manually triggered by you via Dashboard; Environment updated by you. These do not establish current availability, actor identity, or authorization.

Selected visible Live events (PR numbers; not exhaustive):
- Nov 25: 748, 747, 746, 745, 743, 742, 741, 740, 739, 738.
- Nov 24: 736, 735, 734, 733, 732, 731, 730, 729, 725, 724, 723, 722.
- Nov 23: 720, 717, 715, 714, 713, 711, 707, 706, 705, 703, 702, 701, 700, 699, 693.
- Nov 22: 688, 682, 680, 678.
- Nov 21: 677.
- Nov 19: 659, 657, 656, 654.
- Nov 18: 651, 650, 649, 648.

Selected repeated Live events (minimum visible, overlapping screenshots not counted twice):
| PR | Date | Displayed times |
|---|---|---|
| 705 | Nov 23 | 11:12, 11:27 |
| 702 | Nov 23 | 08:39, 08:40 |
| 701 | Nov 23 | 07:49, 08:34 |
| 700 | Nov 23 | 06:50, 06:58, 06:59 |
| 682 | Nov 22 | 03:02, 03:05, 08:53 |
| 680 | Nov 22 | 01:32, 01:36, 02:21 |
| 678 | Nov 22 | 00:08, 00:21 |
| 677 | Nov 21 | 20:50, 22:39 |
| 656 | Nov 19 | 02:10, 02:12, 02:15 |
| 654 | Nov 19 | 00:03, 00:12, 00:18 |
| 649 | Nov 18 | at least four |
| 648 | Nov 18 | at least four |

## Open reconciliation findings
- PR 725: commit title explicitly says no deployment authorized, yet screenshot shows API-triggered deployment and Live at 03:33 Nov 24. Separate later authorization may exist; investigate before concluding violation.
- PR 682: Staging prepaid image generation title appears in Production deployment history; runtime environment isolation unverified.
- PR 693: Staging manual deployment recovery documentation deployed via hook.
- PR 699: CI-validation financial policy/ledger integration appears Live; independent operational authorization unverified.
- PR 648: repeated deployment of restore-evidence documentation.
- PR 654: Staging daily cost cap change appears in Production history; actual financial behavior unverified.
- Repeated deployments are not proof of unauthorized activity or distinct code changes.

## Remaining work
Recover full historical provider event IDs, full commit SHAs, timestamps with timezone, actor and trigger metadata, independent owner authorization per deployment, and configuration/runtime evidence. Reconcile against GitHub and deduplicate by provider deployment ID. Continue history before Nov 18. Current active deployment, current trigger configuration, runtime HOLD and root cause remain unverified.

## Governance
Owner requested registration of interim findings in GitHub. Documentation only, separate audit branch. No merge, deployment, Render configuration changes, secret changes, or paid execution authorized by this record. LIVE_RELEASE_HOLD and financial holds must remain in force; this is not runtime verification. No raw image hashes or independent preservation claims made.
