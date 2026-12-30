# PR #943 — Bootstrap Verification V1
**Date:** 2026-12-29  
**Repository:** 13640226/VORNEQ  
**PR:** #943  
**Branch:** `fix/mae-owner-revoke-multigroup-v1`  
**Design scope:** S-04 evaluator bootstrap / provenance verification  
**Classification:** DESIGN_ONLY — REGISTERED IN PR — NOT EXECUTED — NOT VERIFIED  
**Safety boundary:** no PR-controlled code execution; no workflow dispatch; no Ruleset, main, database, deployment, or LAB mutation.

---

## 1. Purpose

Bootstrap Verification V1 defines a safe way to inspect and verify a proposed evaluator revision when the trusted base workflow still executes the evaluator from the base branch.

The bootstrap problem is circular:

- The base workflow is trusted and is the only workflow allowed to hold privileged `pull_request_target` permissions.
- The candidate evaluator and candidate workflow changes are supplied by the PR and therefore are untrusted input.
- A workflow running from the base revision cannot prove that candidate code ran, because it deliberately does not run that code.
- Running candidate code merely to test it would cross the stated boundary and is prohibited by this V1.

V1 therefore verifies candidate source as **data**, not as executable code. It establishes identity, provenance, structural properties, and reviewable evidence. It does not claim runtime behavioral equivalence or successful enforcement.

## 2. Threat model and trust boundaries

### Trusted components

1. GitHub API responses obtained over authenticated, read-only access.
2. The protected base commit SHA and its repository identity, captured before candidate inspection.
3. A separately reviewed bootstrap verifier whose implementation is already trusted and is not loaded from the PR candidate.
4. Cryptographic digest functions implemented by the trusted verifier/runtime.
5. The final evidence record and its independently read-back GitHub metadata.

### Untrusted inputs

- PR title, body, comments, labels, branch names, filenames, and all PR file contents.
- Candidate workflow YAML, Python source, shell scripts, tests, build files, dependency manifests, and generated artifacts.
- Any executable, package, action, container, script, test runner, or configuration obtained from the PR branch.
- Candidate-provided hashes, claims, logs, status names, and provenance statements until independently recomputed or read back.

### Prohibited actions in V1

- No checkout of the candidate branch into an executable workspace.
- No `python`, shell, Node, action, container, test runner, import, `eval`, dynamic loading, or build step using candidate content.
- No `pip install`, dependency resolution, package hooks, Makefile, task runner, or candidate-defined command.
- No use of PR-provided GitHub Actions, reusable workflows, composite actions, Dockerfiles, or scripts.
- No privileged token, write permission, secret, environment, deployment credential, or database credential is exposed to candidate material.
- No Commit Status or Check Run success is published by this design.
- No Ruleset modification or bypass is attempted.

## 3. V1 verification architecture

The verifier is an independently maintained, trusted read-only process. Candidate files are fetched through GitHub's content/API endpoints as opaque bytes or text. They are never checked out or executed.

### Phase A — Freeze and identify the target

Capture and validate:

- repository numeric ID and canonical `owner/name`;
- PR number and open/draft state;
- exact PR head SHA and base SHA;
- base branch name and base repository ID;
- candidate commit tree SHA;
- event type and event/run identifiers, if the inspection was triggered by an event;
- retrieval timestamp and API response metadata.

Reject abbreviated SHAs, branch-name substitutions, tag names, repository redirects, fork/repository identity changes, missing fields, inconsistent API responses, or any mismatch between the PR snapshot and commit metadata.

Re-read PR head/base/state after all file retrieval. If any value changes during inspection, discard the attempt as `STALE_INPUT`; do not combine evidence from different snapshots.

### Phase B — Fetch candidate source as inert data

For every in-scope path:

1. Fetch the exact blob at the captured candidate commit SHA, not at a moving branch name.
2. Verify the returned blob SHA against Git's object identity where the API exposes it; independently compute a content digest over the retrieved bytes.
3. Record path, mode, blob SHA, byte length, encoding, content digest, and retrieval result.
4. Reject symlinks, submodules, LFS pointers, binary/unknown encodings, oversized files, truncated content, or API responses that cannot be completely validated.
5. Do not write candidate files into a location where automated tools may execute or auto-discover them.

A manifest is created by the trusted verifier, not accepted from the PR. Missing or extra paths are recorded explicitly.

### Phase C — Static-only structural checks

Static checks operate on text/bytes and must not import or execute candidate modules.

Permitted checks include:

- YAML syntax parsing with a trusted parser configured not to resolve custom tags or instantiate objects.
- Workflow structure inspection: trigger types, permission declarations, job dependencies, checkout action references, ref expressions, environment-variable names, and whether any candidate-controlled path is invoked.
- Python syntax parsing using a trusted parser in parse-only mode; no module import, bytecode execution, test discovery, or evaluation.
- AST inspection for declared function names, call sites, environment lookups, network/status publication call structure, and prohibited dynamic-execution primitives.
- Exact textual/structural assertions for immutable SHA pinning, repository identity checks, `git rev-parse HEAD` verification declarations, and provenance fields.
- Dependency/action reference inventory and classification of mutable tags versus full commit pins.
- Diff review against the exact base SHA, including added, removed, and renamed files.

Static parsing is not proof that code behaves as intended. A syntactically valid workflow or AST may still contain semantic, race, authorization, or API-handling defects.

### Phase D — Independent expected-property review

A trusted specification, maintained outside the candidate tree, defines required properties. The verifier compares candidate structure against that specification.

At minimum:

1. No candidate PR code is executed in a privileged event context.
2. Evaluator source identity is an immutable full SHA, not `main`, a branch, or a tag.
3. PR evaluation binds the decision to exact repository ID, PR number, head SHA, base SHA, evaluator SHA, workflow run ID, attempt, and event type.
4. Issue-comment evaluation resolves current PR head/base from authenticated API data before any evaluator selection.
5. Merge-group evaluation binds the synthetic group head and event base SHA to the exact event payload and queue membership.
6. Checkout identity verification is explicit and fail-closed.
7. Missing, malformed, conflicting, stale, or untrusted provenance prevents success.
8. Final PR head/base/state is re-read before any future success publication.
9. Candidate workflow and evaluator files are never used as the verifier itself.
10. No fallback to a mutable ref occurs after a pin or API failure.

The reviewer must inspect the actual source and report each property as `PRESENT_STATICALLY`, `ABSENT`, or `NOT_DETERMINABLE_STATICALLY`. Do not use PASS/VERIFIED labels for static-only observations.

### Phase E — Provenance and evidence sealing

Produce a read-only evidence manifest containing:

- repository ID and canonical name;
- PR number, head SHA, base SHA, tree SHA;
- exact list of inspected paths and blob/content digests;
- trusted verifier identity and immutable verifier revision;
- verifier runtime/tool versions;
- static rule-set version and digest;
- start/end timestamps;
- before/after PR snapshot identifiers;
- per-rule result and reason;
- all API errors, omissions, retries, and rejected inputs;
- final classification and explicit limitations.

The manifest must be generated by the trusted verifier. A candidate-provided manifest is only another untrusted input.

The manifest can be retained as a review artifact or attached to the PR by a separately authorized human. V1 does not upload artifacts, create statuses, write comments, or publish check results automatically.

## 4. Handling `pull_request_target` and the bootstrap gap

The trusted base workflow must continue to run only trusted base-branch code. It must not check out the PR head for execution.

Consequences:

- A green run of the base workflow proves only what that base workflow executed.
- It does not prove that the candidate workflow or evaluator was loaded.
- A candidate self-test that was not invoked is not a test result.
- A successful unrelated CI job is not evidence that the candidate evaluator passed.
- A candidate static-analysis report cannot be trusted unless the analyzer and rules were independently pinned and executed outside the candidate tree.

V1 deliberately stops at static verification. It does not solve runtime testing of candidate code. That requires a separately approved, isolated, disposable, credential-free execution environment with explicit resource and network restrictions, and a distinct threat review. Such execution is outside the present authorization.

## 5. Event-specific bootstrap contract

| Event | Trusted identity source | V1 treatment |
|---|---|---|
| `pull_request_target` | Base workflow revision + authenticated PR snapshot | Inspect candidate commit as inert data; do not checkout/execute candidate |
| `issue_comment` | Base workflow revision + API-resolved PR number/head/base | Comment is an untrusted trigger; never treat comment text as authorization evidence in bootstrap |
| `merge_group` | Base workflow revision + validated event payload + API queue inventory | Inspect relevant source refs as data; do not execute candidate evaluator |
| Manual read-only review | Explicit repository/PR/head/base tuple | Require exact SHA tuple and repeat snapshot readback |

No event is permitted to substitute a branch name for a full commit SHA. No event is permitted to use a PR-supplied workflow as the trusted verifier.

## 6. Failure semantics

The following outcomes are distinct and must not be conflated:

- `BOOTSTRAP_NOT_STARTED`: trusted verifier did not start.
- `INPUT_IDENTITY_REJECTED`: repository/PR/SHA identity failed validation.
- `STALE_INPUT`: PR head/base/state changed during inspection.
- `SOURCE_FETCH_INCOMPLETE`: missing, truncated, or inconsistent candidate source.
- `STATIC_CHECK_FAILED`: one or more structural properties are absent.
- `STATIC_CHECK_INDETERMINATE`: source cannot be safely or reliably parsed.
- `STATIC_REVIEW_COMPLETE_LIMITED`: static checks completed, but runtime behavior is untested.
- `BOOTSTRAP_EVIDENCE_UNSEALED`: evidence manifest could not be independently read back or retained.
- `BOOTSTRAP_STATIC_ONLY_NOT_VERIFIED`: terminal V1 result when all static steps complete without proving runtime behavior.

Any error, ambiguity, timeout, API denial, pagination gap, or integrity mismatch is non-success. There is no fallback to `main`, no inferred SHA, and no success publication.

## 7. Acceptance criteria for a future V1 implementation

A future implementation may be considered eligible for independent review only when all of the following are demonstrated:

1. The verifier source and rule-set are outside the candidate PR and pinned to immutable revisions.
2. The verifier has read-only GitHub permissions and no secrets or deployment/database credentials.
3. The candidate is fetched by exact commit/blob identity and never checked out or executed.
4. The verifier rejects branch/tag refs, short SHAs, repository mismatch, changed PR head/base, missing blobs, and incomplete API pagination.
5. Static parsing is demonstrably non-executing; tests prove no import, subprocess, dynamic evaluation, package install, or action invocation occurs.
6. Every inspected file has a content digest and the complete inventory is sealed in the evidence manifest.
7. Static rules are independently versioned and their outputs are reproducible from the same immutable input tuple.
8. The verifier clearly labels static observations and never emits a GitHub required-check success.
9. The evidence manifest is independently read back and matches the captured source tuple.
10. A hostile review confirms that malformed candidate content cannot escape the inert-data boundary.

Acceptance of these criteria would qualify only the **bootstrap static-inspection mechanism**. It would not qualify the Merge Authorization control, GitHub App identity, Required Check enforcement, H-01, M-03, S-06, or release authorization.

## 8. Out of scope / future authorization gates

The following require separate design review and explicit authorization before implementation:

- isolated dynamic execution of candidate code;
- GitHub Actions workflow changes on the base branch;
- workflow dispatch or new trusted workflow triggers;
- GitHub App installation/identity or Required Check configuration;
- Ruleset mutation;
- status/check publication or stale-success invalidation;
- storage schema, database roles, ACLs, migrations, or independent checkpoint deployment;
- Staging, Production, LAB, deployment, or paid-service activity.

## 9. Current PR #943 registration record

This document is a design artifact only. It registers the safe bootstrap boundary and the evidence contract for future implementation.

- PR #943 remains OPEN / DRAFT / UNMERGED.
- Candidate head at design registration: `1cfd87a300ac92f3db64f3651ed97806aa8abb4a` (must be re-read before any future implementation).
- Base SHA at design registration: `c58ae6385838f15a285249bd0606f441fb1c6f52`.
- S-04 candidate implementation remains `IMPLEMENTED_NOT_VERIFIED`; this document does not upgrade that status.
- H-01, M-03, and S-06 remain OPEN.
- No code from the candidate PR was executed as part of this design/registration action.
- No workflow was dispatched; no CI result is claimed by this document.
- No main, Ruleset, database, Staging, Production, LAB, or deployment mutation occurred.

**Final classification:** `BOOTSTRAP_VERIFICATION_V1 — DESIGN_ONLY / REGISTERED / NOT EXECUTED / NOT VERIFIED`.
