# R3-D-R2 independent parent evidence gate — readback 2026-12-17

This is read-only evidence accounting, not an execution or qualification report. No new native runs, code, harness changes or deployment.

- PR #872 open draft; parent `ee66faa0a80fc3556bb480171172551e9fd8a687`, raw tree `091ed11a2be8f12daf685b1dcfdcf7781e975dcf` verified.
- Historical merge preview `e50217daae1f38f154556cef0551eb446f4736fb`, raw tree `091ed11a2be8f12daf685b1dcfdcf7781e975dcf`; its first parent `1f8d277b7e7b1fd5f6740c9dc65f47610f070a19` predates the current main `b45498271b1d56d6958331b64b7ec11587c4794d`. The historic preview equals the parent tree, but is stale for current main.
- GitHub compare reports 26 commits ahead, 0 behind, 19 changed files from historical preview base to current main, all under docs/. This is a path-level comparison, not a new preview tree or fresh test binding.

## Predecessor workflow and job inventory

Nine completed successful pull-request workflows returned for the exact parent SHA. Read job and artifact metadata; latest-attempt job listing does not expose complete native test identities. IDs below are observation evidence only.

| Run ID | Run result | Successful jobs | Skipped jobs | Job IDs | Listed artifacts |
|---|---|---|---|---|---|
| 49949860112 | SUCCESS | 11 | 1 | 153958737587, 153958737850, 153958737854, 153958737883, 153958737963, 153958737974, 153958737982, 153958738037, 153958738044, 153958738046, 153958738141, 153958740319 | 0 |
| 49949860155 | SUCCESS | 1 | 0 | 153958737548 | 1 |
| 49949860137 | SUCCESS | 8 | 0 | 153958738484, 153958738584, 153958738590, 153958738621, 153958738654, 153958738669, 153958738711, 153958738828 | 0 |
| 49949860138 | SUCCESS | 1 | 0 | 153958737330 | 0 |
| 49949860075 | SUCCESS | 1 | 0 | 153958737469 | 0 |
| 49949860092 | SUCCESS | 11 | 0 | 153958737583, 153958737807, 153958737881, 153958737926, 153958737941, 153958737942, 153958737996, 153958738014, 153958738030, 153958738035, 153958738055 | 0 |
| 49949860079 | SUCCESS | 4 | 0 | 153958737551, 153958737904, 153958737937, 153958737972 | 0 |
| 49949860162 | SUCCESS | 1 | 0 | 153958737562 | 0 |
| 49949860066 | SUCCESS | 1 | 0 | 153959079240 | 0 |

Totals: 39 successful jobs, 1 skipped, 0 failures across these 9 historical workflows. Native predecessor run 49949860137 has 8 successful jobs. One quality workflow artifact was listed (ID 17069896926, not expired at readback, reported SHA-256 digest `940dc364aeee2694e9c9e869600f62de68d6cdc64d9a78feadcd2730fd9b2df2`); artifact contents and digest not independently checked. No individual test count or identity inferred. Historical evidence is not transferred to D2 execution qualification.

## Independent qualification status

| Gate | State | Remaining evidence |
|---|---|---|
| D2-01 | IDENTITY_VERIFIED / QUALIFICATION_PENDING | Current preview reconciliation plus admissible native run and harness binding |
| D2-02 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-03 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-04 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-05 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-06 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-07 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-08 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-09 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-10 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-11 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-12 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-13 | NOT_RUN as independent D2 | Separate approved, exact-candidate execution evidence and control-level review |
| D2-14 | NOT_RUN; CONDITIONAL_DEFERRAL (OD-R3E-40) | Only if R3-E-B does not touch tenant/identity data; hard gate before R3-E-D; deferral invalidated by scope change |

All thirteen mandatory controls remain unqualified. A later independent qualification record must bind exact code/tree, harness identity, run/attempt, job and individual test evidence, including documented skip reasons and explicit control correspondence. No claim that previous workflow success proves D2. No fresh native run or merge authorized by this readback; no PR #872 change. R3-D-R2 = INCOMPLETE. R3-E-B = BLOCKED. FINAL_OPERATIONAL_DECISION = NO_GO.
