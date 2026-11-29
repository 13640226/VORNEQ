#!/bin/sh
# Invoked only in an unprivileged --network none container.
set -eu
export HOME=/tmp
test "$(id -u)" != 0
python -c 'import platform,sys; sys.exit(0 if sys.version_info[:3] == (3,14,3) and platform.system()=="Linux" and platform.machine()=="x86_64" else "WORKER_PLATFORM_REFUSED")'
python - <<'PY'
import socket
for host in ("pypi.org", "github.com"):
    try:
        socket.create_connection((host,443), timeout=3).close()
    except OSError:
        continue
    raise SystemExit("WORKER_EGRESS_OPEN")
print("WORKER_EGRESS_BLOCKED")
PY
python -m venv /tmp/worker-venv
P=/tmp/worker-venv/bin/python
"$P" -m pip --isolated install --disable-pip-version-check --no-index --find-links=/w --only-binary=:all: --require-hashes -r /src/requirements-worker.lock
"$P" -m pip check
"$P" /src/scripts/verify_worker_dependencies.py
# Corrupt the SDK wheel in a separate disposable directory; actual pip must reject it.
mkdir /tmp/corrupt
cp /w/*.whl /tmp/corrupt/
set -- /tmp/corrupt/openai-*.whl
test "$#" = 1
test -f "$1"
printf 'tamper' >> "$1"
if "$P" -m pip --isolated install --disable-pip-version-check --ignore-installed --target /tmp/rejected --no-index --find-links=/tmp/corrupt --only-binary=:all: --require-hashes -r /src/requirements-worker.lock > /tmp/tamper.log 2>&1; then
    echo "WORKER_TAMPER_ACCEPTED" >&2
    exit 1
fi
grep -q 'DO NOT MATCH THE HASHES' /tmp/tamper.log
echo WORKER_HASH_TAMPER_REJECTED
