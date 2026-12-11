#!/usr/bin/env bash
# Host orchestrates only; all Django and dependency code runs in isolated containers.
set -Eeuo pipefail
umask 022
BASE=923addbd876516a6a224545601aa03d350896477
PARENT_LAB="$GITHUB_WORKSPACE/labs/music-fix05c-r2"
STAGE_D="$GITHUB_WORKSPACE/labs/music-fix05d"
STAGE_E="$GITHUB_WORKSPACE/labs/music-fix05e"
LAB="$GITHUB_WORKSPACE/labs/music-fix05e-r1"
OUT="$RUNNER_TEMP/fix05e-r1-evidence"
WORK="$RUNNER_TEMP/fix05e-r1-work"
PY_IMAGE=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
PG_IMAGE=postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
ID="fix05e-r1-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
LABEL="vorneq.lab=$ID"
PG="$ID-pg"
NET="$ID-net"
APP="vorneq-fix05e-r1:$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
MADE_NET=0; MADE_PG=0; TREES=0
test "$GITHUB_REPOSITORY" = 13640226/VORNEQ
test "$GITHUB_REF" = refs/heads/test/music-fix05c-r2-runner
test "$GITHUB_EVENT_NAME" = push
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^)" = "9950e88904d908392973d9e5fc6305bfe1da0a8d"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^)" = "f399bc1923495984e647ecf532358719ed1a5abf"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^^^^^^^^)" = "$BASE"
test -z "$(git -C "$GITHUB_WORKSPACE" diff --name-only HEAD^ HEAD -- labs/music-fix05c-r2 labs/music-fix05d labs/music-fix05e)"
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
        python3 -I -B "$PARENT_LAB/verify_trees.py" post "$WORK/trees" >"$OUT/post-parent-trees.json" 2>"$OUT/post-parent-trees.err" || rc=1
        python3 -I -B "$STAGE_D/derive.py" post "$WORK/trees" >"$OUT/post-fix05d.json" 2>"$OUT/post-fix05d.err" || rc=1
        python3 -I -B "$STAGE_E/derive.py" post "$WORK/trees" "$OUT" >"$OUT/post-fix05e.json" 2>"$OUT/post-fix05e.err" || rc=1
        python3 -I -B "$LAB/derive.py" post "$WORK/trees" "$OUT" >"$OUT/post-fix05e-r1.json" 2>"$OUT/post-fix05e-r1.err" || rc=1
    else
        note "POST_TREE_VERIFICATION_NOT_RUN"
        rc=1
    fi
    note "FIX05E_R1_RUN_END=$rc"
    exit "$rc"
}
trap finish EXIT
printf 'utc,point,available_mib,min_mib\n' >"$OUT/resources.csv"
note "FIX05E_R1_RUN_START $GITHUB_SHA"
{ uname -m; uname -r; nproc; cat /proc/meminfo | grep -E '^MemTotal:|^MemAvailable:'; df -h "$RUNNER_TEMP"; docker version --format '{{.Server.Version}}'; } >"$OUT/runner-environment.txt"
python3 -I -B "$PARENT_LAB/verify_trees.py" prepare "$WORK/trees" >"$OUT/pre-parent-trees.json"
python3 -I -B "$STAGE_D/derive.py" prepare "$WORK/trees" >"$OUT/pre-fix05d.json"
python3 -I -B "$STAGE_E/derive.py" prepare "$WORK/trees" "$OUT" >"$OUT/pre-fix05e.json"
python3 -I -B "$LAB/derive.py" prepare "$WORK/trees" "$OUT" >"$OUT/pre-fix05e-r1.json"
TREES=1
cp -r "$STAGE_D/harness" "$WORK/harness"
cp "$STAGE_E/harness/"* "$WORK/harness/"
cp "$LAB/harness/"* "$WORK/harness/"
cp "$PARENT_LAB/harness/verify_env.py" "$PARENT_LAB/harness/fixture_preflight.py" "$WORK/harness/"
cp -r "$PARENT_LAB/harness/r2tests" "$WORK/harness/r2tests"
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
      --mount "type=bind,source=$WORK/harness,target=/harness,readonly" \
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
for t in fix05e fix05e-r1; do test_phase sqlite "$t" none "" || test_rc=1; done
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
for t in fix05e fix05e-r1; do test_phase pg18 "$t" "$NET" "$DB" || test_rc=1; done
if (( test_rc )); then
    note "HOLD_REGRESSION_OR_TARGETED_TEST_FAILURE"
    exit 1
fi
python3 -I -B "$LAB/verify_results.py" tests "$OUT" >"$OUT/test-gate.json"
note "FIX05E_R1_TEST_GATE_PASS"
prep='python -I -B /harness/verify_env.py && cp -r /src /tmp/app && cd /tmp/app && '
gate BENCH_MIGRATE
app fix05e-r1 "$NET" "$DB" -c "${prep}python manage.py migrate --noinput -v 0" >"$OUT/bench-migrate.log" 2>&1
bench(){
    local t="$1" group="$2" i="$3" mode="$4" temp="$5" op="$6" tag
    if [[ "$mode" == setup || "$mode" == cleanup ]]; then
        tag="$group-$i-$mode"
    else
        tag="$group-$i-$t-$temp-$op-$mode"
    fi
    gate "BENCH_$tag"
    app "$t" "$NET" "$DB" -c "${prep}python /harness/bench.py $t $group $i $mode $temp $op" >"$OUT/bench-$tag.log" 2>&1
}
# Profiled samples are never included in latency distributions.
bench fix05e chain 0 setup none none
for t in fix05e fix05e-r1; do bench "$t" chain 0 profile cold chain; done
bench fix05e chain 0 cleanup none none
note "FIX05E_R1_PROFILES_COMPLETE"
for i in $(seq 1 60); do
    (( $(df -Pk "$RUNNER_TEMP" | awk 'NR==2{print int($4/1024)}') >= 5120 )) || { note "HOLD_DISK_CAPACITY"; exit 1; }
    if (( i%2 )); then order=(fix05e fix05e-r1); else order=(fix05e-r1 fix05e); fi
    bench fix05e isolated "$i" setup none none
    for op in read export download; do
        for temp in cold warm; do
            for t in "${order[@]}"; do bench "$t" isolated "$i" sample "$temp" "$op"; done
        done
    done
    bench fix05e isolated "$i" cleanup none none
    bench fix05e chain "$i" setup none none
    for temp in cold warm; do
        for t in "${order[@]}"; do bench "$t" chain "$i" sample "$temp" chain; done
    done
    bench fix05e chain "$i" cleanup none none
    # Vacuum only the disposable isolated benchmark database; no live service.
    if (( i%5 == 0 )); then docker exec "$PG" psql -X -v ON_ERROR_STOP=1 -U vorneq -d vorneq -c 'VACUUM (ANALYZE)' >"$OUT/vacuum-$i.log" 2>&1; fi
    note "PAIRED_100K_COLD_WARM_$i COMPLETE"
done
python3 -I -B "$LAB/summarize.py" "$OUT" >"$OUT/benchmark-summary.json"
note "FIX05E_R1_BENCHMARK_COMPLETE"
