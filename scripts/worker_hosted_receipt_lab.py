"""Two-cluster PostgreSQL 18 lab only. No operational credential/endpoint input.

The independent witness is reserved FIRST and permanently. Any uncertainty
after that reservation is HOLD, never a retry. Restoring the primary receipt
database cannot remove the independently committed witness reservation.
"""
from __future__ import annotations

import ipaddress
import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing

import psycopg2

from scripts.worker_hosted_policy import validate_witness_binding
from scripts.worker_release_governance import Hold, SERVICE

ADMIN = "c3_lab_admin"
ADMIN_PASSWORD = "disposable-c3-admin-only"
HOSTS = {"receipts": "c3_receipts_lab", "witness": "c3_witness_lab"}
ROLES = {"receipts": ("c3_receipt_owner", "c3_receipt_writer", "c3_receipt_reader"),
         "witness": ("c3_witness_owner", "c3_witness_writer", "c3_witness_reader")}
PASSWORD = "disposable-c3-role-only"
AUTH = "C3-LAB-RESTORE-001"
SHA = "a" * 40
DIGEST = "b" * 64
MODE = "C3_TWO_CLUSTER_DISPOSABLE_ONLY"


def guard():
    if (os.getenv("VORNEQ_C3_HOSTED_LAB") != MODE
            or any(os.getenv(k) for k in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT",
                                         "DATABASE_URL", "VORNEQ_AI_LEDGER_DATABASE_URL"))):
        raise Hold("HOSTED_LAB_ONLY")


@contextmanager
def connection(host, role):
    guard()
    if host not in HOSTS or role not in (ADMIN, *ROLES[host][1:]):
        raise Hold("LAB_CONNECTION_REFUSED")
    addresses = {info[4][0] for info in socket.getaddrinfo(host, 5432, socket.AF_INET)}
    if len(addresses) != 1 or any(not ipaddress.ip_address(a).is_private
                                  or ipaddress.ip_address(a).is_loopback for a in addresses):
        raise Hold("LAB_NETWORK_IDENTITY_REFUSED")
    with closing(psycopg2.connect(host=host, hostaddr=next(iter(addresses)), port=5432,
                                 dbname=HOSTS[host], user=role, connect_timeout=5,
                                 password=ADMIN_PASSWORD if role == ADMIN else PASSWORD,
                                 options="-c statement_timeout=10000 -c lock_timeout=5000")) as db:
        with db:
            with db.cursor() as cur:
                cur.execute("SELECT current_database(),session_user,current_user,"
                            "current_setting('server_version_num')::integer/10000,"
                            "current_setting('fsync'),current_setting('full_page_writes')")
                if cur.fetchone() != (HOSTS[host], role, role, 18, "on", "on"):
                    raise Hold("LAB_DATABASE_IDENTITY_REFUSED")
                cur.execute("SET LOCAL synchronous_commit=on")
                yield cur


def cluster_ids():
    result = []
    for host in HOSTS:
        with connection(host, ADMIN) as cur:
            cur.execute("SELECT system_identifier::text FROM pg_control_system()")
            result.append(cur.fetchone()[0])
    if len(set(result)) != 2:
        raise Hold("LAB_WITNESS_NOT_INDEPENDENT")
    return tuple(result)


def provision(host):
    owner, writer, reader = ROLES[host]
    # All identifiers here come exclusively from fixed test constants.
    with connection(host, ADMIN) as cur:
        for role, login in ((owner, "NOLOGIN"), (writer, "LOGIN"), (reader, "LOGIN")):
            cur.execute(f"CREATE ROLE {role} {login} NOINHERIT NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOREPLICATION NOBYPASSRLS")
            if login == "LOGIN":
                cur.execute(f"ALTER ROLE {role} PASSWORD %s", [PASSWORD])
        # These revocations are allowed ONLY on the disposable cluster.
        for database in ("postgres", "template1", HOSTS[host]):
            cur.execute(f"REVOKE ALL ON DATABASE {database} FROM PUBLIC")
        cur.execute(f"GRANT CONNECT ON DATABASE {HOSTS[host]} TO {writer},{reader}")
        cur.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        cur.execute(f"CREATE SCHEMA worker_hosted_lab AUTHORIZATION {owner}")
        cur.execute(f"SET LOCAL ROLE {owner}")
        cur.execute("CREATE TABLE worker_hosted_lab.slot ("
                    "service text PRIMARY KEY, phase text NOT NULL CHECK(phase IN ('open','frozen','consumed')),"
                    "auth text UNIQUE, sha text, epoch integer, digest text,"
                    "CHECK ((phase='consumed')=(auth IS NOT NULL)),"
                    "CHECK ((auth IS NULL AND sha IS NULL AND epoch IS NULL AND digest IS NULL) OR "
                    "(auth IS NOT NULL AND sha ~ '^[0-9a-f]{40}$' AND epoch=1 AND digest ~ '^[0-9a-f]{64}$')))")
        cur.execute("INSERT INTO worker_hosted_lab.slot(service,phase) VALUES (%s,'open')", [SERVICE])
        cur.execute("""CREATE FUNCTION worker_hosted_lab.consume(a text,s text,e integer,d text)
            RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
            BEGIN
              IF a IS NULL OR a !~ '^[A-Za-z0-9][A-Za-z0-9._-]{2,79}$'
                 OR s IS NULL OR s !~ '^[0-9a-f]{40}$'
                 OR e IS DISTINCT FROM 1 OR d IS NULL OR d !~ '^[0-9a-f]{64}$'
              THEN RAISE EXCEPTION 'invalid binding'; END IF;
              UPDATE worker_hosted_lab.slot SET phase='consumed',auth=a,sha=s,epoch=e,digest=d
                WHERE service='srv-dc0gruuk1f9s739482p0' AND phase='frozen';
              RETURN FOUND;
            END $$""")
        cur.execute("REVOKE ALL ON FUNCTION worker_hosted_lab.consume(text,text,integer,text) FROM PUBLIC")
        cur.execute(f"GRANT USAGE ON SCHEMA worker_hosted_lab TO {writer},{reader}")
        cur.execute(f"GRANT EXECUTE ON FUNCTION worker_hosted_lab.consume(text,text,integer,text) TO {writer}")
        cur.execute(f"GRANT SELECT ON worker_hosted_lab.slot TO {reader}")
        # Only the synthetic supervisor/admin freezes the lab slot.
        cur.execute("UPDATE worker_hosted_lab.slot SET phase='frozen' WHERE service=%s", [SERVICE])


def snapshot(host):
    with connection(host, ROLES[host][2]) as cur:
        cur.execute("SELECT phase,auth,sha,epoch,digest FROM worker_hosted_lab.slot WHERE service=%s", [SERVICE])
        row = cur.fetchone()
        if row is None:
            raise Hold("LAB_SLOT_MISSING")
        return row


def consume(host, binding):
    with connection(host, ROLES[host][1]) as cur:
        cur.execute("SELECT worker_hosted_lab.consume(%s,%s,%s,%s)", binding)
        result = cur.fetchone()[0]
    return result is True  # after commit only


def denied(host, role, sql):
    try:
        with connection(host, role) as cur:
            cur.execute(sql)
    except psycopg2.errors.InsufficientPrivilege:
        return
    raise AssertionError("unexpected grant")


def acl_tests(host):
    owner, writer, reader = ROLES[host]
    with connection(host, ADMIN) as cur:
        cur.execute("SELECT rolname,rolcanlogin,rolsuper,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls,rolinherit "
                    "FROM pg_roles WHERE rolname IN (%s,%s,%s)", [owner,writer,reader])
        rows = {r[0]:r[1:] for r in cur.fetchall()}
        assert rows[owner] == (False,False,False,False,False,False,False)
        assert all(rows[r] == (True,False,False,False,False,False,False) for r in (writer,reader))
        for role in (writer,reader):
            cur.execute("SELECT has_database_privilege(%s,%s,'CONNECT'),"
                        "has_database_privilege(%s,%s,'TEMP'),has_database_privilege(%s,%s,'CREATE'),"
                        "has_database_privilege(%s,'postgres','CONNECT'),"
                        "has_database_privilege(%s,'template1','CONNECT'),"
                        "pg_has_role(%s,%s,'MEMBER')",
                        [role,HOSTS[host],role,HOSTS[host],role,HOSTS[host],role,role,role,owner])
            assert cur.fetchone() == (True,False,False,False,False,False)
    for sql in ("SELECT * FROM worker_hosted_lab.slot",
                "UPDATE worker_hosted_lab.slot SET phase='frozen'",
                "DELETE FROM worker_hosted_lab.slot",
                "TRUNCATE worker_hosted_lab.slot",
                "CREATE TABLE worker_hosted_lab.extra(id int)",
                "CREATE TEMP TABLE extra(id int)",
                f"SET ROLE {owner}"):
        denied(host, writer, sql)
    denied(host, reader, "UPDATE worker_hosted_lab.slot SET phase='frozen'")
    denied(host, reader, "SELECT worker_hosted_lab.consume('auth-001','" + SHA + "',1,'" + DIGEST + "')")
    # Role must fail actual login to unrelated logical database.
    try:
        with closing(psycopg2.connect(host=host, dbname="postgres", user=writer,
                                     password=PASSWORD, connect_timeout=5)):
            raise AssertionError("cross-database login unexpectedly allowed")
    except psycopg2.OperationalError as exc:
        if "permission denied for database" not in str(exc):
            raise


def candidate(binding):
    validate_witness_binding(*binding)
    if not consume("witness", binding):
        raise Hold("WITNESS_ALREADY_RESERVED")
    # Witness already committed: a failure from here burns the authorization.
    if snapshot("witness") != ("consumed", *binding):
        raise Hold("WITNESS_BINDING_UNVERIFIED")
    if not consume("receipts", binding):
        raise Hold("RECEIPT_WRITE_HOLD")
    if snapshot("receipts") != snapshot("witness"):
        raise Hold("RECEIPT_WITNESS_DIVERGENCE")
    return "LAB_RECEIPT_COMMITTED_LIVE_HOLD"


def main():
    guard()
    cluster_ids()
    phase = sys.argv[1] if len(sys.argv) == 2 else ""
    binding = (AUTH, SHA, 1, DIGEST)
    if phase == "setup":
        for host in HOSTS:
            provision(host)
            acl_tests(host)
            assert snapshot(host) == ("frozen", None, None, None, None)
        print("INDEPENDENT_CLUSTERS_PASS LEAST_PRIVILEGE_PASS CROSS_DATABASE_DENIED")
    elif phase == "consume":
        # Separate connections competing for the singleton witness and receipt.
        def attempt(b):
            try:
                return candidate(b)
            except Hold:
                return "HOLD"
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(attempt, (binding, ("C3-LAB-OTHER-001", SHA, 1, DIGEST))))
        assert sorted(result) == ["HOLD", "LAB_RECEIPT_COMMITTED_LIVE_HOLD"]
        assert snapshot("receipts") == snapshot("witness")
        print("WITNESS_FIRST_ATOMIC_SINGLETON_PASS")
    elif phase == "restore-check":
        assert snapshot("receipts") == ("frozen", None, None, None, None)
        assert snapshot("witness")[0] == "consumed"
        for b in (binding, ("C3-LAB-OTHER-001", SHA, 1, DIGEST),
                  ("C3-LAB-NEW-001", SHA, 1, DIGEST)):
            try:
                candidate(b)
            except Hold as exc:
                assert str(exc) == "WITNESS_ALREADY_RESERVED"
            else:
                raise AssertionError("restored store admitted replay")
        assert snapshot("receipts")[0] == "frozen"
        print("STALE_BACKUP_RESTORE_REPLAY_DENIED LIVE_RELEASE_HOLD")
    else:
        raise Hold("LAB_PHASE_REFUSED")


if __name__ == "__main__":
    main()
