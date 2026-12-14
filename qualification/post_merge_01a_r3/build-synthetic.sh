#!/bin/sh
set -eu
test "$(id -u)" != 0
cp -r /src /tmp/app
cd /tmp/app
python -m venv /tmp/venv
. /tmp/venv/bin/activate
pip install --no-index --find-links /w --require-hashes --only-binary=:all: -r requirements-ci.lock -r requirements-file-intake.lock
python - <<'PY'
import os, socket, ipaddress, psycopg2
from urllib.parse import urlparse
url=os.environ["DATABASE_URL"]
assert urlparse(url).hostname == "source"
assert "VORNEQ_AI_LEDGER_DATABASE_URL" not in os.environ
with psycopg2.connect(url) as conn, conn.cursor() as c:
    c.execute("SELECT current_database(), current_user, host(inet_server_addr()), current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit')")
    db,user,addr,version,fsync,sync=c.fetchone()
    assert (db,user,version,fsync,sync)==("vorneq","vorneq","180007","on","on")
    assert ipaddress.ip_address(addr).is_private
for host in ("pypi.org","github.com"):
    try: socket.create_connection((host,443),timeout=4).close()
    except OSError: continue
    raise RuntimeError("unexpected egress")
print("R3_BUILD_IDENTITY_AND_EGRESS PASS")
PY
# Reproduce the observed 92-record application graph without recording
# router-skipped ledger migrations in the default database.
python manage.py shell <<'PY'
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
conn=connections["default"]
executor=MigrationExecutor(conn)
targets=[key for key in executor.loader.graph.leaf_nodes() if key[0]!="ai_ledger"]
plan=executor.migration_plan(targets)
assert plan and all(m.app_label!="ai_ledger" and not backwards for m,backwards in plan)
executor.migrate(targets, plan=plan)
print("R3_DEFAULT_TARGETED_GRAPH PASS",len(plan))
PY
python manage.py migrate --database ai_ledger ai_ledger 0002 --noinput
python manage.py makemigrations --check --dry-run
python manage.py shell <<'PY'
from django.db import connections, transaction, router
from django.db.migrations.loader import MigrationLoader
from django.contrib.auth.models import Group
from apps.ai_ledger.models import BudgetAccount
import uuid
expected={"default":"vorneq","ai_ledger":"vorneq_ai_ledger"}
for alias, db in expected.items():
    with transaction.atomic(using=alias):
        conn=connections[alias]
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SELECT current_database(), current_setting('server_version_num')")
            assert cur.fetchone()==(db,"180007")
        loader=MigrationLoader(conn)
        loader.check_consistent_history(conn)
        assert not loader.detect_conflicts()
        pending=sorted(k for k in loader.graph.nodes if k not in loader.applied_migrations and router.allow_migrate(alias,k[0]))
        assert pending==([] if alias=="default" else [("ai_ledger","0003_provider_bound_ledger")]), (alias,pending)
        assert len(loader.applied_migrations)==(92 if alias=="default" else 2), (alias,len(loader.applied_migrations))
        print("R3_SYNTHETIC_MIGRATION_BOUNDARY",alias,len(loader.applied_migrations),pending)
Group.objects.using("default").create(name="R3_SYNTHETIC_RESTORE_PROBE")
BudgetAccount.objects.using("ai_ledger").create(
    ledger_id=uuid.UUID("00000000-0000-4000-8000-000000000003"),
    total_allowance_micro=1000000, safety_reserve_micro=10000,
    emergency_stop=True, model_id="synthetic-r3-model",
    input_price_micro_per_mtok=100, output_price_micro_per_mtok=200,
)
print("R3_SYNTHETIC_SEED PASS")
PY
