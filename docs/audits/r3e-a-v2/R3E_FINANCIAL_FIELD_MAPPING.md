# Financial field mapping — R1

Pinned parent 0fe59494c29042c4385be85f552ac8d0656ffe5f; apps/ai_ledger/models.py blob 310a8fb76e7385430ccd5299bbbb900439a3df8d. Source model review only; no runtime qualification.

| Existing model / fields | Contract mapping | Required evidence |
|---|---|---|
| BudgetAccount: ledger_id, total_allowance_micro, safety_reserve_micro, consumed_before_micro, reserved_micro, finalized_micro, uncertain_micro | FF-REQ-01/05; remaining subtracts all five deductions | Operation-level reconciliation and counter consistency |
| BudgetReservation: id, account, environment, service_id, git_sha, actor_id, reserved_micro, observed_micro, status | FF-REQ-01/03; reserved/finalized/uncertain | Durable identity continuity and unknown outcome evidence |
| ExternalUsageRecord: account, amount_micro, note, recorded_at | FF-REQ-01/06; owner-recorded external consumption | Provenance and deduplication; no invoice equivalence assumed |
| ProductionImageUsage: id, account, actor_id, estimated_micro, observed_micro, status | FF-REQ-02/06; separate uncapped journal, not prepaid allowance | Independent coverage; no implied cap or authorization |
| ProviderTariff: id, provider_id, model_id, version, prices, token bounds, evidence_ref, verification | FF-REQ-04/06; fixture versus verified | Policy and tariff evidence; row creation not approval |
| ProviderBudgetAccount: id, active_tariff, total_allowance_micro, safety_reserve_micro, reserved_micro, finalized_micro, uncertain_micro, emergency_stop | FF-REQ-05; separate namespace, default stop true, sum constraint | Restore cannot silently increase availability |
| ProviderBoundReservation: id, account, tariff, actor_id, provider_id, model_id, tariff_version, environment, purpose, body_sha256, binding_sha256, price snapshot, token bounds, state, timestamps | FF-REQ-01/03/04; reserved/dispatched/finalized/uncertain shape | Durable reconciliation and policy evidence; fixture purpose only |

Legacy and provider namespaces MUST NOT be conflated. Actor IDs are integer fields, not proof of tenant ownership. Model constraints are not proof of complete runtime enforcement. All acceptance tests NOT_RUN. Both holds preserved; NO_GO.
