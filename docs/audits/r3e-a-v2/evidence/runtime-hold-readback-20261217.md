# Runtime hold readback — 2026-12-17 (read-only partial observation)

Owner OD-R3E-43 and explicit confirmation of workspace scope. Render control-plane read-only service, deployment and variable-name metadata observed after #874 preliminary merge `b45498271b1d56d6958331b64b7ec11587c4794d`. No secret values requested or captured; no runtime access, paid invocation, deployment, database, restore, migration, configuration or suspension change. Service metadata is not proof of effective in-process configuration or database hold values.

| Service role | Auto deploy | Render suspension | Last observed LIVE revision |
|---|---|---|---|
| Production web | off | not_suspended | `1f8d277b7e7b1fd5f6740c9dc65f47610f070a19` |
| Staging web | off | not_suspended | `1f8d277b7e7b1fd5f6740c9dc65f47610f070a19` |
| Image worker | off | not_suspended | `579856048e86c8fe462f3fccac185f8c83262309` |

The image worker is observed not suspended and has a live deployment. This was reported to the owner; it does not establish that paid processing or any admission path is enabled. Service-level environment variable key-name metadata was read, but the connector does not expose values or linked-group values. Runtime effective flag values not verified. No assumption of hold release or preservation in live application is made; policy holds remain preserved and no operational approval is given. Further effective-value evidence requires a separate authorized read-only, redacted observation; no service mutation in this scope.

LIVE_RELEASE_HOLD_EFFECTIVE = UNKNOWN
FINANCIAL_OPERATIONAL_HOLD_EFFECTIVE = UNKNOWN
AUTO_DEPLOY = OFF for all three observed services
LIVE_RELEASE_HOLD_POLICY = PRESERVED
FINANCIAL_OPERATIONAL_HOLD_POLICY = PRESERVED
FINAL_OPERATIONAL_DECISION = NO_GO
