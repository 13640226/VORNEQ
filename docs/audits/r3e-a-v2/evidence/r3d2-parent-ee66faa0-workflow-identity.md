# R3-D-R2 historical workflow identity reconciliation (read-only, 2026-12-17)

Supplements prior parent identity and run/attempt readbacks. No workflow content, native execution or control-level test qualification asserted.

- PR #872 is OPEN DRAFT. Exact parent `ee66faa0a80fc3556bb480171172551e9fd8a687`, raw tree `091ed11a2be8f12daf685b1dcfdcf7781e975dcf`.
- Historical preview `e50217daae1f38f154556cef0551eb446f4736fb`, tree identical to parent, first parent `1f8d277b7e7b1fd5f6740c9dc65f47610f070a19`. Main now `b45498271b1d56d6958331b64b7ec11587c4794d`. Path-level comparison from earlier base to main: 26 commits ahead, 0 behind, 19 changed files, all docs/. This is not a refreshed preview tree.
- Exact parent run inventory: 10 listed, 9 predecessor pull_request runs and 1 historical authorization evaluator pull_request_target run. No workflow_dispatch returned; zero returned for historical preview SHA. No independent D2 execution.
- Workflow-file identity: mapped the run-reported workflow path to the exact parent Git tree using Git object metadata. These are **static parent file blobs**, not proof of the actually executed harness, especially for pull_request_target (base context may differ). No referenced script, dependency, checkout or individual test identity proven.

| Historical run | Event | Attempt | Workflow file (parent snapshot) | Blob SHA |
|---|---|---|---|---|
| 49949860112 | pull_request | 1 | `.github/workflows/ci.yml` | `583018de77d52960437aae49b9ed7d909be129aa` |
| 49949860155 | pull_request | 1 | `.github/workflows/quality-verification.yml` | `75b9939c5ff8185fed8298ea7a02194977c95c2e` |
| 49949860137 | pull_request | 1 | `.github/workflows/worker-r3d-crash-recovery-lab.yml` | `502f909500170e6af439cad679d9d015827aca86` |
| 49949860138 | pull_request | 1 | `.github/workflows/security.yml` | `df86cc3be61dbc15434bfb62df240e7490bee9d2` |
| 49949860075 | pull_request | 1 | `.github/workflows/backup-restore.yml` | `43d9e671c6be043b86974bf8a2bdddc03a400e9a` |
| 49949860092 | pull_request | 1 | `.github/workflows/worker-r3d-native-lab.yml` | `cb52b0e87ffda2da641168da9a5835de0ad45cbd` |
| 49949860079 | pull_request | 1 | `.github/workflows/worker-r3c-native-lab.yml` | `bf60c1708f507479838f27f58011d340be5252f7` |
| 49949860162 | pull_request | 1 | `.github/workflows/worker-r3b-native-lab.yml` | `f70f0e2610206df5580c933a3b4b9158b6b142c8` |
| 49949860066 | pull_request | 2 | `.github/workflows/worker-r2a-native-lab.yml` | `850fe94189acc0d2dfe4ec2c59ab416c9457a278` |
| 49949855948 | pull_request_target | 1 | `.github/workflows/merge-authorization.yml` | `b6476384d5f454e40ef7654f9320e233df247184` |

The 9 historical pull_request runs remain predecessor evidence only (39 successful jobs and 1 skipped per earlier exact attempt inventory). Governance evaluator is not a native control execution. No independent test identities or control mapping available. D2-01 parent identity verified but qualification pending; D2-02–13 NOT_RUN as independent D2; D2-14 NOT_RUN with conditional deferral only under OD-R3E-40. No status upgraded. Exact candidate, actual executed harness identity, independent run/job/test results, explicit skip dispositions and control-level mapping remain required before qualification. R3-D-R2 INCOMPLETE; R3-E-B BLOCKED; NO_GO.
