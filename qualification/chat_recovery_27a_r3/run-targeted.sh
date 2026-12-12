#!/bin/sh
# Branch-only, synthetic qualification. No production config or provider keys.
set -eu
export HOME=/tmp
test "$(id -u)" != "0"
test "$#" -eq 1
case "$1" in r3d|r3e) ;; *) exit 2 ;; esac
python - <<'PY'
import os, socket, sys
assert sys.version_info[:2] == (3, 12)
assert not any(os.environ.get(k) for k in ("OPENAI_API_KEY", "VORNEQ_AI_LEDGER_DATABASE_URL", "AI_LEDGER_DATABASE_URL", "RENDER_SERVICE_ID", "GITHUB_TOKEN"))
for host in ("pypi.org", "github.com"):
    try:
        socket.create_connection((host, 443), timeout=3).close()
    except OSError:
        continue
    raise SystemExit("external egress available")
print("EGRESS_BLOCKED_NON_ROOT_PYTHON312", flush=True)
PY
cp -r /src /tmp/app
cd /tmp/app
sha256sum -c qualification/chat_recovery_27a_r3/SOURCE_SHA256SUMS.txt
python -m venv /tmp/venv
/tmp/venv/bin/pip install --no-index --find-links /w --require-hashes --only-binary=:all: -r /src/requirements-ci.lock -r /src/requirements-file-intake.lock
export PATH=/tmp/venv/bin:$PATH
python -m pip check
python -c 'import django,sys; assert django.get_version()=="5.2.20"; print("DJANGO",django.get_version(), "PYTHON",sys.version)'
if [ "$1" = r3d ]; then
  export VORNEQ_K_R1_LAB=SYNTHETIC_ONLY
  export VORNEQ_K_R1_PG=LOCAL_LOOPBACK_ONLY
  export DJANGO_SETTINGS_MODULE=lab_settings_pg
  export PYTHONPATH=/tmp/app:/tmp/app/qualification/chat_recovery_27a_r3/r3d
  python - <<'PY'
import django, runpy
django.setup()
from django.db import connections
for alias, expected in (("default","test_chat03kr3d_app"),("ai_ledger","test_chat03kr3d_ledger")):
    with connections[alias].cursor() as cur:
        cur.execute("SELECT current_database(), current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit'), current_setting('full_page_writes')")
        assert cur.fetchone() == (expected,"180007","on","on","on")
connections.close_all()
print("R3D_SYNTHETIC_DATABASES_VERIFIED",flush=True)
runpy.run_path("/tmp/app/qualification/chat_recovery_27a_r3/r3d/test_combined_lifecycle.py",run_name="__main__")
PY
else
  for po in $(find . -path ./node_modules -prune -o -name django.po -print); do
    pybabel compile -i "$po" -o "${po%.po}.mo"
  done
  export VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY
  python manage.py test apps.ai_core.tests.test_chat_recovery_r3e --verbosity 2 --noinput --timing
fi
