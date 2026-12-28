# VORNEQ Bootstrap Verifier V1
Date: 2026-12-29
Classification: OWNER-CONTROLLED / READ-ONLY / DATA-ONLY

## Scope and trust boundary
The verifier is owner-controlled source on a dedicated test branch. PR content is fetched only through GitHub GET APIs as inert data. No PR checkout, import, eval, subprocess, action, workflow, test, package installation, or build is permitted. The verifier never writes refs, files, comments, statuses, or artifacts to GitHub. Fork PRs are rejected in V1.

## Inputs and identity
Inputs: repository owner/name, positive PR number, optional read-only GitHub token via environment. The verifier reads PR state/head/base, head commit tree, paginated changed-file metadata, and exact blobs. It rejects invalid SHA values, non-open PRs, fork PRs, truncated trees, path traversal, tree/PR SHA mismatch, non-regular entries, invalid blob identity, and incomplete API responses. It re-reads PR metadata after scanning and returns STALE_INPUT if head/base changed.

## Integrity and limits
For every accepted blob, verify Git object identity as SHA-1 over `blob <byte-length>\0<bytes>`, and compute SHA-256. Record path, mode, size, Git blob SHA, SHA-256, and findings. Enforce 1 MB per-file and 300 changed-file limits. Do not follow Git LFS pointers.

## Static analysis
Python uses ast.parse only; no candidate import, execution, bytecode, compilation, or test invocation. YAML uses PyYAML SafeLoader only when installed in the trusted verifier environment; otherwise INDETERMINATE. Other UTF-8 files receive encoding validation only. Binary, oversized, LFS, symlink, submodule, unknown or incomplete inputs fail closed or become INDETERMINATE.

## Manifest
JSON output records verifier version, repository/PR, immutable source tuple, timestamps, file inventory, hashes, checks, execution claims, limitations, and classification. Manifest SHA-256 is calculated over canonical sorted compact JSON before adding the hash field. Output is created exclusively; existing files are not overwritten.

## CI and authorization
The branch name matches the existing `test/**` push trigger. CI may execute the trusted main-derived project/test suite and this owner-authored verifier test module. PR #943 is not checked out or executed. No workflow dispatch, Ruleset change, merge, deployment, migration, database operation, or LAB action is included. Direct main update was attempted under explicit owner exception but GitHub rejected it because the active repository rule requires a PR and 13 required status checks.

## Limitations
V1 does not prove Required Check App binding, stale-success invalidation, evaluator runtime behavior, database append-only ACL, durable tombstones, checkpoint/restore, or production enforcement. It does not publish a Required Check. Its successful result means STATIC_ONLY, never VERIFIED.
