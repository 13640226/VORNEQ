#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
OUT="$RUNNER_TEMP/ci-perf-deps"
WORK="$RUNNER_TEMP/ci-perf-dep-build"
test ! -e "$OUT"; test ! -e "$WORK"
mkdir -p "$OUT" "$WORK/wheels"
chmod 0777 "$WORK/wheels"
gate 1800
# Exact lock files only; no project source, no credentials in the download container.
for name in requirements-ci.lock requirements-file-intake.lock requirements-worker.lock; do
    git -C "$GITHUB_WORKSPACE" show "$BASE:$name" >"$WORK/$name"
    cmp "$WORK/$name" "$GITHUB_WORKSPACE/$name"
done
(cd "$WORK" && sha256sum requirements-ci.lock requirements-file-intake.lock requirements-worker.lock) >"$OUT/LOCKS.sha256"
docker pull "$PY_IMAGE" >"$OUT/python-pull.log"
docker run --rm --pull never --network bridge --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,size=128m,mode=1777 \
  --user 1001:1001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
  --memory 1g --memory-swap 1g --cpus 1 -e HOME=/tmp \
  --mount "type=bind,source=$WORK,target=/locks,readonly" \
  --mount "type=bind,source=$WORK/wheels,target=/w" \
  "$PY_IMAGE" python -m pip --isolated download --index-url https://pypi.org/simple \
  --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes \
  -r /locks/requirements-ci.lock -r /locks/requirements-file-intake.lock -r /locks/requirements-worker.lock -d /w \
  >"$OUT/wheel-download.log" 2>&1
cat >"$WORK/Dockerfile" <<'DOCKER'
FROM python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0
COPY requirements-ci.lock requirements-file-intake.lock requirements-worker.lock /locks/
COPY wheels /wheels/
RUN python -m venv /opt/venv && /opt/venv/bin/python -m pip --isolated install --disable-pip-version-check --no-index --find-links=/wheels --only-binary=:all: --require-hashes -r /locks/requirements-ci.lock -r /locks/requirements-file-intake.lock -r /locks/requirements-worker.lock && /opt/venv/bin/python -m pip check
DOCKER
APP="vorneq-ci-perf-deps:$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
docker build --network=none --pull=false --no-cache -t "$APP" "$WORK" >"$OUT/image-build.log" 2>&1
ID=$(docker image inspect "$APP" --format '{{.Id}}')
docker run --rm --pull never --network none --read-only --user 1001:1001 --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 128 --memory 1g --memory-swap 1g --cpus 1 \
  --entrypoint tar "$ID" -C /opt -czf - venv >"$OUT/venv.tar.gz"
# Bound artifact storage; no paid runner or external registry.
test "$(stat -c %s "$OUT/venv.tar.gz")" -le 268435456
docker run --rm --pull never --network none --read-only --user 1001:1001 --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 128 --memory 512m --memory-swap 512m --cpus 1 \
  --entrypoint /opt/venv/bin/python "$ID" -I -m pip freeze --all >"$OUT/packages.txt"
printf '%s\n' "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$PY_IMAGE" "$ID" >"$OUT/identity.txt"
(cd "$OUT" && sha256sum LOCKS.sha256 python-pull.log wheel-download.log image-build.log venv.tar.gz packages.txt identity.txt >SHA256SUMS && sha256sum -c SHA256SUMS)
echo "bundle_sha=$(sha256sum "$OUT/SHA256SUMS" | cut -d' ' -f1)" >>"$GITHUB_OUTPUT"
echo "DEP_INSTALL_ONCE_AND_BUNDLE_VERIFIED"
