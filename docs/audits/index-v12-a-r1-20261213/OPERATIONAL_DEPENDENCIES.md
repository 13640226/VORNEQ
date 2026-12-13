# Independent operational dependency register

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

## Model recovery — HOLD for activation
Official OpenAI deprecation table lists 2026-12-11 shutdown for gpt-5-mini and gpt-6.1-terra as replacement: https://developers.openai.com/api/docs/deprecations ; candidate model https://developers.openai.com/api/docs/models/gpt-6.1-terra . Actual live environment model, project entitlement, pricing ledger, context/limits and end-to-end admission NOT_VERIFIED. No live model or tariff change. Index can safely clarify search and show only server-gated entries.

## Financial authority — residual HOLD
[PR #820](https://github.com/13640226/VORNEQ/pull/820) metadata OPEN / merged=false. Main commit message confirms #842 RECOVERY-28B-SPLIT merged with read-only reconciliation and synthetic ACL LAB. [Scope note](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/RECOVERY_28B_SPLIT.md) explicitly excludes financial writes, router, migrations and runtime authority. Residual operational financial authority, ACL installation, cross-DB recovery and rollback HOLD. Specific F01/F02/F03 closure across all branches not re-established. No migration or paid admission.

## Image worker — confirmed suspended
Render read-only service metadata: `srv-dc0gruuk1f9s739482p0` suspended by user; autoDeploy=no; updated 2026-12-09T06:27:10.724132Z. Staging and Production web services not suspended; autoDeploy=no. This is control-plane metadata, not process health or same-SHA deployment proof. Recent deploy listing response could not be decoded; deployed SHA and live process state NOT_VERIFIED. No worker resume, deploy, config or provider call. [Worker synchronization design](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/docs/OPS02_FIX_C_WORKER_SYNCHRONIZATION.md).

These tracks block their own operational activation, not non-operational Index or philosophy design. No secrets read or exposed.
