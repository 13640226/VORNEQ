# D12-Q01-FIX-02C — target rebind checkpoint (2026-12-10)

## Owner decision D12-R1

Reaffirmed in the owner conversation. D11 and option A remain SUPERSEDED. Unified Capability Admission remains deferred to D10. M1 selected. Target R01:
- Commit: `0fd253b85fd2daecc363d29bbff026b4c14be316`
- Tree: `a19c5559f823388a0f7761c94cc8387547feb580`

No unnecessary main merge until R01. This checkpoint is documentary only, not a live migration or deployment grant. The publication branch must remain separate from main.

## Verified evidence

- Target commit/tree checked directly against GitHub; old candidate differs by two documentation files only.
- Seven parent manifests, 3028 entries including overlaps: all rehashed successfully.
- Fifteen source files verified against GitHub blob identifiers, local tree and historical source bytes, including all six M1 migrations, Router, requirements, settings, audit model and migration, C02 source and build script.
- Read-only source subset guard: 8/8 unit tests PASS; actual 15-file source check PASS. Not a complete checkout attestation, runtime binding or migration admission.
- Recorded reference: Python 3.14.3, Django 5.2.19, PostgreSQL 18.7. Django wheel/distribution hash and actual runtime Router behavior remain PENDING.
- Historical 7228 regression executions and C5 WAL evidence preserved without rerun.
- A local inventory decoding error occurred after successful parent/source checks; BOM-aware reading corrected it. Not a PostgreSQL failure.

## Local evidence anchors

Original local manifest (7/7 verified again before publication):
`7087472f6688926e3b26687db34cfe6fd575b6574a466631b3e6d4bdf9004ff6`

```text
86c99668195f35326a7b973879e621c11c6b8ba8a380b083ac419ee9a79ff5d5  BINDING_TESTS.txt
f7e19bdbe955795da3d40a83aec4358ae2b5c5e870b674e76db87ca7b19d45e0  FINAL_SUMMARY.json
72cd204e45455b765731f0bb290f34099afe779c8fb528dc9046641271ee7f0b  OWNER_DECISION.md
6d1c3fe818e2e73ef6b4b836ba5c8406109508d15371dee0ed3c72c275788f1d  REVISED_EXECUTION_CONTRACT.md
32aa3dd9deda576704dbe7e73611ab9a65e28d08cb6ee2d68c50cc2c6631389d  TARGET_BINDING.json
662ffa8e5f8fc2943b918818100928790cd5ff7ff7e079369209007a4b665511  test_verify_binding.py
7cfc0f6e020043d70659a43fd1bc229a0f3c50b354e7053b4cd81e818ee8fec2  verify_binding.py
```

The original evidence and executable guard/test files remain local and unmodified. target-binding.json is a normalized public copy, not byte-identical original evidence. Hash anchors alone are not independent attestation.

## Remaining qualification

The revised transaction ordering and detector contract are documented in the sealed local checkpoint, not implemented as a new runtime runner or detector. R1/R2/R3 NOT EXECUTED; C7/C8A/C8B BLOCKED / NOT QUALIFIED. Actual executor plan, runtime distribution binding, database identity, admission/completion, replay protection, recovery and hosted G01 remain open. No alternate execution route attempted for previously restricted runtime operations.

M01 and R01 require distinct later owner grants. D09-R3b, D09-R4, D10, M2 and Ledger 0003 remain deferred, not PASS. No live database, flag, ACL, financial, worker or Production changes.

```text
D11 = SUPERSEDED
M1_PATH = SELECTED
TARGET_BINDING = PASS
PARENT_MANIFEST = 3028/3028 PASS
SOURCE_BINDING = 15/15 PASS
SOURCE_GUARD = 8/8 PASS
FIX02C_RUNTIME = HOLD
DEPLOY_GO = NO
LIVE_RELEASE_HOLD = PRESERVED
```
