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
import time
from queue import Queue
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing

import psycopg2
from psycopg2 import errors

MODE = "R3B_DISPOSABLE_ONLY"
ROLES = ("vdeploy_admit", "vdeploy_ingest", "vdeploy_reconcile", "vdeploy_reader",
         "vdeploy_public_probe")
SHA = "b" * 40
PAYLOAD = json.dumps({"fixture": "R3B", "sha": SHA}, sort_keys=True, separators=(",", ":"))
GOV_DIGEST = hashlib.sha256(PAYLOAD.encode("ascii")).hexdigest()
DIGEST = hashlib.sha256(("vorneq.deploy.evidence.v1|" + PAYLOAD).encode("ascii")).hexdigest()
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
                    "observed_at,source,canonical_json,ingested_by,governance_digest) "
                    "VALUES (%s,'image-worker','lab',%s,clock_timestamp(),'synthetic-lab',%s,session_user,%s)",
                    (DIGEST, SHA, PAYLOAD, GOV_DIGEST))
        for auth, comment in ((AUTH, 1), (AUTH2, 2)):
            cur.execute("INSERT INTO vdeploy.authorization(auth_id,owner_comment_id,owner_actor,service_key,"
                        "environment,sha,evidence_digest,issued_at,expires_at,epoch_id) "
                        "VALUES (%s,%s,'13640226','image-worker','lab',%s,%s,clock_timestamp(),"
                        "clock_timestamp()+interval '10 minutes',%s)", (auth, comment, SHA, DIGEST, EPOCH))
        cur.execute("INSERT INTO vdeploy.operation(op_id,epoch_id,generation,auth_id,service_key,"
                    "environment,sha,evidence_digest,state) VALUES (%s,%s,1,%s,"
                    "'image-worker','lab',%s,%s,'ADMITTED')", (OP, EPOCH, AUTH, SHA, DIGEST))
        for previous, reason in ((None,"fixture first | field"), ("ADMITTED","fixture second")):
            cur.execute("SELECT vdeploy._append_event(%s,%s,'ADMITTED','SYNTHETIC_FIXTURE',%s,%s)",
                        (OP, previous, reason, DIGEST))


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
                    and binding["governance_digest"] == GOV_DIGEST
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
        require(cur.fetchone() == ("R3B_SCHEMA_REVISION_2", False, False), "GATE_OPEN")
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


def check_revision2():
    with connection("postgres") as cur:
        cur.execute("SELECT system_identifier FROM pg_control_system()")
        system_id = cur.fetchone()[0]
        cur.execute("SELECT event_hash FROM vdeploy.operation_event WHERE op_id=%s ORDER BY seq DESC LIMIT 1", (OP,))
        expected_head = cur.fetchone()[0]
        cur.execute("SELECT stage FROM vdeploy.stage")
        require(cur.fetchone() == ("R3-B",), "STAGE_IDENTITY")
        cur.execute("SELECT pg_has_role('vdeploy_owner','pg_read_all_stats','MEMBER')")
        require(cur.fetchone() == (False,), "OWNER_BROAD_STATS_PRIVILEGE")
        cur.execute("SELECT evidence_digest, governance_digest, canonical_json FROM vdeploy.evidence")
        require(cur.fetchone() == (DIGEST, GOV_DIGEST, PAYLOAD), "DUAL_DIGEST_READBACK")
    args = [OP, AUTH, EPOCH, "image-worker", "lab", SHA, DIGEST, GOV_DIGEST, 1, system_id]
    call = "SELECT * FROM vdeploy.inspect_lab_receipt(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    with connection("vdeploy_reader") as cur:
        cur.execute("SET LOCAL search_path=public,pg_temp")
        cur.execute(call, args)
        require(cur.fetchone() == ("LAB_SCHEMA_RECEIPT_MATCH", 4, expected_head), "RECEIPT_READBACK")
        replacements = {
            0: (str(uuid.uuid4()), "HOLD_UNKNOWN"),
            1: (AUTH2, "HOLD_BINDING_MISMATCH"),
            2: (OTHER_EPOCH, "HOLD_AUTHORITY_IDENTITY"),
            3: ("other-worker", "HOLD_BINDING_MISMATCH"),
            4: ("production", "HOLD_BINDING_MISMATCH"),
            5: ("c"*40, "HOLD_BINDING_MISMATCH"),
            6: ("d"*64, "HOLD_BINDING_MISMATCH"),
            7: ("e"*64, "HOLD_BINDING_MISMATCH"),
            8: (2, "HOLD_BINDING_MISMATCH"),
            9: (system_id-1, "HOLD_DATABASE_IDENTITY"),
        }
        for index, (value, status) in replacements.items():
            changed = list(args)
            changed[index] = value
            cur.execute(call, changed)
            require(cur.fetchone() == (status,None,None), "READBACK_BINDING_" + str(index))
    for role in ROLES:
        if role != "vdeploy_reader":
            denied(role, call, args)
    for statement in (
        "UPDATE vdeploy.stage SET stage='R2-E'",
        "UPDATE vdeploy.authority_epoch SET db_system_identifier=1",
        "UPDATE vdeploy.service SET provider_service_id='synthetic-replaced'",
        "TRUNCATE vdeploy.stage",
    ):
        denied("postgres", statement, owner_fixture=True)
    # Even owner-invoked legacy bodies must be fail-closed, independently of ACL.
    for statement, params in (
        ("SELECT vdeploy.ingest_evidence('image-worker','lab',%s,clock_timestamp(),'{}')", (SHA,)),
        ("SELECT vdeploy.admit(%s,%s)", (OP, AUTH)),
        ("SELECT vdeploy.operation_outcome(%s,%s)", (OP, AUTH)),
        ("SELECT vdeploy.transition(%s,1,'ADMITTED','SEND_INTENT','denied')", (OP,)),
        ("SELECT vdeploy.ingest_revocation(%s,9,clock_timestamp())", (AUTH,)),
        ("SELECT vdeploy.ingest_authorization(%s,9,'13640226','image-worker','lab',%s,%s,clock_timestamp(),clock_timestamp()+interval '10 minutes')", (AUTH, SHA, DIGEST)),
    ):
        try:
            with connection("postgres") as cur:
                cur.execute("SET LOCAL ROLE vdeploy_owner")
                cur.execute(statement, params)
        except psycopg2.Error as exc:
            require("R3B_LEGACY_DISABLED" in str(exc), "LEGACY_BODY_NOT_HARD_DISABLED")
        else:
            raise AssertionError("LEGACY_BODY_ALLOWED")
    print("R3B_PASS_EXACT_RECEIPT_READBACK_STAGE_DB_IDENTITY_DUAL_DIGEST", flush=True)


def check_observed_lock_timeout():
    pid_queue = Queue()

    def blocked_append():
        try:
            with connection("postgres") as cur:
                cur.execute("SET LOCAL ROLE vdeploy_owner")
                cur.execute("SET LOCAL lock_timeout='3s'")
                cur.execute("SELECT pg_backend_pid()")
                pid_queue.put(cur.fetchone()[0])
                cur.execute("SELECT vdeploy._append_event(%s,'ADMITTED','ADMITTED','SYNTHETIC_FIXTURE','must timeout',%s)", (OP,DIGEST))
        except psycopg2.Error as exc:
            return exc.pgcode
        raise AssertionError("LOCK_TIMEOUT_NOT_ENFORCED")
    with connection("postgres") as holder, ThreadPoolExecutor(max_workers=1) as pool:
        holder.execute("SELECT op_id FROM vdeploy.operation WHERE op_id=%s FOR UPDATE", (OP,))
        f=pool.submit(blocked_append)
        pid=pid_queue.get(timeout=5)
        deadline=time.monotonic()+2
        observed=False
        while time.monotonic()<deadline:
            holder.execute("SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s))",(pid,))
            if holder.fetchone()==(True,):
                observed=True
                break
            time.sleep(.02)
        require(observed,"LOCK_WAIT_NOT_OBSERVED")
        require(f.result(timeout=6)=="55P03","LOCK_TIMEOUT_SQLSTATE")
        holder.execute("SELECT count(*) FROM vdeploy.operation_event WHERE op_id=%s", (OP,))
        require(holder.fetchone()==(4,), "TIMED_OUT_APPEND_PERSISTED")
    print("R3B_PASS_OBSERVED_BOUNDED_LOCK_TIMEOUT_NO_MUTATION", flush=True)


def check_digest_constraints():
    for constraint in ("evidence_governance_digest_binding", "evidence_native_digest_binding"):
        payload = json.dumps({"negative": constraint}, separators=(",", ":"), sort_keys=True)
        gov = hashlib.sha256(payload.encode("ascii")).hexdigest()
        native = hashlib.sha256(("vorneq.deploy.evidence.v1|" + payload).encode("ascii")).hexdigest()
        if constraint == "evidence_governance_digest_binding":
            gov = "f"*64
        else:
            native = "f"*64
        try:
            with connection("postgres") as cur:
                cur.execute("SET LOCAL ROLE vdeploy_owner")
                cur.execute("INSERT INTO vdeploy.evidence(evidence_digest,service_key,environment,sha,"
                            "observed_at,source,canonical_json,ingested_by,governance_digest) "
                            "VALUES (%s,'image-worker','lab',%s,clock_timestamp(),'synthetic-lab',%s,session_user,%s)",
                            (native,SHA,payload,gov))
        except psycopg2.IntegrityError as exc:
            require(exc.diag.constraint_name == constraint, "WRONG_DIGEST_CONSTRAINT")
        else:
            raise AssertionError("DIGEST_CHECK_BYPASSED")
    try:
        with connection("postgres") as cur:
            cur.execute("SET LOCAL ROLE vdeploy_owner")
            cur.execute("INSERT INTO vdeploy.authorization(auth_id,owner_comment_id,owner_actor,service_key,"
                        "environment,sha,evidence_digest,issued_at,expires_at,epoch_id) VALUES "
                        "('R3b.not_owner',99,'impostor','image-worker','lab',%s,%s,clock_timestamp(),"
                        "clock_timestamp()+interval '10 minutes',%s)", (SHA,DIGEST,EPOCH))
    except psycopg2.IntegrityError as exc:
        require(exc.diag.constraint_name == "r3b_owner_actor_exact", "WRONG_OWNER_CONSTRAINT")
    else:
        raise AssertionError("OWNER_CONSTRAINT_BYPASSED")
    print("R3B_PASS_BOTH_DIGESTS_AND_OWNER_NEGATIVE_CONSTRAINTS", flush=True)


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
    check_revision2()
    check_digest_constraints()
    check_observed_lock_timeout()
    print("R3B_SCHEMA_ONLY_PASS_LIVE_TRIGGER_DISABLED_ADMISSION_DISABLED", flush=True)


if __name__ == "__main__":
    main()
