# VORNEQ Feature Flags — snapshot inventory (INV-06)

Audit reference: 2026-12-13T18:49:25Z (audit session began; observations taken during this session)

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

Source: config/settings.py at pinned main; direct key-name readback of all three Render services. Values intentionally UNKNOWN; P=direct key present, N=not listed among direct service keys. N is not proof of absence from linked groups or effective false. Defaults refer to pinned source, not running SHA. Owner is VORNEQ owner; no activation implied. Selected 22 relevant flags/mode, not exhaustive repository-wide inventory.

| Flag | Code default | Staging | Production | Worker | Activation prerequisites (summary, not new authorization) | Owner |
|---|---|---|---|---|---|---|
| VORNEQ_AI_CORE_ENABLED | false | UNKNOWN (P) | UNKNOWN (P) | UNKNOWN (N) | dev or approved staging path plus flag; production has separate gate | Owner |
| VORNEQ_AI_PHASE_B_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (N) | dev or approved staging trial; configured model and gate | Owner |
| VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED | false | UNKNOWN (N) | UNKNOWN (P) | UNKNOWN (N) | production only; existing owner/model/ledger admission | Owner |
| VORNEQ_AI_CONVERSATIONS_ENABLED | false | UNKNOWN (P) | UNKNOWN (P) | UNKNOWN (N) | owner-scoped conversation admission and identity | Owner |
| VORNEQ_AI_MODEL_SELECTION_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | new conversation only, approved configured model, no automatic fallback | Owner |
| VORNEQ_AI_FILE_INTAKE_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | qualified intake limits and owner-scoped access | Owner |
| VORNEQ_AI_CHAT_RECOVERY_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (N) | staging recovery controls | Owner |
| VORNEQ_AI_CHAT_RECOVERY_PRODUCTION_ENABLED | false | UNKNOWN (N) | UNKNOWN (P) | UNKNOWN (N) | production recovery and separately qualified release | Owner |
| VORNEQ_AI_CHAT_STREAMING_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (N) | existing streaming and financial admission | Owner |
| VORNEQ_AI_CHAT_JOBS_ENABLED | false | UNKNOWN (N) | UNKNOWN (P) | UNKNOWN (N) | durable job and financial qualification | Owner |
| VORNEQ_AI_CHAT_JOBS_PRODUCTION_ENABLED | false | UNKNOWN (N) | UNKNOWN (P) | UNKNOWN (N) | production job controls, general jobs gate | Owner |
| VORNEQ_AI_LEDGER_ENABLED | false | UNKNOWN (P) | UNKNOWN (P) | UNKNOWN (P) | hosted ledger identity, DB config and existing policy | Owner |
| VORNEQ_AI_LEDGER_MODE | shared | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | local only development; hosted local denied | Owner |
| VORNEQ_MUSIC_STUDIO_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | domain service qualification | Owner |
| VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | both music flags and registry/owner admission | Owner |
| VORNEQ_MEMORY_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | memory isolation and consent qualification | Owner |
| VORNEQ_AI_IMAGE_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (P) | image capability and applicable worker gates | Owner |
| VORNEQ_AI_IMAGE_UI_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (P) | UI presentation distinct from paid processing | Owner |
| VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED | false | UNKNOWN (N) | UNKNOWN (P) | UNKNOWN (N) | production preview admission, no paid implication | Owner |
| VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (P) | separate paid authority, ledger, limits | Owner |
| VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED | false | UNKNOWN (P) | UNKNOWN (N) | UNKNOWN (P) | qualified worker identity and paid authorization | Owner |
| VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED | false | UNKNOWN (N) | UNKNOWN (N) | UNKNOWN (N) | worker qualification, processing separate from UI | Owner |

Financial research LAB must remain isolated; the review's VORNEQ_FINANCIAL_RESEARCH_LAB_ENABLED name is not established as a normal product setting by inspected settings.py. Do not add a guessed flag. Existing B6 test-only URLconf and authorization must be inspected before any change.

Deactivation policy: use the existing capability-specific stop/gate when authorization expires, evidence fails or a cost/security incident occurs; owner approval and impact assessment before changing live configuration. Preserve reconciliation of outstanding financial obligations; disabling new calls must not erase or silently abandon in-flight records. Do not force all environments to identical flags: staging-first and separation are intentional. Existing docs/operations/environment-parity.md and apps/core/environment_parity.py are authoritative mechanisms; use them to refresh values through authorized redacted runtime audit. No config change or secrets read.
