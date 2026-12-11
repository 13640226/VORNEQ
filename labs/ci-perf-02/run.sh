#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
MODE="$1"; SLOT="$2"; PLAN="${CI_PERF_PLAN:-full}"
case "$MODE" in
 regression) case "$SLOT" in sqlite-fix05e|sqlite-fix05e-r1|pg18-fix05e|pg18-fix05e-r1) ;; *) exit 91;; esac;;
 parallel) [[ "$SLOT" =~ ^[1-8]$ ]];;
 high|fast) test "$SLOT" = 0;;
 *) exit 91;;
esac
test "$PLAN" = full
OUT="$RUNNER_TEMP/ci-perf-evidence"; WORK="$RUNNER_TEMP/ci-perf-work"
BUNDLE="$RUNNER_TEMP/ci-perf-deps"
test ! -e "$OUT"; test ! -e "$WORK"
mkdir -p "$OUT" "$WORK"; chmod 0777 "$OUT"
START_NS=$(date +%s%N); BENCH_START=0; BENCH_END=0
ID="ci-perf02-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$MODE-$SLOT"
LABEL="vorneq.lab=$ID"; PG="$ID-pg"; NET="$ID-net"
MADE_NET=0; MADE_PG=0; TREES=0; APP_ID=""
python3 -I -B "$LAB/resource_policy.py" "$MODE" "$(nproc)" "$(free_mib)" >"$OUT/resource-policy.json"
policy=$(python3 -I -B -c 'import json,sys; p=json.load(open(sys.argv[1])); print(p["profile"],p["app_mib"],p["app_cpu"],p["pg_mib"],p["pg_cpu"],p["min_free_mib"],p["min_host_cores"])' "$OUT/resource-policy.json")
read -r PROFILE APP_MIB CPU PG_MIB PG_CPU MIN_FREE MIN_CORES <<< "$policy"
MEM="$APP_MIB"m; PG_MEM="$PG_MIB"m
MEM_BYTES=$(( APP_MIB*1048576 )); PG_BYTES=$(( PG_MIB*1048576 )); PG_NANO=$(( PG_CPU*1000000000 ))
PARENT_LAB="$GITHUB_WORKSPACE/labs/music-fix05c-r2"
STAGE_D="$GITHUB_WORKSPACE/labs/music-fix05d"
STAGE_E="$GITHUB_WORKSPACE/labs/music-fix05e"
note(){ printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$OUT/status.log"; }
finish(){
    local rc=$? cleanup=0 end
    trap - EXIT; set +e
    if (( MADE_PG )); then docker rm -f -v "$PG" >"$OUT/pg-cleanup.log" 2>&1 || cleanup=1; fi
    if (( MADE_NET )); then docker network rm "$NET" >"$OUT/network-cleanup.log" 2>&1 || cleanup=1; fi
    left=$(docker ps -a --filter "label=$LABEL" --format '{{.Names}}') || cleanup=1
    netleft=$(docker network ls --filter "label=$LABEL" --format '{{.Name}}') || cleanup=1
    [[ -z "$left$netleft" ]] || cleanup=1
    note "CLEANUP containers=[$left] networks=[$netleft]"
    note "CLEANUP_VERIFICATION_EXIT=$cleanup"
    if (( cleanup )); then rc=1; fi
    if (( TREES )); then
        python3 -I -B "$PARENT_LAB/verify_trees.py" post "$WORK/trees" >"$OUT/post-parent-trees.json" 2>"$OUT/post-parent-trees.err" || rc=1
        python3 -I -B "$STAGE_D/derive.py" post "$WORK/trees" >"$OUT/post-fix05d.json" 2>"$OUT/post-fix05d.err" || rc=1
        python3 -I -B "$STAGE_E/derive.py" post "$WORK/trees" "$OUT" >"$OUT/post-fix05e.json" 2>"$OUT/post-fix05e.err" || rc=1
        python3 -I -B "$OLD/derive.py" post "$WORK/trees" "$OUT" >"$OUT/post-fix05e-r1.json" 2>"$OUT/post-fix05e-r1.err" || rc=1
    else rc=1
    fi
    end=$(date +%s%N)
    python3 -I -B - "$OUT/job.json" "$MODE" "$SLOT" "$PLAN" "$PROFILE" "$rc" "$START_NS" "$end" "$BENCH_START" "$BENCH_END" "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$BUNDLE_SHA" "$APP_ID" <<'PY'
import json,sys
from pathlib import Path
path,mode,slot,plan,profile,rc,start,end,bstart,bend,commit,run,attempt,bundle,image=sys.argv[1:]
Path(path).write_text(json.dumps(dict(mode=mode,slot=slot,plan=plan,profile=profile,exit=int(rc),
 start_ns=int(start),end_ns=int(end),bench_start_ns=int(bstart),bench_end_ns=int(bend),
 commit=commit,run_id=run,attempt=attempt,bundle_sha=bundle,image_id=image),sort_keys=True)+"\n")
PY
    if (( $? )); then rc=1; fi
    note "CI_PERF_RUN_END=$rc"
    exit "$rc"
}
trap finish EXIT
gate "$MIN_FREE"
test "$(nproc)" -ge "$MIN_CORES"
{ uname -m; nproc; grep -m1 '^model name' /proc/cpuinfo; grep '^MemTotal:' /proc/meminfo; } >"$OUT/runner-environment.txt"
python3 -I -B "$LAB/cache_admission.py" worker "$BUNDLE" "$BUNDLE_SHA" >"$OUT/bundle-verification.json"
python3 -I -B "$PARENT_LAB/verify_trees.py" prepare "$WORK/trees" >"$OUT/pre-parent-trees.json"
python3 -I -B "$STAGE_D/derive.py" prepare "$WORK/trees" >"$OUT/pre-fix05d.json"
python3 -I -B "$STAGE_E/derive.py" prepare "$WORK/trees" "$OUT" >"$OUT/pre-fix05e.json"
python3 -I -B "$OLD/derive.py" prepare "$WORK/trees" "$OUT" >"$OUT/pre-fix05e-r1.json"
TREES=1
for t in fix05e fix05e-r1; do
    (cd "$WORK/trees/$t" && sha256sum -c "$BUNDLE/LOCKS.sha256") >>"$OUT/locks-verified.log"
done
cp -r "$STAGE_D/harness" "$WORK/harness"
cp "$STAGE_E/harness/"* "$WORK/harness/"
cp "$OLD/harness/"* "$WORK/harness/"
cp "$PARENT_LAB/harness/fixture_preflight.py" "$WORK/harness/"
cp -r "$PARENT_LAB/harness/r2tests" "$WORK/harness/r2tests"
cp "$LAB/verify_env.py" "$LAB/calibrate.py" "$WORK/harness/"
cp "$GITHUB_WORKSPACE/labs/ci-perf-01/bench.py" "$GITHUB_WORKSPACE/labs/ci-perf-01/fast_e_run.sh" "$WORK/harness/"
note "EXACT_TREES_VERIFIED"
# Build from the approved, independently hash-bound historical dependency bundle.
docker pull "$PY_IMAGE" >"$OUT/python-pull.log"
mkdir "$WORK/image"
cp "$BUNDLE/venv.tar.gz" "$WORK/image/"
cat >"$WORK/image/Dockerfile" <<'DOCKER'
FROM python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
ADD venv.tar.gz /opt/
ENV PATH="/opt/venv/bin:$PATH"
RUN /opt/venv/bin/python -m pip check
DOCKER
APP="vorneq-ci-perf02:$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$MODE-$SLOT"
docker build --network=none --pull=false --no-cache -t "$APP" "$WORK/image" >"$OUT/image-build.log" 2>&1
APP_ID=$(docker image inspect "$APP" --format '{{.Id}}')
docker image inspect "$APP_ID" --format '{{.Id}}|{{.Architecture}}|{{json .RootFS.Layers}}' >"$OUT/app-image.txt"
docker run --rm --pull never --network none --read-only --user 1001:1001 \
 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 512m --memory-swap 512m --cpus 1 \
 --entrypoint /opt/venv/bin/python "$APP_ID" -I -m pip freeze --all >"$OUT/packages.txt"
cmp "$BUNDLE/packages.txt" "$OUT/packages.txt"
note "IMMUTABLE_IMAGE_VERIFIED"
APP_ROOT=/src

app(){
    local tree="$1" network="$2" db="$3"; shift 3
    docker run --rm --pull never --network "$network" --read-only \
      --tmpfs /tmp:rw,nosuid,nodev,size=128m,mode=1777 \
      --user 1001:1001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
      --memory "$MEM" --memory-swap "$MEM" --cpus "$CPU" --label "$LABEL" \
      -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e VORNEQ_ENV=development \
      -e DJANGO_SETTINGS_MODULE=config.settings -e DJANGO_SECRET_KEY=synthetic-ci-perf-lab-only \
      -e DJANGO_DEBUG=1 -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,testserver \
      -e DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost,http://127.0.0.1 \
      -e VORNEQ_AI_LEDGER_DATABASE_URL= -e "DATABASE_URL=$db" -e "TREE=$tree" \
      -e "CI_PERF_PROFILE=$PROFILE" -e "CI_PERF_APP_ROOT=$APP_ROOT" \
      -e "DB_LABEL=$(if [[ "$network" == none ]]; then echo sqlite; else echo pg18; fi)" \
      --mount "type=bind,source=$WORK/trees/$tree,target=/src,readonly" \
      --mount "type=bind,source=$WORK/harness,target=/harness,readonly" \
      --mount "type=bind,source=$OUT,target=/out" \
      --entrypoint sh "$APP_ID" "$@"
}
start_pg(){
    gate "$MIN_FREE"
    docker pull "$PG_IMAGE" >"$OUT/pg-pull.log"
    docker network create --internal --label "$LABEL" "$NET" >"$OUT/network.log"; MADE_NET=1
    test "$(docker network inspect -f '{{.Internal}}' "$NET")" = true
    POSTGRES_PASSWORD=$(python3 -c 'import secrets;print(secrets.token_hex(24))')
    export POSTGRES_PASSWORD
    docker run -d --pull never --name "$PG" --network "$NET" --network-alias postgres --label "$LABEL" \
       --memory "$PG_MEM" --memory-swap "$PG_MEM" --cpus "$PG_CPU" --pids-limit 256 --security-opt no-new-privileges \
       -e POSTGRES_USER=vorneq -e POSTGRES_PASSWORD -e POSTGRES_DB=vorneq \
       "$PG_IMAGE" -c fsync=on -c synchronous_commit=on >"$OUT/pg-start.log"
    MADE_PG=1
    for i in $(seq 1 60); do
        if docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$OUT/pg-ready.log" 2>&1; then break; fi
        sleep 1
    done
    docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$OUT/pg-ready.log"
    docker inspect --format '{{.State.Running}}|{{len .NetworkSettings.Networks}}|{{json .HostConfig.PortBindings}}|{{.HostConfig.Memory}}|{{.HostConfig.MemorySwap}}|{{.HostConfig.NanoCpus}}' "$PG" >"$OUT/pg-isolation.txt"
    grep -Eq "^true\\|1\\|(null|\\{\\})\\|$PG_BYTES\\|$PG_BYTES\\|$PG_NANO$" "$OUT/pg-isolation.txt"
    docker exec "$PG" psql -X -v ON_ERROR_STOP=1 -U vorneq -d vorneq -tAc "SELECT system_identifier FROM pg_control_system()" >"$OUT/pg-id.txt"
    grep -Eq '^[0-9]+$' "$OUT/pg-id.txt"
    DB="postgresql://vorneq:$POSTGRES_PASSWORD@postgres:5432/vorneq"
}
if [[ "$MODE" == regression || "$MODE" == fast ]]; then
    if [[ "$MODE" == fast ]]; then
        d=sqlite; t=fix05e-r1; entry=/harness/fast_e_run.sh
    else
        d="${SLOT%%-*}"; t="${SLOT#*-}"; entry=/harness/e_run.sh
    fi
    net=none; db=""
    if [[ "$d" == pg18 ]]; then start_pg; net="$NET"; db="$DB"; fi
    rc=0
    app "$t" "$net" "$db" "$entry" >"$OUT/$d-$t-runner.log" 2>&1 || rc=$?
    printf 'backend,tree,exit\n%s,%s,%s\n' "$d" "$t" "$rc" >"$OUT/test-status.csv"
    test "$rc" = 0
    note "TEST_PHASE $d $t exit=$rc"
    exit 0
fi
if [[ "$MODE" == parallel ]]; then
    test "$PROFILE" = low
    app fix05e-r1 none "" -c 'python -I -B /harness/verify_env.py && python -I -B /harness/calibrate.py' >"$OUT/cpu-calibration.log" 2>&1
    note "CPU_CALIBRATION_COMPLETE"
fi
start_pg
prep='python -I -B /harness/verify_env.py && cd /src && '
app fix05e-r1 "$NET" "$DB" -c "${prep}python manage.py migrate --noinput -v 0" >"$OUT/bench-migrate.log" 2>&1
bench(){
    local t="$1" group="$2" i="$3" mode="$4" temp="$5" op="$6" tag
    if [[ "$mode" == setup || "$mode" == cleanup ]]; then tag="$group-$i-$mode"
    else tag="$group-$i-$t-$temp-$op-$mode"; fi
    gate "$MIN_FREE"
    note "BENCH_START $tag"
    app "$t" "$NET" "$DB" -c "${prep}python /harness/bench.py $t $group $i $mode $temp $op" >"$OUT/bench-$tag.log" 2>&1
    note "BENCH_DONE $tag"
}
ids=$(python3 -I -B "$GITHUB_WORKSPACE/labs/ci-perf-01/plan.py" "$PLAN" "$MODE" "$SLOT")
BENCH_START=$(date +%s%N)
if [[ "$MODE" == parallel && "$SLOT" == 1 ]]; then
    bench fix05e chain 0 setup none none
    for t in fix05e fix05e-r1; do bench "$t" chain 0 profile cold chain; done
    bench fix05e chain 0 cleanup none none
    note "PROFILES_COMPLETE"
fi
for i in $ids; do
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
    if (( i%5 == 0 )); then docker exec "$PG" psql -X -v ON_ERROR_STOP=1 -U vorneq -d vorneq -c 'VACUUM (ANALYZE)' >"$OUT/vacuum-$i.log" 2>&1; fi
    note "PAIRED_100K_GROUP_$i COMPLETE"
done
BENCH_END=$(date +%s%N)
note "BENCHMARK_COMPLETE"
