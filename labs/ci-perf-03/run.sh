#!/usr/bin/env bash
set -Eeuo pipefail
umask 022
LAB="$GITHUB_WORKSPACE/labs/ci-perf-03"
BASE=923addbd876516a6a224545601aa03d350896477
PARENT=e671e068d5b094586f56d2dfdb6d4b74b3a09fd6
PY_IMAGE=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
test "$GITHUB_REPOSITORY" = 13640226/VORNEQ
test "$GITHUB_REF" = refs/heads/test/ci-perf-03
test "$GITHUB_EVENT_NAME" = push
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^)" = "$PARENT"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git -C "$GITHUB_WORKSPACE" status --porcelain)"
git -C "$GITHUB_WORKSPACE" merge-base --is-ancestor "$BASE" HEAD
scope=$(git -C "$GITHUB_WORKSPACE" diff --name-only HEAD^ HEAD)
test -n "$scope"
while IFS= read -r path; do
 case "$path" in labs/ci-perf-03/*|.github/workflows/ci-perf-03-lab.yml) ;; *) exit 91;; esac
done <<< "$scope"
gate(){
    test "$(nproc)" -ge 2
    test "$(awk '/^MemAvailable:/{printf "%d\n",$2/1024}' /proc/meminfo)" -ge 1800
    test "$(df -Pk "$RUNNER_TEMP" | awk 'NR==2{print int($4/1024)}')" -ge 2048
}
mode="$1"
if [[ "$mode" == guard ]]; then exit 0; fi
slot="$2"; [[ "$slot" =~ ^[1-8]$ ]]
root="$RUNNER_TEMP/perf03"
mkdir -p "$root"
gate
model=$(grep -m1 '^model name' /proc/cpuinfo)
if [[ "$mode" == cal ]]; then
    start=$(date +%s%N)
    docker pull "$PY_IMAGE" >"$root/pull.log"
    image=$(docker image inspect "$PY_IMAGE" --format '{{.Id}}')
    printf '%s\n' "$image" >"$root/image-id"
    prep=$(python3 -c 'import sys;print((int(sys.argv[2])-int(sys.argv[1]))/1e9)' "$start" "$(date +%s%N)")
else
    image=$(cat "$root/image-id")
    test "$(docker image inspect "$PY_IMAGE" --format '{{.Id}}')" = "$image"
fi
[[ "$image" =~ ^sha256:[0-9a-f]{64}$ ]]
sandbox(){
    docker run --rm --pull never --network none --read-only \
      --tmpfs /tmp:rw,nosuid,nodev,size=64m,mode=1777 \
      --user 1001:1001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
      --memory 512m --memory-swap 512m --cpus 0.5 \
      --label "vorneq.lab=perf03-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$slot" \
      -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
      --mount "type=bind,source=$LAB,target=/lab,readonly" \
      --entrypoint python "$image" -I -B /lab/lab.py "$@"
}
clean(){
    test -z "$(docker ps -a --filter "label=vorneq.lab=perf03-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$slot" --format '{{.ID}}')"
}
freeze(){ python3 -I -B "$GITHUB_WORKSPACE/labs/music-fix05c-r2/final_manifest.py" "$1"; }
if [[ "$mode" == cal ]]; then
    mkdir "$root/cal-out"
    sandbox calibrate >"$root/cal-raw.json"
    clean
    python3 -I -B "$LAB/control.py" cal "$slot" "$root/cal-raw.json" "$root/cal-out/calibration.json" "$image" "$model" "$prep"
    cp "$root/pull.log" "$root/cal-out/"
    freeze "$root/cal-out"
elif [[ "$mode" == static || "$mode" == adaptive ]]; then
    if [[ "$mode" == static ]]; then previous_phase=cal; else previous_phase=static; fi
    receipt="$root/$previous_phase-barrier.json"
    python3 -I -B "$LAB/control.py" verify-barrier "$previous_phase" "$receipt" "$slot"
    if [[ "$mode" == static ]]; then
        python3 -I -B "$LAB/control.py" schedule "$root/cal-input" "$root/schedule.json"
    fi
    mkdir "$root/$mode-out"
    groups=$(python3 -I -B "$LAB/control.py" groups "$root/schedule.json" "$mode" "$slot")
    read -r -a ids <<< "$groups"
    sandbox execute "$mode" "$slot" "${ids[@]}" >"$root/$mode-raw.json"
    clean
    python3 -I -B "$LAB/control.py" arm "$slot" "$mode" "$root/$mode-raw.json" "$root/cal-out/calibration.json" "$root/schedule.json" "$root/$mode-out/result.json" "$image" "$model"
    cp "$root/schedule.json" "$root/$mode-out/"
    cp "$receipt" "$root/$mode-out/barrier.json"
    freeze "$root/$mode-out"
else exit 91; fi
