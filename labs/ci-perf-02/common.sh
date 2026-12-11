#!/usr/bin/env bash
# Host orchestration only. The project is run only in isolated containers.
set -Eeuo pipefail
umask 022
BASE=923addbd876516a6a224545601aa03d350896477
PARENT=d07915fde77ee74d6243aa4ce35463023dcd5c6d
PY_IMAGE=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
PG_IMAGE=postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
LAB="$GITHUB_WORKSPACE/labs/ci-perf-02"
OLD="$GITHUB_WORKSPACE/labs/music-fix05e-r1"
test "$GITHUB_REPOSITORY" = 13640226/VORNEQ
test "$GITHUB_REF" = refs/heads/test/ci-perf-02
test "$GITHUB_EVENT_NAME" = push
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^)" = "$PARENT"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git -C "$GITHUB_WORKSPACE" status --porcelain)"
scope=$(git -C "$GITHUB_WORKSPACE" diff --name-only HEAD^ HEAD)
test -n "$scope"
while IFS= read -r path; do
    case "$path" in labs/ci-perf-02/*|.github/workflows/ci-perf-02-lab.yml) ;; *) echo "Unexpected scope $path"; exit 91;; esac
done <<< "$scope"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^^^^^^^^^^)" = "$BASE"
free_mib(){ awk '/^MemAvailable:/{printf "%d\n",$2/1024}' /proc/meminfo; }
gate(){
    local min="$1"
    (( $(free_mib) >= min ))
    (( $(df -Pk "$RUNNER_TEMP" | awk 'NR==2{print int($4/1024)}') >= 5120 ))
}
