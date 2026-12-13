"""RECOVERY-28C synthetic-only transfer protocol, never imported by runtime.

Two independent PostgreSQL transactions; monotonic source intent and destination
receipt. No distributed atomicity or production authorization is asserted.
"""
import hashlib
import ipaddress
import json
import os
import sys
import uuid
from contextlib import closing

import psycopg2
from psycopg2.extras import Json

SOURCE_DB = "test_vorneq_ai_ledger"
DEST_DB = "test_vorneq"
A = "public.ai_ledger_budgetaccount"
R = "public.ai_ledger_budgetreservation"
X = "public.ai_ledger_externalusagerecord"
I = "public.ai_ledger_productionimageusage"
INTENT = "public.r28c_source_intent"
RECEIPT = "public.r28c_destination_receipt"
ACCOUNT_FIELDS = ("ledger_id", "currency", "total_allowance_micro", "safety_reserve_micro",
                  "consumed_before_micro", "reserved_micro", "finalized_micro", "uncertain_micro",
                  "emergency_stop", "model_id", "input_price_micro_per_mtok",
                  "output_price_micro_per_mtok", "allowed_environments")
ROW_FIELDS = ("id", "environment", "service_id", "git_sha", "actor_id", "reserved_micro",
              "observed_micro", "input_tokens", "output_tokens", "status", "outcome",
              "created_at", "settled_at")
PROVIDER_TABLES = ("ai_ledger_providertariff", "ai_ledger_providerbudgetaccount",
                   "ai_ledger_providerboundreservation")
CRASH_POINTS = ("before_source_commit", "after_source_commit", "before_destination_commit",
                "after_destination_commit", "before_ack_commit", "after_ack_commit")


class Hold(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def digest(payload):
    return hashlib.sha256(("vorneq-r28c-intent-v1:" + canonical(payload)).encode()).hexdigest()


def query(conn, sql, args=()):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() if cur.description else []


def scalar(conn, sql, args=()):
    return query(conn, sql, args)[0][0]


def checkpoint(point, requested):
    if requested == point:
        # Child process only: abrupt exit, no finally, no graceful DB close.
        os._exit(73)


def process_guard():
    require(os.environ.get("VORNEQ_QUARANTINE_CI_DB_TEST_MODE") ==
            "DISPOSABLE_DJANGO_TEST_ONLY", "DISPOSABLE_MARKER")
    require(not any(k.startswith("RENDER_") for k in os.environ), "RENDER_FORBIDDEN")
    require(not os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL"), "LIVE_LEDGER_URL_FORBIDDEN")


def connect(cfg, expected):
    require(cfg["HOST"] == "postgres" and cfg["NAME"] == expected
            and cfg["USER"] == "vorneq", "CONNECTION_IDENTITY")
    require(str(cfg.get("PORT") or 5432) == "5432", "PORT_IDENTITY")
    return psycopg2.connect(host="postgres", port=5432, dbname=expected, user="vorneq",
                            password=cfg.get("PASSWORD", ""), connect_timeout=5,
                            options="-c statement_timeout=5000 -c lock_timeout=3000 -c timezone=UTC")


def identity(conn, expected):
    row = query(conn, "SELECT current_database(), session_user, current_user, "
                "host(inet_server_addr()), current_setting('server_version_num'), "
                "current_setting('fsync'), current_setting('synchronous_commit'), "
                "pg_is_in_recovery(), (SELECT oid::text FROM pg_database "
                "WHERE datname=current_database()), "
                "(SELECT system_identifier::text FROM pg_control_system())")[0]
    db, session, role, address, version, fsync, sync, replica, oid, cluster = row
    require((db, session, role) == (expected, "vorneq", "vorneq"), "DATABASE_IDENTITY")
    ip = ipaddress.ip_address(address)
    require(ip.is_private and not ip.is_loopback, "NETWORK_IDENTITY")
    require(int(version) // 10000 in (16, 18), "VERSION")
    require((fsync, sync, replica) == ("on", "on", False), "DURABILITY")
    require(scalar(conn, "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"),
            "DISPOSABLE_SUPERUSER_REQUIRED")
    return {"database": db, "oid": oid, "cluster": cluster}


def account(conn, ledger, lock=False):
    found = query(conn, f"SELECT id,{','.join(ACCOUNT_FIELDS)} FROM {A} WHERE ledger_id=%s" +
                  (" FOR UPDATE" if lock else ""), [ledger])
    require(len(found) == 1, "ACCOUNT_IDENTITY")
    pk, *values = found[0]
    return pk, json.loads(canonical(dict(zip(ACCOUNT_FIELDS, values))))


def history(conn, pk):
    rows = query(conn, f"SELECT {','.join(ROW_FIELDS)} FROM {R} "
                 "WHERE account_id=%s ORDER BY id", [pk])
    return json.loads(canonical(rows))


def source_snapshot(conn, request, ids):
    pk, acc = account(conn, request["source"], lock=True)
    require(scalar(conn, f"SELECT count(*) FROM {A}") == 1, "SOURCE_ACCOUNT_INVENTORY")
    require(acc["emergency_stop"] and acc["allowed_environments"] == "", "SOURCE_NOT_FROZEN")
    require(acc["reserved_micro"] == acc["uncertain_micro"] == acc["consumed_before_micro"] == 0,
            "SOURCE_BALANCE_OR_SCOPE")
    for table in (I, *("public." + name for name in PROVIDER_TABLES)):
        require(scalar(conn, f"SELECT count(*) FROM {table}") == 0, "NON_TEXT_SCOPE")
    rows = history(conn, pk)
    require(all(row[1] == request["environment"] and row[9] == "finalized"
                and type(row[6]) is int and row[6] >= 0 for row in rows), "SOURCE_HISTORY_SCOPE")
    require(sum(row[6] for row in rows) == acc["finalized_micro"], "SOURCE_CONSERVATION")
    cap = acc["total_allowance_micro"] - acc["safety_reserve_micro"]
    require(acc["finalized_micro"] <= request["allowance"] <= cap, "SOURCE_CAP")
    # Include source account PK, ledger identity, both database identities, exact
    # history, semantic account policy and the entire immutable request.
    return pk, {"request": request, "databases": ids, "source_pk": pk, "account": acc, "rows": rows}


def source_markers(conn, pk):
    return query(conn, f"SELECT account_id,note,amount_micro FROM {X} ORDER BY id")


def intent_row(conn, request):
    rows = query(conn, f"SELECT transfer_id::text,digest,payload,state FROM {INTENT} "
                 "WHERE source_ledger=%s AND environment=%s FOR UPDATE",
                 [request["source"], request["environment"]])
    require(len(rows) <= 1, "INTENT_DUPLICATE")
    return rows[0] if rows else None


def verify_intent(row, request, payload):
    require(row is not None, "INTENT_MISSING")
    transfer, seal, stored, state = row
    require(transfer == request["transfer"] and stored == payload and seal == digest(payload),
            "INTENT_BINDING_OR_SOURCE_DRIFT")
    require(state in ("prepared", "completed"), "INTENT_STATE")
    return seal, state


def destination_policy(payload):
    request = payload["request"]
    a = payload["account"]
    return dict(ledger_id=request["destination"], currency=a["currency"],
                total_allowance_micro=request["allowance"], safety_reserve_micro=0,
                consumed_before_micro=0, reserved_micro=0, finalized_micro=a["finalized_micro"],
                uncertain_micro=0, emergency_stop=True, model_id=a["model_id"],
                input_price_micro_per_mtok=a["input_price_micro_per_mtok"],
                output_price_micro_per_mtok=a["output_price_micro_per_mtok"],
                allowed_environments=request["environment"])


def verify_destination(conn, payload):
    want = destination_policy(payload)
    pk, actual = account(conn, want["ledger_id"], lock=True)
    require(actual == want and scalar(conn, f"SELECT count(*) FROM {A}") == 1,
            "DESTINATION_POLICY_DRIFT")
    require(history(conn, pk) == payload["rows"], "DESTINATION_HISTORY_DRIFT")
    require(scalar(conn, f"SELECT count(*) FROM {R}") == len(payload["rows"]),
            "DESTINATION_EXTRA_HISTORY")
    require(all(scalar(conn, f"SELECT count(*) FROM {table}") == 0 for table in (X, I)),
            "DESTINATION_EXTRA_USAGE")


def copy_or_verify(conn, payload, seal, state):
    request = payload["request"]
    receipts = query(conn, f"SELECT transfer_id::text,digest,destination_ledger::text FROM {RECEIPT}")
    expected = (request["transfer"], seal, request["destination"])
    if receipts:
        require(receipts == [expected], "DESTINATION_RECEIPT_MISMATCH")
        verify_destination(conn, payload)
        return
    require(state == "prepared", "COMPLETED_RECEIPT_MISSING")
    require(all(scalar(conn, f"SELECT count(*) FROM {table}") == 0
                for table in (A, R, X, I)), "DESTINATION_COLLISION")
    policy = destination_policy(payload)
    fields = ACCOUNT_FIELDS
    pk = scalar(conn, f"INSERT INTO {A} ({','.join(fields)},updated_at) VALUES "
                f"({','.join(['%s'] * len(fields))},clock_timestamp()) RETURNING id",
                [policy[f] for f in fields])
    for row in payload["rows"]:
        query(conn, f"INSERT INTO {R} ({','.join(ROW_FIELDS)},account_id) VALUES "
              f"({','.join(['%s'] * (len(ROW_FIELDS) + 1))})", [*row, pk])
    query(conn, f"INSERT INTO {RECEIPT}(transfer_id,digest,destination_ledger) VALUES (%s,%s,%s)",
          expected)
    verify_destination(conn, payload)


def transfer(src, dst, request, crash):
    require(set(request) == {"transfer", "source", "destination", "environment", "allowance"},
            "REQUEST_FIELDS")
    for key in ("transfer", "source", "destination"):
        require(str(uuid.UUID(request[key])) == request[key], "REQUEST_UUID")
    require(request["source"] != request["destination"] and request["environment"] == "production"
            and type(request["allowance"]) is int and request["allowance"] > 0, "REQUEST_SCOPE")
    with src:
        src_id = identity(src, SOURCE_DB)
    with dst:
        dst_id = identity(dst, DEST_DB)
    require(src_id["oid"] != dst_id["oid"] and src_id["cluster"] == dst_id["cluster"],
            "DATABASE_PAIR_IDENTITY")
    ids = {"source": src_id, "destination": dst_id}
    note = "allocation:" + request["environment"] + ":" + request["destination"]
    with src:
        pk, payload = source_snapshot(src, request, ids)
        marker = [(pk, note, request["allowance"])]
        row = intent_row(src, request)
        if row is None:
            require(source_markers(src, pk) == [], "UNBOUND_SOURCE_ALLOCATION")
            seal = digest(payload)
            query(src, f"INSERT INTO {INTENT}(transfer_id,source_ledger,environment,destination_ledger,"
                  "digest,payload,state) VALUES (%s,%s,%s,%s,%s,%s,'prepared')",
                  [request["transfer"], request["source"], request["environment"],
                   request["destination"], seal, Json(payload)])
            query(src, f"INSERT INTO {X}(account_id,note,amount_micro,recorded_at) "
                  "VALUES (%s,%s,%s,clock_timestamp())", marker[0])
        else:
            verify_intent(row, request, payload)
        require(source_markers(src, pk) == marker, "SOURCE_MARKER_BINDING")
        checkpoint("before_source_commit", crash)
    checkpoint("after_source_commit", crash)

    # Reacquire the source account lock and compare the durable intent. All
    # cooperating retries take source then destination locks in this order.
    # A destination commit cannot be undone by failure to acknowledge at source.
    with src:
        pk, payload = source_snapshot(src, request, ids)
        seal, state = verify_intent(intent_row(src, request), request, payload)
        require(source_markers(src, pk) == [(pk, note, request["allowance"])], "SOURCE_MARKER_BINDING")
        with dst:
            # Serializes destination receipt admission, including an empty table.
            query(dst, f"LOCK TABLE {RECEIPT} IN SHARE ROW EXCLUSIVE MODE")
            copy_or_verify(dst, payload, seal, state)
            checkpoint("before_destination_commit", crash)
        checkpoint("after_destination_commit", crash)
        if state == "prepared":
            query(src, f"UPDATE {INTENT} SET state='completed' WHERE transfer_id=%s AND state='prepared'",
                  [request["transfer"]])
        require(verify_intent(intent_row(src, request), request, payload) == (seal, "completed"),
                "ACK_READBACK")
        checkpoint("before_ack_commit", crash)
    checkpoint("after_ack_commit", crash)
    return seal


def main():
    process_guard()
    data = json.load(sys.stdin)
    crash = data.get("crash")
    require(crash is None or crash in CRASH_POINTS, "UNKNOWN_CRASH_POINT")
    with closing(connect(data["source"], SOURCE_DB)) as src:
        with closing(connect(data["destination"], DEST_DB)) as dst:
            print("COMPLETED " + transfer(src, dst, data["request"], crash), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Hold as exc:
        print("HOLD " + str(exc), flush=True)
        sys.exit(2)
    except Exception as exc:
        # Never log connection parameters or raw database exception text.
        print("LAB_ERROR " + type(exc).__name__ + " " + str(getattr(exc, "pgcode", "")), file=sys.stderr)
        sys.exit(1)
