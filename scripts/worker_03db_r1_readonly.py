"""03D-B-R1 candidate: bounded PostgreSQL readback transport.

No executable live entrypoint or automatic credential lookup is provided.
The candidate workflow runs synthetic unit tests only. Never uses Render API.
The external host spellings below are proposed exact allowlist entries; their
DNS/TLS identity and reachability still require independent verification.
"""
from __future__ import annotations

import json
import subprocess
from urllib.parse import urlsplit, unquote

TARGETS = {
    "app": ("dpg-dbm74m8u01pc738j8r1g-a.oregon-postgres.render.com",
            "vorneq_staging_db_9i8v"),
    "ledger": ("dpg-dbsb7i61egvs73dc37i0-a.oregon-postgres.render.com",
               "vorneq_ai_ledger"),
}
# The Receipt resource has a known name mismatch; do not admit it.
class Hold(Exception):
    pass


def connection_env(scope, dsn):
    if scope not in TARGETS:
        raise Hold("TARGET_REFUSED")
    host, db = TARGETS[scope]
    try:
        if not isinstance(dsn, str) or any(ord(c) < 33 or ord(c) == 127 for c in dsn):
            raise ValueError
        u = urlsplit(dsn)
        user, password = unquote(u.username or ""), unquote(u.password or "")
        if (u.scheme not in ("postgres", "postgresql") or u.hostname != host
                or u.port not in (None, 5432) or u.path != "/" + db
                or u.query or u.fragment or "?" in dsn or "#" in dsn
                or not user or not password or any(ord(c) < 32 or ord(c) == 127
                                                  for c in user + password)):
            raise ValueError
    except (ValueError, TypeError, UnicodeError):
        raise Hold("DSN_IDENTITY_REFUSED") from None
    return {
        "PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C",
        "PGHOST": host, "PGPORT": "5432", "PGDATABASE": db,
        "PGUSER": user, "PGPASSWORD": password,
        "PGPASSFILE": "/dev/null", "PGCONNECT_TIMEOUT": "5",
        "PGSSLMODE": "verify-full",
        "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt",
        "PGOPTIONS": "-c default_transaction_read_only=on -c statement_timeout=5000 "
                     "-c lock_timeout=1000 -c idle_in_transaction_session_timeout=10000",
    }


APP_SQL = """
SELECT json_build_object('scope','app',
 'target_migration', EXISTS(SELECT 1 FROM public.django_migrations
 WHERE app='ai_core' AND name='0007_image_job_lease_recovery'),
 'migrations', (SELECT coalesce(json_agg(name ORDER BY name),'[]'::json)
 FROM public.django_migrations WHERE app='ai_core'),
 'lease_fields', (SELECT coalesce(json_agg(json_build_array(column_name,data_type,
 is_nullable,character_maximum_length) ORDER BY column_name),'[]'::json)
 FROM information_schema.columns WHERE table_schema='public'
 AND table_name='ai_core_aiimagejob' AND column_name IN
 ('worker_id','fencing_token','ledger_state','lease_until','heartbeat_at','claimed_at','dispatch_intent_at')),
 'constraints',(SELECT coalesce(json_agg(json_build_array(conname,convalidated,
 pg_get_constraintdef(oid)) ORDER BY conname),'[]'::json) FROM pg_constraint
 WHERE conrelid=to_regclass('public.ai_core_aiimagejob')
 AND conname IN ('ai_image_ledger_state_valid','ai_image_running_has_lease')),
 'index',(SELECT json_build_array(i.indisvalid,i.indisready,pg_get_indexdef(i.indexrelid))
 FROM pg_index i JOIN pg_class x ON x.oid=i.indexrelid
 WHERE i.indrelid=to_regclass('public.ai_core_aiimagejob') AND x.relname='ai_image_lease_idx'),
 'running',count(*) FILTER(WHERE status='running'),
 'queued',count(*) FILTER(WHERE status='queued'),
 'uncertain',count(*) FILTER(WHERE status='uncertain'))
 FROM public.ai_core_aiimagejob;
"""
LEDGER_SQL = """
SELECT json_build_object('scope','ledger',
 'target_migration', EXISTS(SELECT 1 FROM public.django_migrations
 WHERE app='ai_ledger' AND name='0002_productionimageusage'),
 'migrations',(SELECT coalesce(json_agg(name ORDER BY name),'[]'::json)
 FROM public.django_migrations WHERE app='ai_ledger'),
 'reserved', count(*) FILTER(WHERE status='reserved'),
 'uncertain', count(*) FILTER(WHERE status='uncertain'))
 FROM public.ai_ledger_budgetreservation WHERE environment='staging';
"""


def query_script(scope):
    if scope not in TARGETS:
        raise Hold("TARGET_REFUSED")
    db = TARGETS[scope][1]
    table = "ai_core_aiimagejob" if scope == "app" else "ai_ledger_budgetreservation"
    # All interpolated identifiers originate from the fixed constants above.
    return r"""BEGIN READ ONLY;
SELECT (current_database() = '""" + db + r"""'
 AND current_setting('transaction_read_only') = 'on'
 AND current_setting('default_transaction_read_only') = 'on'
 AND current_setting('server_version_num')::int BETWEEN 180000 AND 189999
 AND current_setting('statement_timeout') IN ('5s','5000ms')
 AND current_setting('lock_timeout') IN ('1s','1000ms')
 AND current_setting('fsync') = 'on'
 AND current_setting('synchronous_commit') = 'on'
 AND current_setting('full_page_writes') = 'on') AS verified
\gset
\if :verified
SELECT json_build_object('scope','identity','database',current_database(),
 'version',current_setting('server_version_num'),'read_only',current_setting('transaction_read_only'),
 'statement_timeout',current_setting('statement_timeout'),'lock_timeout',current_setting('lock_timeout'),
 'fsync',current_setting('fsync'),'sync_commit',current_setting('synchronous_commit'),
 'full_page_writes',current_setting('full_page_writes'),
 'other_sessions',(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()),
 'role',(SELECT json_build_array(rolsuper,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls)
 FROM pg_roles WHERE rolname=current_user),
 'acl',json_build_array(has_table_privilege(current_user,'public.""" + table + r"""','SELECT'),
 has_table_privilege(current_user,'public.""" + table + r"""','INSERT'),
 has_table_privilege(current_user,'public.""" + table + r"""','UPDATE'),
 has_table_privilege(current_user,'public.""" + table + r"""','DELETE'),
 has_table_privilege(current_user,'public.""" + table + r"""','TRUNCATE')));
""" + (APP_SQL if scope == "app" else LEDGER_SQL) + r"""
\else
\echo HOLD_SESSION_GUARD
\endif
ROLLBACK;
"""


def collect(scope, dsn, *, runner=subprocess.run):
    """Return sanitized readback only, not a qualification decision.
    No retry. Caller must independently authorize the live invocation.
    """
    env = connection_env(scope, dsn)
    sql = query_script(scope)
    try:
        result = runner(["/usr/bin/psql", "-X", "-w", "-qAt",
                         "-v", "ON_ERROR_STOP=1"], input=sql, env=env,
                        text=True, capture_output=True, timeout=30, check=False)
        if result.returncode != 0:
            raise Hold("SQL_FAILED")
        if len(result.stdout) > 65536:
            raise Hold("OUTPUT_LIMIT")
        rows = [json.loads(s) for s in result.stdout.splitlines() if s.strip()]
        if len(rows) != 2 or any(not isinstance(x,dict) for x in rows):
            raise Hold("READBACK_SHAPE")
        identity, evidence = rows
        if (identity.get("scope") != "identity" or evidence.get("scope") != scope
                or identity.get("database") != TARGETS[scope][1]
                or identity.get("read_only") != "on"
                or identity.get("fsync") != "on" or identity.get("sync_commit") != "on"
                or identity.get("full_page_writes") != "on"
                or identity.get("statement_timeout") not in ("5s","5000ms")
                or identity.get("lock_timeout") not in ("1s","1000ms")
                or not 180000 <= int(identity.get("version","0")) < 190000):
            raise Hold("READBACK_GUARD")
        allowed_identity = {"scope","database","version","read_only","statement_timeout",
                            "lock_timeout","fsync","sync_commit","full_page_writes","other_sessions","role","acl"}
        allowed_evidence = ({"scope","target_migration","migrations","lease_fields","constraints","index",
                             "running","queued","uncertain"} if scope == "app"
                            else {"scope","target_migration","migrations","reserved","uncertain"})
        if set(identity) != allowed_identity or set(evidence) != allowed_evidence:
            raise Hold("READBACK_FIELDS")
        return {"status":"SCOPED_READBACK_ONLY","identity":identity,"evidence":evidence,
                "live_qualification":"NOT_ESTABLISHED","receipt":"NOT_RUN",
                "worker_environment":"NOT_VERIFIED","financial_account_binding":"NOT_VERIFIED"}
    except Hold:
        raise
    except (subprocess.TimeoutExpired, OSError, ValueError, TypeError, AttributeError):
        raise Hold("READBACK_UNAVAILABLE") from None
