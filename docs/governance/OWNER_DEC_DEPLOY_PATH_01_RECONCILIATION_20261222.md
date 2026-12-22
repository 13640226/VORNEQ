# OWNER-DEC-DEPLOY-PATH-01 — Reconciliation Record

**Status:** DOCUMENTATION RECONCILIATION PROPOSAL — PENDING REVIEW  
**Date:** 2026-12-22  
**Repository:** 13640226/VORNEQ  
**Baseline main SHA:** `a2f03d58c4ac19ef2ec355ca78661de2bf845f70`  
**Related issue:** [#448](https://github.com/13640226/VORNEQ/issues/448)  
**Related owner decision:** [D05, 2026-12-09](https://github.com/13640226/VORNEQ/issues/340#issuecomment-7536328525)

## 1. Purpose

This document reconciles the historical deployment wording in Issue #448 with the later owner-reaffirmed deployment policy. It is a prospective clarification record. It does not rewrite, erase, or retroactively reinterpret historical deployment evidence.

## 2. Source precedence and interpretation

Issue #448's original body records the deployment rules as they stood when that issue was written, including manual Render Dashboard deployment. The later owner decision D05 expressly reaffirms the deployment-path decision `OWNER-DEC-DEPLOY-PATH-01` and states that the permitted ordinary deployment path is the documented GitHub Actions Deploy workflow, personally initiated by the repository owner after separate authorization.

Accordingly, for prospective ordinary deployments, the later owner-reaffirmed decision governs where the older Issue #448 body uses inconsistent Dashboard wording. The older text remains historical evidence and must not be silently edited or deleted.

The current `.github/workflows/deploy.yml` and the existing G4 runbook already describe the owner-triggered GitHub Actions path and SHA-bound authorization. This reconciliation does not change those implementation files.

## 3. Prospective ordinary deployment path

The ordinary deployment path is:

1. The repository owner personally initiates the official GitHub Actions **Deploy** workflow.
2. The target environment and exact full 40-character SHA on `main` are explicitly selected.
3. A valid, unique, unedited, non-revoked SHA-bound `OWNER-AUTH-DEPLOY` authorization must be present in Issue #448.
4. All mandatory preflight checks, including owner identity, exact SHA, required checks, and applicable environment prerequisites, must pass.
5. The workflow's trigger-time revalidation and post-deployment SHA health/smoke checks remain mandatory.
6. If any check fails or returns an uncertain result, execution stops fail-closed. No Dashboard deployment, alternate hook, API call, or assistant-triggered workflow may be used as a workaround.

AI assistants must not initiate or trigger Deploy workflows.

## 4. Separate authorizations remain mandatory

This clarification does not grant or imply:

- authorization to merge this or any other PR;
- authorization to deploy any SHA or environment;
- authorization to run a database migration or access live database contents;
- authorization to deploy, activate, or process work on the Worker;
- authorization to change secrets, flags, credentials, Render configuration, or release controls;
- risk acceptance or closure of any security finding.

Every deployment still requires its own applicable exact-SHA owner authorization. Migration, Worker deployment, processing activation, and financial activation remain separate decisions and authorizations.

## 5. Preserved governance and holds

Nothing in this reconciliation closes or overrides:

- `HARD_STOP` authority questions;
- `C02 = OPEN_CRITICAL`;
- `SC_07 = OPEN_CRITICAL`;
- `GOV_BREACH_01 = OPEN`;
- `LIVE_RELEASE_HOLD = PRESERVED`;
- `FINANCIAL_OPERATIONAL_HOLD = PRESERVED`;
- `DATABASE_GO = NO`;
- `MIGRATION_GO = NO`;
- `DEPLOY_GO = NO`;
- `PRODUCT_RELEASE_GO = NO`.

The prospective retirement of the blanket ordinary-development STOP_340 does not remove these independent controls.

## 6. Evidence and limits

This record is based on the owner-reaffirmed D05 comment, the current Issue #448 body, the current main-branch Deploy workflow, and the existing G4 runbook. It reconciles policy wording; it is not an independent test of the effectiveness of the hosted deployment controls.

## 7. Disposition

`OWNER-DEC-DEPLOY-PATH-01 = REAFFIRMED BY D05`  
`ORDINARY_DEPLOY_PATH = OWNER-INITIATED GITHUB ACTIONS WORKFLOW`  
`HISTORICAL ISSUE #448 BODY = PRESERVED`  
`ISSUE #448 TEXT RECONCILIATION = DOCUMENTED BY THIS PR; ORIGINAL BODY NOT EDITED`  
`MERGE_AUTHORIZATION = NOT GRANTED`  
`DEPLOY_AUTHORIZATION = NONE`  
`MIGRATION_AUTHORIZATION = NONE`  
`WORKER / PROCESSING / FINANCIAL AUTHORIZATION = NONE`

**Proposal != Approval != Execution Authorization != Verified Evidence.**
