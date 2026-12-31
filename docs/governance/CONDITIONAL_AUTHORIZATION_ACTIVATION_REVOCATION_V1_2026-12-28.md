# VORNEQ Conditional Authorization / Activation / Revocation Protocol v1

**Date:** 2026-12-28  
**Classification:** DESIGN + ISOLATED UNIT-TEST MODEL; NOT LIVE / NOT EXECUTABLE  
**Base:** `main` at `c58ae6385838f15a285249bd0606f441fb1c6f52`

## 1. Purpose and non-goals

This protocol separates an owner's conditional approval from a later, explicit activation decision. A conditional record is evidence of intent and scope only. It MUST NOT publish a successful `merge-authorization` status, satisfy a required check, convert a Draft PR, merge a PR, or authorize deployment, migration, LAB work, paid services, or repository-settings changes.

The accompanying Python module is an isolated policy model. It is not imported by the production merge evaluator or workflow and has no GitHub client, network access, token handling, or status-writing capability. Its `ACTIVATION_ACCEPTED_MODEL_ONLY` state is a model classification only; the implementation deliberately returns `executable=False`. No live execution path is implemented by this PR.

## 2. Scope binding

Every record binds all of:
- repository identity (fixed by the repository in a future integration),
- PR number,
- full 40-character lowercase head SHA,
- full 40-character lowercase base SHA,
- unique authorization ID.

Any change to PR number, head SHA, or base SHA invalidates the record for the new target. A new conditional owner record is required.

## 3. Strict command grammar

Each command occupies the entire comment body. No Markdown, quotation, suffix, prefix, or explanatory prose is allowed in the machine command comment.

```text
OWNER-AUTH-CONDITIONAL <AUTH-ID> PR #<number> @ <40-hex-head> BASE @ <40-hex-base>
OWNER-AUTH-ACTIVATE <AUTH-ID> PR #<number> @ <40-hex-head> BASE @ <40-hex-base>
OWNER-AUTH-REVOKE <AUTH-ID> PR #<number> @ <40-hex-head> BASE @ <40-hex-base>
```

AUTH-ID is 3–80 ASCII characters, starts with an alphanumeric character, and thereafter contains only letters, digits, dot, underscore, or hyphen. SHA values are exactly 40 lowercase hexadecimal characters. PR number is a positive decimal integer.

The existing legacy grammar `OWNER-AUTH-MERGE ...` is not an alias for any command above. This PR does not change or reinterpret legacy records, including the conditional owner decision comment already recorded on PR #943.

## 4. Lifecycle and fail-closed rules

| Event | Result | Permission effect |
|---|---|---|
| Valid CONDITIONAL | `CONDITIONAL_RECORDED` | None; never executable |
| ACTIVATE without matching prior conditional | `NO_AUTHORIZATION` | Deny |
| ACTIVATE while any prerequisite is missing | Remains `CONDITIONAL_RECORDED` | Deny; no deferred activation |
| ACTIVATE before gate evidence timestamp | Remains `CONDITIONAL_RECORDED` | Deny; later evidence cannot revive it |
| ACTIVATE after all gate evidence | `ACTIVATION_ACCEPTED_MODEL_ONLY` | Model-only; live evaluator remains disconnected |
| Valid REVOKE for the matching authorization | `REVOKED` | Deny |
| SHA / PR mismatch, edited comment, wrong author | Ignored as evidence for a grant | Deny |
| Edited or imprecise REVOKE by the owner for this PR | `REVOKED` | Deny |
| Missing or malformed comment inventory | `INDETERMINATE` | Deny |

A rejected activation is not queued. If the owner activates too early, the owner must issue a new ACTIVATE command after all evidence is complete. A later CI success cannot retroactively activate an earlier command.

## 5. Activation evidence contract

The activation record is eligible in the isolated model only when a complete pre-activation evidence snapshot:
- binds the same PR number, head SHA, and base SHA;
- has a trustworthy `verified_at` timestamp not later than the ACTIVATE comment;
- records success for the 12 pre-activation required contexts (all 13 except `merge-authorization`):
  - `test (3.11)`, `test (3.12)`, `test (3.14)`;
  - `test-postgres (3.11)`, `test-postgres (3.12)`, `test-postgres (3.14)`;
  - `test-postgres-18 (3.11)`, `test-postgres-18 (3.12)`, `test-postgres-18 (3.14)`;
  - `dependencies`;
  - `worker-dependencies (3.14)`, `worker-hosted-integration (3.14)`;
- explicitly verifies `findings_resolved`, `readiness_approved`, `pre_activation_readback`, and `ruleset_verified`.

The `merge-authorization` context is intentionally excluded from pre-activation prerequisites: it is the evaluator output that can only be published after the explicit ACTIVATE event has been validated. Requiring it before ACTIVATE would create a circular dependency. After a future, separately approved integration validates ACTIVATE, the evaluator may publish that context; a fresh final readback must then confirm all 13 required contexts. This model does not publish that status.

The booleans are evidence inputs for unit tests, not claims that those facts have been verified in this PR. H-01, M-03, S-06, S-04 remain unresolved until independently evidenced. The separate readiness decision to leave Draft is not inferred from conditional approval.

## 6. Identity, ordering, and revocation

**Correction 2026-12-30 (candidate, owner review pending).** Grants stay strict; revocations are read generously, because a missed revocation is the dangerous error. The owner is identified by the immutable account ID 199411505 in addition to the login.

Only the configured owner account (ID and login) with GitHub user type `User` and `author_association=OWNER` is eligible. Grant comments must be unedited (`created_at == updated_at`); malformed timestamps or incomplete comment inventory fail closed. Events are ordered by timestamp and comment ID. An owner comment that starts with `OWNER-AUTH-REVOKE` revokes the named authorization ID for this PR, whatever head or base it names and also when it was edited. Without a readable ID it revokes every ID recorded so far for this PR. A comment that clearly names only another PR does not apply. A revocation also counts when the owner record is incomplete or contradictory (matching account ID, login or `OWNER` association, but not all of them); such a record can never grant. An authorization ID belongs to the first PR, head and base it was recorded for and is refused for any other target. A deleted revocation comment is still lost; durable revocation (H-01, S-06) remains open. The model has no expiry and accepts gate evidence of any age before the activation; both need an owner decision on the time limits. A revoke record creates a tombstone even if it arrives before the matching conditional record. That authorization ID is permanently rejected within this event history. It cannot be reused or revived by later gate success; a new conditional authorization ID is required.

The model requires an explicit `comments_complete=True` input before it can classify any event history as complete; the default is `False`, and an unconfirmed or partial inventory returns `INDETERMINATE`. This flag is a model input, not proof that GitHub pagination was actually exhausted.

A production design must additionally prove the identity source, pagination completeness, ordering semantics, revocation durability, replay protection, race handling, and evaluator provenance. These properties are not established by this model.

## 7. Required unit and negative tests

The test module covers:
- strict grammar, malformed IDs, SHA formats, extra text, and command formatting;
- owner login, user type, association, and immutable comments;
- conditional record never producing executable permission;
- activation without a prior conditional record;
- activation with missing, stale, or mismatched gate evidence;
- all 12 pre-activation contexts, post-activation 13-context distinction, and each mandatory boolean gate;
- no retroactive activation when evidence arrives after the ACTIVATE event;
- explicit activation after evidence is available;
- revocation, replay, different authorization IDs, and wrong SHA/PR;
- incomplete or malformed comment inventory and invalid input fail-closed behavior.

Tests are added to the existing governance regression invocation in `scripts/ci_offline_tests.sh`. CI results must be read back on the exact new PR head; no prior SHA's result may be reused.

## 8. Integration boundary and required future approvals

This PR does not:
- modify `scripts/merge_authorization.py`;
- modify `.github/workflows/merge-authorization.yml`;
- modify any branch protection or Ruleset;
- write a GitHub commit status from the new module (the unchanged, pre-existing workflow may publish its ordinary fail-closed status on this PR);
- modify PR #943 or its owner comment;
- issue any `OWNER-AUTH-ACTIVATE` command;
- merge, deploy, migrate, or start LAB work.

A future integration requires a separate PR, a documented threat model, independent review of GitHub identity and status/check ownership, live API semantics verification, race/replay testing, exact-SHA CI/Security evidence, and separate explicit owner authorization. The current model must not be wired into the live evaluator by implication.

## 9. Acceptance criteria for this PR

1. The addendum describes a non-automatic, two-step lifecycle and immutable SHA binding.
2. The isolated model cannot write status or call GitHub.
3. Conditional records always return non-executable.
4. An activation event is rejected unless all prerequisites were evidenced before that event.
5. Later evidence cannot revive a rejected activation.
6. Revocation overrides the matching authorization.
7. Negative tests cover invalid identity, mutation, replay, scope mismatch, missing evidence, and incomplete checks.
8. The governance test runner invokes the new unit test module.
9. Exact-head CI and Security Audit are reviewed before any disposition.
10. PR remains open; no merge or release authorization is implied.

**Disposition:** `DESIGN_AND_TEST_MODEL_ONLY`; live authorization integration is out of scope. All standing VORNEQ holds remain unchanged.
