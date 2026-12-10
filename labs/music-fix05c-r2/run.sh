#!/usr/bin/env bash
# Host orchestrates only; all Django and dependency code runs in isolated containers.
set -Eeuo pipefail
umask 022
BASE=923addbd876516a6a224545601aa03d350896477
LAB="$GITHUB_WORKSPACE/labs/music-fix05c-r2"
OUT="$RUNNER_TEMP/fix05c-evidence"
WORK="$RUNNER_TEMP/fix05c-work"
PY_IMAGE=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
PG_IMAGE=postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
ID="r2-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
LABEL="vorneq.lab=$ID"
PG="$ID-pg"
NET="$ID-net"
APP="vorneq-fix05c-r2:$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
MADE_NET=0; MADE_PG=0; TREES=0
test "$GITHUB_REPOSITORY" = 13640226/VORNEQ
test "$GITHUB_REF" = refs/heads/test/music-fix05c-r2-runner
test "$GITHUB_EVENT_NAME" = push
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^)" = "b2a214d1d8c3ee9c6085a85c7ce3daf27f9fd9a2"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^)" = "159175b803bc4c0dfeddaf108ab9a1232adbc9f0"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^^)" = "de268d089629aef302a0503efc9fd123f2f574e6"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^^^)" = "$BASE"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git -C "$GITHUB_WORKSPACE" status --porcelain)"
mkdir -p "$OUT"
test ! -e "$WORK"
mkdir -p "$WORK"
chmod 0777 "$OUT"
note(){ printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$OUT/status.log"; }
free_mib(){ awk '/^MemAvailable:/{printf "%d\n",$2/1024}' /proc/meminfo; }
gate(){
    local what="$1" min="${2:-960}" free
    free=$(free_mib)
    printf '%s,%s,%s,%s\n' "$(date -u +%FT%TZ)" "$what" "$free" "$min" >>"$OUT/resources.csv"
    note "GATE $what free_mib=$free min_mib=$min"
    (( free >= min ))
}
finish(){
    local rc=$?
    trap - EXIT
    set +e
    local cleanup_rc=0
    if (( MADE_PG )); then docker rm -f -v "$PG" >"$OUT/pg-cleanup.log" 2>&1 || cleanup_rc=1; fi
    if (( MADE_NET )); then docker network rm "$NET" >"$OUT/network-cleanup.log" 2>&1 || cleanup_rc=1; fi
    local left netleft
    left=$(docker ps -a --filter "label=$LABEL" --format '{{.Names}}') || cleanup_rc=1
    netleft=$(docker network ls --filter "label=$LABEL" --format '{{.Name}}') || cleanup_rc=1
    if [[ -n "$left$netleft" ]]; then cleanup_rc=1; fi
    note "CLEANUP containers=[$left] networks=[$netleft]"
    note "CLEANUP_VERIFICATION_EXIT=$cleanup_rc"
    if (( cleanup_rc )); then rc=1; fi
    if (( TREES )); then
        python3 -I -B "$LAB/verify_trees.py" post "$WORK/trees" >"$OUT/post-trees.json" 2>"$OUT/post-trees.err" || rc=1
    else
        note "POST_TREE_VERIFICATION_NOT_RUN"
        rc=1
    fi
    note "R2_RUN_END=$rc"
    exit "$rc"
}
trap finish EXIT
printf 'utc,point,available_mib,min_mib\n' >"$OUT/resources.csv"
note "R2_RETRY05_RUN_START $GITHUB_SHA"
python3 -I -B "$LAB/test_gate.py" >"$OUT/harness-gate-tests.log" 2>&1
note "HARNESS_GATE_SELFTEST_PASS"
python3 -I -B "$LAB/test_differential_gate.py" >"$OUT/differential-gate-selftests.log" 2>&1
note "DIFFERENTIAL_GATE_SELFTEST_PASS"
{ uname -m; uname -r; nproc; cat /proc/meminfo | grep -E '^MemTotal:|^MemAvailable:'; df -h "$RUNNER_TEMP"; docker version --format '{{.Server.Version}}'; } >"$OUT/runner-environment.txt"
python3 -I -B "$LAB/verify_trees.py" prepare "$WORK/trees" >"$OUT/pre-trees.json"
TREES=1
note "EXACT_TREES_VERIFIED"
for i in $(seq 1 12); do
    gate "STABLE_$i" 1200 || { note "HOLD_RESOURCE_STABILITY"; exit 1; }
    if (( i < 12 )); then sleep 10; fi
done
(( $(df -Pk "$RUNNER_TEMP" | awk 'NR==2{print int($4/1024)}') >= 5120 ))
note "RESOURCE_QUALIFICATION_PASS"
gate PULL_IMAGES
docker pull "$PY_IMAGE" >"$OUT/python-pull.log"
docker pull "$PG_IMAGE" >"$OUT/postgres-pull.log"
mkdir -p "$WORK/build/wheels"
chmod 0777 "$WORK/build/wheels"
cp "$WORK/trees/fix05c"/requirements-{ci,file-intake,worker}.lock "$WORK/build/"
gate LOCKED_DOWNLOAD
docker run --rm --pull never --network bridge --read-only --tmpfs /tmp:rw,nosuid,nodev,size=128m,mode=1777 \
    --user 1001:1001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 512m --memory-swap 512m --cpus 1 \
    --label "$LABEL" -e HOME=/tmp \
    --mount "type=bind,source=$WORK/build,target=/locks,readonly" \
    --mount "type=bind,source=$WORK/build/wheels,target=/w" \
    "$PY_IMAGE" python -m pip download --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes \
    -r /locks/requirements-ci.lock -r /locks/requirements-file-intake.lock -r /locks/requirements-worker.lock -d /w \
    >"$OUT/wheel-download.log" 2>&1
cat >"$WORK/build/Dockerfile" <<'DOCKER'
FROM python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
COPY requirements-ci.lock requirements-file-intake.lock requirements-worker.lock /locks/
COPY wheels /wheels/
RUN python -m pip install --disable-pip-version-check --no-index --find-links=/wheels --only-binary=:all: --require-hashes -r /locks/requirements-ci.lock -r /locks/requirements-file-intake.lock -r /locks/requirements-worker.lock && python -m pip check && git --version
DOCKER
gate OFFLINE_BUILD
docker build --network=none --pull=false --no-cache -t "$APP" "$WORK/build" >"$OUT/image-build.log" 2>&1
docker image inspect "$APP" --format '{{.Id}}|{{.Architecture}}|{{json .RootFS.Layers}}' >"$OUT/app-image.txt"
docker image inspect "$PG_IMAGE" --format '{{.Id}}|{{.Architecture}}|{{json .RepoDigests}}' >"$OUT/pg-image.txt"
note "HOSTED_IMAGE_REBUILT_NOT_HISTORICAL_IMAGE_ID"
app(){
    local tree="$1" network="$2" db="$3"; shift 3
    docker run --rm --pull never --network "$network" --read-only \
      --tmpfs /tmp:rw,nosuid,nodev,size=128m,mode=1777 \
      --user 1001:1001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
      --memory 512m --memory-swap 512m --cpus 0.5 --label "$LABEL" \
      -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e VORNEQ_ENV=development \
      -e DJANGO_SETTINGS_MODULE=config.settings -e DJANGO_SECRET_KEY=synthetic-r2-hosted-lab-only \
      -e DJANGO_DEBUG=1 -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,testserver \
      -e DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost,http://127.0.0.1 \
      -e VORNEQ_AI_LEDGER_DATABASE_URL= -e "DATABASE_URL=$db" -e "TREE=$tree" \
      -e "DB_LABEL=$(if [[ "$network" == none ]]; then echo sqlite; else echo pg18; fi)" \
      --mount "type=bind,source=$WORK/trees/$tree,target=/src,readonly" \
      --mount "type=bind,source=$LAB/harness,target=/harness,readonly" \
      --mount "type=bind,source=$OUT,target=/out" \
      --entrypoint sh "$APP" "$@"
}
test_phase(){
    local db_label="$1" tree="$2" network="$3" db="$4" rc=0
    gate "${db_label}_${tree}" || { note "HOLD_RESOURCE_BEFORE_TEST"; exit 1; }
    app "$tree" "$network" "$db" /harness/e_run.sh >"$OUT/${db_label}-${tree}-runner.log" 2>&1 || rc=$?
    note "TEST_PHASE $db_label $tree exit=$rc"
    printf '%s,%s,%s\n' "$db_label" "$tree" "$rc" >>"$OUT/test-status.csv"
    return "$rc"
}
printf 'backend,tree,exit\n' >"$OUT/test-status.csv"
test_rc=0
for t in fix05b fix05c; do test_phase sqlite "$t" none "" || test_rc=1; done
gate PG_CONCURRENT_CAPACITY 1280
docker network create --internal --label "$LABEL" "$NET" >"$OUT/network.log"
MADE_NET=1
test "$(docker network inspect -f '{{.Internal}}' "$NET")" = true
POSTGRES_PASSWORD=$(python3 -c 'import secrets;print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
docker run -d --pull never --name "$PG" --network "$NET" --network-alias postgres --label "$LABEL" \
    --memory 512m --memory-swap 512m --cpus 1 --pids-limit 256 --security-opt no-new-privileges \
    -e POSTGRES_USER=vorneq -e POSTGRES_PASSWORD -e POSTGRES_DB=vorneq \
    "$PG_IMAGE" -c fsync=on -c synchronous_commit=on >"$OUT/pg-start.log"
MADE_PG=1
for i in $(seq 1 60); do
    if docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$OUT/pg-ready.log" 2>&1; then break; fi
    sleep 1
done
docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$OUT/pg-ready.log"
docker inspect --format '{{.State.Running}}|{{len .NetworkSettings.Networks}}|{{json .HostConfig.PortBindings}}|{{.HostConfig.Memory}}|{{.HostConfig.MemorySwap}}|{{.HostConfig.NanoCpus}}' "$PG" >"$OUT/pg-isolation.txt"
grep -Eq '^true\|1\|(null|\{\})\|536870912\|536870912\|1000000000$' "$OUT/pg-isolation.txt"
DB="postgresql://vorneq:$POSTGRES_PASSWORD@postgres:5432/vorneq"
for t in fix05b fix05c; do test_phase pg18 "$t" "$NET" "$DB" || test_rc=1; done
# No benchmark after unknown test failures. Known parent-only negative-contract
# errors can support diagnostics, never an overall PASS.
if ! python3 -I -B "$LAB/check_test_gate.py" "$OUT" >"$OUT/benchmark-gate.json"; then
    note "HOLD_TEST_OR_PREPARATION_EVIDENCE_INCOMPLETE_BENCHMARK_NOT_RUN"
    exit 1
fi
if ! python3 -I -B "$LAB/differential_gate.py" tests "$OUT" >"$OUT/differential-test-gate.json"; then
    note "HOLD_DIFFERENTIAL_EVIDENCE_BENCHMARK_NOT_RUN"
    exit 1
fi
if (( test_rc )); then
    note "PARENT_NEGATIVE_CONTRACT_HOLD_DIAGNOSTIC_BENCHMARK_ONLY"
else
    note "TEST_PHASES_PASS"
fi
prep='python -I -B /harness/verify_env.py && cp -r /src /tmp/app && cd /tmp/app && '
gate BENCH_MIGRATE
app fix05c "$NET" "$DB" -c "${prep}python manage.py migrate --noinput -v 0" >"$OUT/bench-migrate.log" 2>&1
bench(){
    local t="$1" mode="$2" label="$3" n="${4:-0}"
    gate "BENCH_$label"
    app "$t" "$NET" "$DB" -c "${prep}python /harness/g_bench.py $t $mode $n" >"$OUT/bench-$label.log" 2>&1
}
for t in fix05b fix05c; do bench "$t" setup "$t-setup"; done
for i in 1 2; do
    if (( i%2 )); then order=(fix05b fix05c); else order=(fix05c fix05b); fi
    for t in "${order[@]}"; do bench "$t" cold "pilot-cold-$t-$i"; done
done
for t in fix05b fix05c; do bench "$t" warm "pilot-warm-$t" 3; done
note "PILOT_COMPLETE"
if gate FULL_BENCH_RESOURCE 1200; then
    for i in $(seq 1 10); do
        if (( i%2 )); then order=(fix05b fix05c); else order=(fix05c fix05b); fi
        for t in "${order[@]}"; do bench "$t" cold "full-cold-$t-$i"; done
    done
    for t in fix05b fix05c; do bench "$t" warm "full-warm-$t" 10; done
    note "FULL_SAMPLE_SET_COMPLETE"
else
    note "HOLD_FULL_BENCH_RESOURCE"
    test_rc=1
fi
for t in fix05b fix05c; do bench "$t" profile "$t-profile"; done
python3 -I -B "$LAB/summarize.py" "$OUT" >"$OUT/benchmark-summary.json"
note "BENCHMARK_COMPLETE_NO_HISTORICAL_PERFORMANCE_PASS"
exit "$test_rc"
