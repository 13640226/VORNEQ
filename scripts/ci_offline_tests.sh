#!/bin/sh
# CI-02: runs inside a network-less (or --internal) container as an unprivileged
# user. Dependencies come only from pre-downloaded, hash-verified wheels in /w.
set -eu
export HOME=/tmp

test "$(id -u)" != "0"
if command -v sudo >/dev/null 2>&1; then echo "sudo present" >&2; exit 1; fi

python - <<'EOF'
import socket, sys
for host in ("pypi.org", "github.com"):
    try:
        socket.create_connection((host, 443), timeout=5).close()
    except OSError:
        continue
    sys.exit(f"egress to {host} is open")
print("egress blocked: pypi.org, github.com unreachable")
EOF

cp -r /src /tmp/app
cd /tmp/app

python -m venv /tmp/venv
/tmp/venv/bin/pip install --no-index --find-links /w --require-hashes --only-binary=:all: -r /lock -r /src/requirements-file-intake.lock
PATH=/tmp/venv/bin:$PATH
export PATH

for po in $(find . -path ./node_modules -prune -o -name django.po -print); do
  pybabel compile -i "$po" -o "${po%.po}.mo"
done

python manage.py check

if [ -n "${DATABASE_URL:-}" ]; then
  python - <<'EOF'
import ipaddress, os, sys
from urllib.parse import urlparse
import psycopg2
url = os.environ["DATABASE_URL"]
host = urlparse(url).hostname
if host != "postgres":
    sys.exit(f"DATABASE_URL host {host!r} is not the job service alias 'postgres'")
with psycopg2.connect(url) as conn, conn.cursor() as cur:
    cur.execute("SELECT current_database(), current_user, host(inet_server_addr())")
    db, user, addr = cur.fetchone()
print(f"identity: {db}|{user}|{addr}")
if (db, user) != ("vorneq", "vorneq"):
    sys.exit(f"unexpected database identity {db}/{user}")
ip = ipaddress.ip_address(addr)
if not ip.is_private or ip.is_loopback:
    sys.exit(f"database address {addr} is not a private job-network address")
EOF
  python manage.py migrate --noinput
fi

python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput
# FIX06: only the explicit LAB branch requests full named test and skip evidence.
verbosity="${VORNEQ_CI_TEST_VERBOSITY:-1}"
case "$verbosity" in 1|2) ;; *) echo "invalid CI verbosity" >&2; exit 1 ;; esac

# R4 LAB-only supervisor. The ordinary CI path is unchanged. Capture bounded,
# read-only PostgreSQL wait/lock samples while tests run, never query text or
# credentials. The separate sampling process cannot hold up the suite.
run_evidence_suite() {
  python - "$@" <<'PY'
import os
import signal
import subprocess
import sys
import time

SAMPLE = r"""
import ipaddress
import json
import os
from urllib.parse import urlparse
import psycopg2

url = os.environ["DATABASE_URL"]
if urlparse(url).hostname != "postgres":
    raise ValueError("unexpected service alias")
with psycopg2.connect(url, connect_timeout=3,
                      options="-c statement_timeout=3000 -c default_transaction_read_only=on") as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT current_database(), current_user, host(inet_server_addr()), current_setting('transaction_read_only')")
        db, user, addr, read_only = cur.fetchone()
        ip = ipaddress.ip_address(addr)
        if (db, user, read_only) != ("vorneq", "vorneq", "on") or not ip.is_private or ip.is_loopback:
            raise ValueError("unexpected disposable database identity")
        cur.execute("SELECT pid, datname, state, wait_event_type, wait_event, pg_blocking_pids(pid) FROM pg_stat_activity WHERE usename = current_user AND pid <> pg_backend_pid() ORDER BY pid LIMIT 128")
        activity = cur.fetchall()
        cur.execute("SELECT locktype, mode, granted, count(*) FROM pg_locks WHERE pid IN (SELECT pid FROM pg_stat_activity WHERE usename = current_user AND pid <> pg_backend_pid()) GROUP BY locktype, mode, granted ORDER BY locktype, mode, granted LIMIT 128")
        locks = cur.fetchall()
print("SEEK_FIX06_R4_PG_SAMPLE " + json.dumps({"activity": activity, "locks": locks}), flush=True)
"""

def sample():
    if not os.environ.get("DATABASE_URL"):
        return
    try:
        # Capture stderr without echoing connection exceptions/DSNs.
        result = subprocess.run([sys.executable, "-c", SAMPLE],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=10)
        if result.returncode == 0:
            print(result.stdout, end="", flush=True)
        else:
            print("SEEK_FIX06_R4_PG_SAMPLE_UNAVAILABLE", flush=True)
    except subprocess.TimeoutExpired:
        print("SEEK_FIX06_R4_PG_SAMPLE_TIMEOUT", flush=True)

def interrupted(signum, frame):
    raise SystemExit(128 + signum)

signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)
budget = 1800
interval = 90
started = time.monotonic()
child = subprocess.Popen([sys.executable, "manage.py", "test", *sys.argv[1:]],
                         start_new_session=True)
print("SEEK_FIX06_R4_SUPERVISOR_STARTED deadline_seconds=1800 sample_interval_seconds=90", flush=True)
try:
    while True:
        remaining = budget - (time.monotonic() - started)
        if remaining <= 0:
            print("SEEK_FIX06_R4_REGRESSION_DEADLINE_EXCEEDED", flush=True)
            sample()
            raise SystemExit(124)
        try:
            code = child.wait(timeout=min(interval, remaining))
            print("SEEK_FIX06_R4_SUPERVISOR_EXIT code=" + str(code), flush=True)
            raise SystemExit(code if code >= 0 else 128 - code)
        except subprocess.TimeoutExpired:
            print("SEEK_FIX06_R4_REGRESSION_HEARTBEAT elapsed_seconds=" +
                  str(int(time.monotonic() - started)), flush=True)
            sample()
finally:
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=5)
PY
}

if [ -n "${VORNEQ_CI_MANIFEST_FILE:-}" ]; then
  VORNEQ_CI_MANIFEST_SUITE=main VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY python manage.py test --verbosity 2 --testrunner qualification.music_seek_r3_r12.evidence_runner.EvidenceRunner
elif [ "$verbosity" = 2 ]; then
  VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY run_evidence_suite --verbosity 2 --testrunner qualification.music_seek_r3_r12.evidence_runner.EvidenceRunner
else
  VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY python manage.py test --verbosity "${VORNEQ_CI_DEFAULT_RUNNER_VERBOSITY:-$verbosity}"
fi

if [ -n "${DATABASE_URL:-}" ]; then
  if [ -n "${VORNEQ_CI_MANIFEST_FILE:-}" ]; then
    VORNEQ_CI_MANIFEST_SUITE=auxiliary python manage.py test apps.core.tests.test_identity_lifecycle_cil03.ConcurrentVerificationTests apps.core.tests.test_identity_lifecycle.IdentityConcurrencyTests --verbosity 2 --testrunner qualification.music_seek_r3_r12.evidence_runner.EvidenceRunner
  elif [ "$verbosity" = 2 ]; then
    run_evidence_suite apps.core.tests.test_identity_lifecycle_cil03.ConcurrentVerificationTests apps.core.tests.test_identity_lifecycle.IdentityConcurrencyTests --verbosity 2 --testrunner qualification.music_seek_r3_r12.evidence_runner.EvidenceRunner
  else
    python manage.py test apps.core.tests.test_identity_lifecycle_cil03.ConcurrentVerificationTests apps.core.tests.test_identity_lifecycle.IdentityConcurrencyTests --verbosity 2
  fi
fi

# These governance regression modules live outside INSTALLED_APPS, so Django's
# default discovery does not find them. Invoke the security-critical labels explicitly.
echo "VORNEQ_GOVERNANCE_REGRESSION_TESTS_START"
VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY python manage.py test \
  config.test_merge_authorization_workflow \
  config.test_merge_authorization \
  config.test_merge_authorization_merge_group \
  config.test_conditional_authorization \
  config.test_merge_authorization_anchor_gate \
  config.test_merge_authorization_consume \
  config.test_merge_authorization_durable_store \
  config.test_merge_authorization_outcome \
  config.test_merge_authorization_submission \
  config.test_merge_authorization_anchor_recovery \
  config.tests.test_governance_technical_controls \
  --verbosity 2
echo "VORNEQ_GOVERNANCE_REGRESSION_TESTS_PASS"
