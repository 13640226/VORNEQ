"""R3-B schema-only native PostgreSQL test. No Django, hosted or paid path.

Privileged fixture inserts model historical receipts only; they are not an
admission API or verified grants. All runtime mutators must be denied.
"""
import hashlib
import ipaddress
import json
import os
import socket
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing

import psycopg2
from psycopg2 import errors

MODE = "R3B_DISPOSABLE_ONLY"
ROLES = ("vdeploy_admit", "vdeploy_ingest", "vdeploy_reconcile", "vdeploy_reader",
         "vdeploy_public_probe")
SHA, DIGEST = "b" * 40, "a" * 64
AUTH, AUTH2 = "R3b.lab_grant-1", "R3b.lab_grant-2"
EPOCH, OTHER_EPOCH, OP = (str(uuid.uuid4()) for _ in range(3))


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def guard():
    require(__debug__ and os.getenv("VORNEQ_R3B_LAB") == MODE, "LAB_ONLY")
    require(not any(os.getenv(k) for k in (
        "RENDER", "RENDER_SERVICE_ID", "DATABASE_URL", "VORNEQ_AI_LEDGER_DATABASE_URL",
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "RENDER_API_KEY", "GITHUB_TOKEN")),
        "HOSTED_OR_PROVIDER_CONFIG_REFUSED")
    require(not os.path.exists("/var/run/docker.sock"), "DOCKER_SOCKET_REFUSED")


@contextmanager
def connection(role):
    guard()
    require(role in ("postgres", *ROLES), "ROLE_REFUSED")
    addresses = {i[4][0] for i in socket.getaddrinfo("r3b-db", 5432, socket.AF_INET)}
    require(len(addresses) == 1, "DB_ADDRESS_AMBIGUOUS")
    addr = ipaddress.ip_address(next(iter(addresses)))
    require(addr.is_private and not addr.is_loopback and not addr.is_link_local, "DB_ADDRESS_REFUSED")
    password = "r3b-disposable-admin" if role == "postgres" else "r3b-disposable-role"
    with closing(psycopg2.connect(
            host="r3b-db", hostaddr=str(addr), port=5432, dbname="lab",
            user=role, password=password, connect_timeout=5,
            options="-c statement_timeout=10000 -c lock_timeout=5000 -c idle_in_transaction_session_timeout=15000")) as db:
        with db, db.cursor() as cur:
            cur.execute("SELECT current_database(), session_user, current_user, "
                        "current_setting('server_version_num'), current_setting('fsync'), "
                        "current_setting('synchronous_commit'), current_setting('full_page_writes')")
            require(cur.fetchone() == ("lab", role, role, "180007", "on", "on", "on"),
                    "DB_IDENTITY_OR_DURABILITY")
            yield cur


def denied(role, statement, params=None, owner_fixture=False):
    try:
        with connection(role) as cur:
            if owner_fixture:
                cur.execute("SET LOCAL ROLE vdeploy_owner")
            cur.execute(statement, params)
    except psycopg2.Error as exc:
        if owner_fixture:
            require("APPEND_ONLY" in str(exc), "EXPECTED_APPEND_ONLY")
        else:
            require(exc.pgcode == "42501", "EXPECTED_ACL_DENIAL: " + str(exc.pgcode))
        return
    raise AssertionError("MUTATION_ALLOWED")


def seed():
    with connection("postgres") as cur:
        cur.execute("SELECT system_identifier FROM pg_control_system()")
        system_id = cur.fetchone()[0]
        cur.execute("SET LOCAL ROLE vdeploy_owner")
        cur.execute("INSERT INTO vdeploy.authority_epoch(epoch_id, db_system_identifier, reason, is_current) "
                    "VALUES (%s,%s,'synthetic current',true),(%s,%s,'synthetic old',false)",
                    (EPOCH, system_id, OTHER_EPOCH, system_id))
        cur.execute("INSERT INTO vdeploy.generation_counter(epoch_id,last_generation) VALUES (%s,1)", (EPOCH,))
        cur.execute("INSERT INTO vdeploy.service VALUES ('image-worker','lab','synthetic-r3b')")
        cur.execute("INSERT INTO vdeploy.evidence(evidence_digest,service_key,environment,sha,"
                    "observed_at,source,canonical_json,ingested_by) "
                    "VALUES (%s,'image-worker','lab',%s,clock_timestamp(),'synthetic-lab','{}',session_user)",
                    (DIGEST, SHA))
        for auth, comment in ((AUTH, 1), (AUTH2, 2)):
            cur.execute("INSERT INTO vdeploy.authorization(auth_id,owner_comment_id,owner_actor,service_key,"
                        "environment,sha,evidence_digest,issued_at,expires_at,epoch_id) "
                        "VALUES (%s,%s,'13640226','image-worker','lab',%s,%s,clock_timestamp(),"
                        "clock_timestamp()+interval '10 minutes',%s)", (auth, comment, SHA, DIGEST, EPOCH))
        cur.execute("INSERT INTO vdeploy.operation(op_id,epoch_id,generation,auth_id,service_key,"
                    "environment,sha,evidence_digest,state) VALUES (%s,%s,1,%s,"
                    "'image-worker','lab',%s,%s,'ADMITTED')", (OP, EPOCH, AUTH, SHA, DIGEST))
        for reason in ("fixture first | field", "fixture second"):
            cur.execute("SELECT vdeploy._append_event(%s,NULL,'ADMITTED','SYNTHETIC_FIXTURE',%s,%s)",
                        (OP, reason, DIGEST))


def constraint_denied(epoch, state, constraint):
    try:
        with connection("postgres") as cur:
            cur.execute("SET LOCAL ROLE vdeploy_owner")
            cur.execute("INSERT INTO vdeploy.operation(op_id,epoch_id,generation,auth_id,service_key,"
                        "environment,sha,evidence_digest,state) VALUES (%s,%s,2,%s,"
                        "'image-worker','lab',%s,%s,%s)",
                        (str(uuid.uuid4()), epoch, AUTH2, SHA, DIGEST, state))
    except psycopg2.IntegrityError as exc:
        require(exc.diag.constraint_name == constraint, "WRONG_CONSTRAINT: " + str(exc.diag.constraint_name))
        return
    raise AssertionError("CONSTRAINT_BYPASSED")


def append_fixture(reason):
    with connection("postgres") as cur:
        cur.execute("SET LOCAL ROLE vdeploy_owner")
        cur.execute("SELECT vdeploy._append_event(%s,'ADMITTED','ADMITTED','SYNTHETIC_FIXTURE',%s,%s)",
                    (OP, reason, DIGEST))


def check_receipts():
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(append_fixture, str(i)) for i in range(2)]
        for future in futures:
            future.result(timeout=20)
    with connection("postgres") as cur:
        cur.execute("SELECT seq,prev_hash,event_hash,encode(vdeploy._event_bytes_v2(e),'hex'),"
                    "operation_binding FROM vdeploy.operation_event e WHERE op_id=%s ORDER BY seq", (OP,))
        rows = cur.fetchall()
        require(len(rows) == 4, "EVENT_COUNT")
        previous = "0" * 64
        for index, (seq, prev, digest, body, binding) in enumerate(rows, 1):
            require(seq == index and prev == previous,
                    "CHAIN_SEQUENCE")
            require(hashlib.sha256(bytes.fromhex(body)).hexdigest() == digest, "HASH_RECOMPUTE")
            require(binding["epoch_id"] == EPOCH and binding["auth_id"] == AUTH
                    and binding["generation"] == 1 and binding["sha"] == SHA
                    and binding["evidence_digest"] == DIGEST and binding["owner_comment_id"] == 1
                    and binding["service_key"] == "image-worker" and binding["environment"] == "lab"
                    and binding["provider_service_id"] == "synthetic-r3b"
                    and isinstance(binding["db_system_identifier"], int),
                    "EVENT_BINDING")
            previous = digest
        for field, value in (
            ("event_id", 999), ("op_id", str(uuid.uuid4())), ("seq", 99),
            ("from_state", "altered"), ("to_state", "altered"), ("kind", "altered"),
            ("actor", "altered"), ("reason", "changed | field"),
            ("evidence_digest", "c" * 64), ("prev_hash", "d" * 64),
            ("recorded_at", "2020-01-01T00:00:00Z"), ("hash_version", 1),
        ):
            cur.execute("SELECT encode(sha256(vdeploy._event_bytes_v2(jsonb_populate_record("
                        "NULL::vdeploy.operation_event,to_jsonb(e)||jsonb_build_object(%s::text,%s::jsonb)))), 'hex')"
                        " <> event_hash FROM vdeploy.operation_event e WHERE op_id=%s AND seq=1",
                        (field, json.dumps(value), OP))
            require(cur.fetchone() == (True,), "HASH_FIELD_UNBOUND_" + field)
        cur.execute("SELECT encode(sha256(vdeploy._event_bytes_v2(jsonb_populate_record("
                    "NULL::vdeploy.operation_event,to_jsonb(e)||jsonb_build_object("
                    "'operation_binding', operation_binding || '{\"generation\":99}'::jsonb)))), 'hex')"
                    " <> event_hash FROM vdeploy.operation_event e WHERE op_id=%s AND seq=1", (OP,))
        require(cur.fetchone() == (True,), "HASH_BINDING_UNBOUND")
    print("R3B_PASS_RECEIPT_V2_SERIALIZED_AND_RECOMPUTED", flush=True)


def check_acl():
    calls = (
        ("SELECT vdeploy.ingest_evidence('image-worker','lab',%s,clock_timestamp(),'{}')", (SHA,)),
        ("SELECT vdeploy.admit(%s,%s)", (OP, AUTH)),
        ("SELECT vdeploy.ingest_revocation(%s,9,clock_timestamp())", (AUTH,)),
        ("SELECT vdeploy.transition(%s,1,'ADMITTED','SEND_INTENT','denied')", (OP,)),
        ("SELECT vdeploy.operation_outcome(%s,%s)", (OP, AUTH)),
        ("SELECT vdeploy._append_event(%s,NULL,'ADMITTED','forged','forged',NULL)", (OP,)),
        ("SELECT * FROM vdeploy.operation", None),
        ("UPDATE vdeploy.operation SET state='QUALIFIED'", None),
        ("DELETE FROM vdeploy.authorization", None),
        ("TRUNCATE vdeploy.operation_event", None),
        ("ALTER TABLE vdeploy.operation_event DISABLE TRIGGER ALL", None),
        ("CREATE TABLE vdeploy.forged(id int)", None),
        ("SET ROLE vdeploy_owner", None),
    )
    for role in ROLES:
        for statement, params in calls:
            denied(role, statement, params)
        with connection(role) as cur:
            cur.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls "
                        "FROM pg_roles WHERE rolname=current_user")
            require(cur.fetchone() == (False,)*5, "PRIVILEGED_RUNTIME")
    with connection("vdeploy_reader") as cur:
        cur.execute("SELECT * FROM vdeploy.r3b_schema_status")
        require(cur.fetchone() == ("R3B_SCHEMA_REVISION_1", False, False), "GATE_OPEN")
        cur.execute("SELECT count(*) FROM vdeploy.operation_status")
        require(cur.fetchone() == (1,), "READER_VIEW")
    with connection("postgres") as cur:
        cur.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname='vdeploy_owner'")
        require(cur.fetchone() == (False,), "OWNER_LOGIN")
    for statement in (
        "UPDATE vdeploy.operation_event SET reason='forged'",
        "DELETE FROM vdeploy.operation_event",
        "TRUNCATE vdeploy.operation_event",
    ):
        denied("postgres", statement, owner_fixture=True)
    print("R3B_PASS_DENIED_RUNTIME_MUTATORS_ACL_OWNER_GUARDS", flush=True)


def main():
    guard()
    for host in ("pypi.org", "github.com", "1.1.1.1"):
        try:
            socket.create_connection((host, 443), timeout=3).close()
        except OSError:
            continue
        raise AssertionError("EXTERNAL_EGRESS")
    print("R3B_PASS_NEGATIVE_EGRESS", flush=True)
    seed()
    constraint_denied(OTHER_EPOCH, "RELEASED_NOT_SENT", "operation_authorization_epoch_binding")
    constraint_denied(EPOCH, "ADMITTED", "one_unresolved_operation")
    print("R3B_PASS_COMPOSITE_EPOCH_FK_AND_EXCLUSIVE_BARRIER", flush=True)
    check_receipts()
    check_acl()
    print("R3B_SCHEMA_ONLY_PASS_LIVE_TRIGGER_DISABLED_ADMISSION_DISABLED", flush=True)


if __name__ == "__main__":
    main()
