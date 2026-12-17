# R3-E-A-V2-R1 component inventory

DESIGN DRAFT. Pinned parent 0fe59494c29042c4385be85f552ac8d0656ffe5f. Source retrieval verified; full semantic review and native qualification pending.

| Source | Blob | Disposition |
|---|---|---|
| docs/OPS02_EXTERNAL_RELEASE_ANCHOR_LAB.md | 21f66e965833441d560221a0f07505bb61a9bc7d | Reuse protocol concepts; synthetic shared failure domain, not operational authority |
| docs/OPS02_GITHUB_PROTECTED_ANCHOR_ADAPTER_LAB.md | fab8fa68501f5ec87d48d0bc9f1ff9c77b6bafcb | Reuse publication adapter design; no independent freshness claim |
| apps/ai_ledger/models.py | 310a8fb76e7385430ccd5299bbbb900439a3df8d | Preserve existing accounting semantics; mapping pending |
| apps/ai_ledger/bound_ledger.py | f60fc8561d64f498623635e4546c83f6299cf525 | Review reserve, consume, settle and fixture dispatch; no new authority |
| apps/ai_ledger/restore_witness_lab.py | 167f88b1ab67904bc18854522e51ac5fdeadb4d6 | Reference only; synthetic witness |
| labs/worker_release_r2a/prototype/vdeploy_prototype_schema.sql | d0c75b85df6e7adffdc7f35682052cab744d772f | Reference prototype; native qualification pending |

Ledger model inventory: BudgetAccount, BudgetReservation, ExternalUsageRecord, ProductionImageUsage, ProviderTariff, ProviderBudgetAccount, ProviderBoundReservation. Full field-level mapping pending. Tenant/session/token inventory pending. Historical source mapping pending. No runtime changes; both holds preserved; NO_GO.
