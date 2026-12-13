#!/bin/sh
# Runs only inside the nonprivileged, offline CI test container.
set -eu
export HOME=/tmp
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE PYTHONPATH PYTHONHOME
test "$(id -u)" = 1001
test "${VORNEQ_C3_HOSTED_LAB:-}" = C3_TWO_CLUSTER_DISPOSABLE_ONLY
case "${1:-}" in
    setup|consume|restore-check) phase="$1"; module=scripts.worker_hosted_receipt_lab ;;
    anchor-unit|anchor-setup|anchor-consume|anchor-restore-check)
        test "${VORNEQ_C3_ANCHOR_LAB:-}" = C3_EXTERNAL_ANCHOR_DISPOSABLE_ONLY
        phase="${1#anchor-}"; module=scripts.worker_external_anchor_pg_lab ;;
    *) exit 2 ;;
esac
test "$#" = 1

python - <<'PY'
import os, socket, sys
assert sys.version_info[:3] == (3, 14, 3)
assert not os.path.exists("/var/run/docker.sock")
for host in ("pypi.org", "github.com", "1.1.1.1"):
    try:
        socket.create_connection((host, 443), timeout=3).close()
    except OSError:
        continue
    raise SystemExit("external egress detected")
print("HOSTED_CI_EGRESS_BLOCKED")
PY

python -m venv /tmp/hosted-venv
/tmp/hosted-venv/bin/python -m pip --isolated install --disable-pip-version-check \
    --no-index --find-links /w --require-hashes --only-binary=:all: -r /lock
/tmp/hosted-venv/bin/python -m pip check
cd /src
if [ "$phase" = unit ]; then
    /tmp/hosted-venv/bin/python -m unittest config.tests.test_worker_external_anchor_lab -v
    VORNEQ_ENV=development VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY \
        exec /tmp/hosted-venv/bin/python -m unittest config.tests.test_worker_recovery_03a_native_lab -v
fi
exec /tmp/hosted-venv/bin/python -m "$module" "$phase"
