#!/usr/bin/env bash
set -Eeuo pipefail
umask 022
LAB="$GITHUB_WORKSPACE/labs/ci-perf-04"
BASE=923addbd876516a6a224545601aa03d350896477
PARENT=5b9ff35b5ec5df46080152655201988a3edb3cd8
PY_IMAGE=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
PG_IMAGE=postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
test "$GITHUB_REPOSITORY" = 13640226/VORNEQ
test "$GITHUB_REF" = refs/heads/test/ci-perf-04
test "$GITHUB_EVENT_NAME" = push
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD^)" = "$PARENT"
test "$(git -C "$GITHUB_WORKSPACE" rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git -C "$GITHUB_WORKSPACE" status --porcelain)"
git -C "$GITHUB_WORKSPACE" merge-base --is-ancestor "$BASE" HEAD
scope=$(git -C "$GITHUB_WORKSPACE" diff --name-only HEAD^ HEAD)
test -n "$scope"
while IFS= read -r path; do
 case "$path" in labs/ci-perf-04/*|.github/workflows/ci-perf-04-lab.yml) ;; *) exit 91;; esac
done <<< "$scope"
mode="$1"
if [[ "$mode" == guard ]]; then exit 0; fi
slot="$2"; [[ "$slot" =~ ^[1-8]$ ]]
test "$mode" = static || test "$mode" = adaptive
root="$RUNNER_TEMP/perf04";out="$root/$mode-out"
bundle="$RUNNER_TEMP/perf04-deps"
mkdir -p "$root";test ! -e "$out";mkdir "$out"
gate(){
    test "$(nproc)" -ge 4
    test "$(awk '/^MemAvailable:/{printf "%d\n",$2/1024}' /proc/meminfo)" -ge 4096
    test "$(df -Pk "$RUNNER_TEMP" | awk 'NR==2{print int($4/1024)}')" -ge 5120
}
gate
model=$(grep -m1 '^model name' /proc/cpuinfo)
id="perf04-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$slot-$mode"
label="vorneq.lab=$id";PG="$id-pg";NET="$id-net";pgmade=0;netmade=0
cleanup(){
    local rc=$? bad=0
    trap - EXIT;set +e
    if (( pgmade )); then docker rm -fv "$PG" >"$out/pg-cleanup.log" 2>&1 || bad=1; fi
    if (( netmade )); then docker network rm "$NET" >"$out/network-cleanup.log" 2>&1 || bad=1; fi
    left=$(docker ps -a --filter "label=$label" --format '{{.Names}}') || bad=1
    nleft=$(docker network ls --filter "label=$label" --format '{{.Name}}') || bad=1
    if [[ -z "$left$nleft" ]] && (( bad==0 )); then
        printf '%s\n' NO_LAB_CONTAINERS_OR_NETWORKS >"$out/cleanup.log"
    else printf '%s\n' "CLEANUP_HOLD $left $nleft" >"$out/cleanup.log";rc=1;fi
    exit "$rc"
}
trap cleanup EXIT
if [[ "$mode" == static ]]; then
    test ! -e "$root/source";mkdir "$root/source"
    python3 -I -B "$LAB/source.py" materialize "$GITHUB_WORKSPACE" "$root/source" >"$out/source-materialized.json"
    python3 -I -B "$LAB/host.py" bundle "$bundle" "$GITHUB_WORKSPACE" >"$out/bundle.json"
    begin=$(date +%s%N)
    docker pull "$PY_IMAGE" >"$out/python-pull.log"
    mkdir "$root/image";cp "$bundle/venv.tar.gz" "$root/image/"
    cat >"$root/image/Dockerfile" <<'DOCKER'
FROM python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
ADD venv.tar.gz /opt/
ENV PATH="/opt/venv/bin:$PATH"
RUN /opt/venv/bin/python -m pip check
DOCKER
    app="vorneq-perf04:$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$slot"
    docker build --network=none --pull=false --no-cache -t "$app" "$root/image" >"$out/image-build.log" 2>&1
    image=$(docker image inspect "$app" --format '{{.Id}}')
    printf '%s\n' "$image" >"$root/image-id"
    docker run --rm --pull never --network none --read-only --user 1001:1001 \
      --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 512m --memory-swap 512m --cpus 1 \
      --entrypoint /opt/venv/bin/python "$image" -I -m pip freeze --all >"$out/packages.txt"
    cmp "$bundle/packages.txt" "$out/packages.txt"
    python3 -c 'import sys;print((int(sys.argv[2])-int(sys.argv[1]))/1e9)' "$begin" "$(date +%s%N)" >"$out/image-preparation-s.txt"
    docker run --rm --pull never --network none --read-only \
      --tmpfs /tmp:rw,nosuid,nodev,size=64m,mode=1777 --user 1001:1001 \
      --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
      --memory 512m --memory-swap 512m --cpus 0.5 --label "$label" \
      -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
      --mount "type=bind,source=$GITHUB_WORKSPACE/labs/ci-perf-03,target=/cal,readonly" \
      --entrypoint python "$image" -I -B /cal/lab.py calibrate >"$root/cal-raw.json"
    python3 -I -B "$LAB/host.py" cal "$slot" "$root/cal-raw.json" "$out/calibration.json" "$model"
    groups=$(python3 -I -B "$LAB/host.py" static-groups "$slot")
else
    image=$(cat "$root/image-id")
    test "$(docker image inspect "$image" --format '{{.Id}}')" = "$image"
    python3 -I -B "$LAB/host.py" bundle "$bundle" "$GITHUB_WORKSPACE" >"$out/bundle.json"
    cmp "$out/bundle.json" "$root/static-out/bundle.json"
    cp "$root/static-out/packages.txt" "$out/packages.txt"
    python3 -I -B "$LAB/host.py" schedule "$root/static-input" "$root/schedule.json"
    cp "$root/schedule.json" "$root/static-barrier.json" "$out/"
    mv "$out/static-barrier.json" "$out/barrier.json"
    groups=$(python3 -I -B "$LAB/host.py" adaptive-groups "$root/schedule.json" "$slot")
fi
[[ "$image" =~ ^sha256:[0-9a-f]{64}$ ]]
printf '%s\n' "$image" >"$out/image.txt"
read -r -a units <<< "$groups"
start=$(date +%s%N)
python3 -I -B "$LAB/source.py" check "$GITHUB_WORKSPACE" "$root/source" >"$out/source-pre.json"
docker pull "$PG_IMAGE" >"$out/pg-pull.log"
docker network create --internal --label "$label" "$NET" >"$out/network.log";netmade=1
test "$(docker network inspect -f '{{.Internal}}' "$NET")" = true
POSTGRES_PASSWORD=$(python3 -c 'import secrets;print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
docker run -d --pull never --name "$PG" --network "$NET" --network-alias postgres --label "$label" \
   --memory 1g --memory-swap 1g --cpus 1 --pids-limit 256 --security-opt no-new-privileges \
   -e POSTGRES_USER=vorneq -e POSTGRES_PASSWORD -e POSTGRES_DB=vorneq \
   "$PG_IMAGE" -c fsync=on -c synchronous_commit=on >"$out/pg-start.log"
pgmade=1
for i in $(seq 1 60); do
    if docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$out/pg-ready.log" 2>&1; then break; fi
    sleep 1
done
docker exec "$PG" pg_isready -h 127.0.0.1 -U vorneq -d vorneq >"$out/pg-ready.log"
docker inspect --format '{{.State.Running}}|{{len .NetworkSettings.Networks}}|{{json .HostConfig.PortBindings}}|{{.HostConfig.Memory}}|{{.HostConfig.MemorySwap}}|{{.HostConfig.NanoCpus}}' "$PG" >"$out/pg-isolation.txt"
grep -Eq '^true\|1\|(null|\{\})\|1073741824\|1073741824\|1000000000$' "$out/pg-isolation.txt"
docker exec "$PG" psql -X -v ON_ERROR_STOP=1 -U vorneq -d vorneq -tAc "SELECT system_identifier FROM pg_control_system()" >"$out/pg-id.txt"
grep -Eq '^[0-9]+$' "$out/pg-id.txt"
DB="postgresql://vorneq:$POSTGRES_PASSWORD@postgres:5432/vorneq"
app(){
    local extra=()
    if [[ "$1" == prepare ]]; then extra=(--mount "type=bind,source=$root/prepared,target=/prepared")
    elif [[ "$mode" == adaptive && "$1" == adaptive ]]; then extra=(--mount "type=bind,source=$root/prepared,target=/prepared,readonly"); fi
    gate
    docker run --rm --pull never --network "$NET" --read-only \
      --tmpfs /tmp:rw,nosuid,nodev,size=768m,mode=1777 --user 1001:1001 \
      --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 \
      --memory 2g --memory-swap 2g --cpus 2 --label "$label" \
      -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e VORNEQ_ENV=development \
      -e DJANGO_SETTINGS_MODULE=config.settings -e DJANGO_SECRET_KEY=synthetic-native-perf-only \
      -e DJANGO_DEBUG=1 -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,testserver \
      -e DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost,http://127.0.0.1 \
      -e VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY \
      -e "DATABASE_URL=$DB" \
      --mount "type=bind,source=$root/source,target=/src,readonly" \
      --mount "type=bind,source=$LAB,target=/harness,readonly" "${extra[@]}" \
      --entrypoint bash "$image" /harness/task.sh "$@"
}
db_list(){ docker exec "$PG" psql -X -v ON_ERROR_STOP=1 -U vorneq -d vorneq -tAc 'SELECT datname FROM pg_database ORDER BY datname'; }
app migrate >"$out/migrate.log" 2>&1
db_list >"$out/db-before.txt"
if grep -q '^test_' "$out/db-before.txt"; then exit 91; fi
shared=0
if [[ "$mode" == adaptive ]]; then
    test ! -e "$root/prepared";mkdir "$root/prepared";chmod 0777 "$root/prepared"
    app prepare >"$out/shared-prepare.log" 2>&1
    shared=$(python3 -I -B -c 'import sys; a=open(sys.argv[1]).read().splitlines();print(sum(float(x.split()[1]) for x in a if x.startswith(("COPY_S ","SHARED_PREPARE_S "))))' "$out/shared-prepare.log")
    python3 -I -B "$LAB/prepared.py" "$root/source" "$root/prepared" >"$out/prepared-pre.json"
fi
for unit in "${units[@]}"; do
    [[ "$unit" =~ ^[a-z0-9-]+$ ]]
    echo "NATIVE_UNIT_START $mode $slot $unit"
    app "$mode" "$unit" >"$out/task-$unit.log" 2>&1
    db_list >"$out/db-after.txt"
    cmp "$out/db-before.txt" "$out/db-after.txt"
    echo "NATIVE_UNIT_DONE $mode $slot $unit"
done
if [[ "$mode" == adaptive ]]; then
    python3 -I -B "$LAB/prepared.py" "$root/source" "$root/prepared" >"$out/prepared-post.json"
    cmp "$out/prepared-pre.json" "$out/prepared-post.json"
fi
python3 -I -B "$LAB/source.py" check "$GITHUB_WORKSPACE" "$root/source" >"$out/source-post.json"
cmp "$out/source-pre.json" "$out/source-post.json"
docker rm -fv "$PG" >"$out/pg-cleanup.log";pgmade=0
docker network rm "$NET" >"$out/network-cleanup.log";netmade=0
test -z "$(docker ps -a --filter "label=$label" --format '{{.Names}}')"
test -z "$(docker network ls --filter "label=$label" --format '{{.Name}}')"
echo NO_LAB_CONTAINERS_OR_NETWORKS >"$out/cleanup.log"
end=$(date +%s%N)
python3 -I -B "$LAB/host.py" receipt "$out" "$mode" "$slot" "$image" "$model" "$start" "$end" "$shared" "${units[@]}"
python3 -I -B "$GITHUB_WORKSPACE/labs/music-fix05c-r2/final_manifest.py" "$out"
trap - EXIT
