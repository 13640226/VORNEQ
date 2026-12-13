"""Synthetic-only exact rollback adapter, two disposable native PG databases."""
import hashlib
import json
import sys
from contextlib import closing

from psycopg2.extras import Json

from apps.ai_ledger.durable_rollback import run_rollback
from apps.ai_ledger.durable_transfer import TransferHold, require
from apps.ai_ledger.tests import recovery28c_transfer_lab as transfer

SOURCE_DB, DEST_DB = transfer.SOURCE_DB, transfer.DEST_DB
A, R, X, I = transfer.A, transfer.R, transfer.X, transfer.I
INTENT, RECEIPT = transfer.INTENT, transfer.RECEIPT
ROLLBACK = "public.r28d_rollback_receipt"
query, scalar, identity = transfer.query, transfer.scalar, transfer.identity


def lock_source(src):
    # Synthetic superuser adapter only. Prevent any concurrent row/table
    # mutation of the inspected scope during the source booking transaction.
    tables = [A, R, X, I, INTENT, ROLLBACK]
    tables += ["public." + name for name in transfer.PROVIDER_TABLES]
    query(src, "LOCK TABLE " + ",".join(tables) + " IN SHARE ROW EXCLUSIVE MODE")


def lock_local(dst):
    query(dst, "LOCK TABLE " + ",".join([A, R, X, I, RECEIPT]) +
          " IN SHARE ROW EXCLUSIVE MODE")
    # The scoped test fixture has no local provider tables. Reject their
    # presence rather than assume they are empty or silently omit them.
    for table in transfer.PROVIDER_TABLES:
        require(scalar(dst, "SELECT to_regclass(%s)", ["public." + table]) is None,
                "ROLLBACK_LOCAL_PROVIDER_SCOPE")


def seal_plan(plan):
    return hashlib.sha256(("vorneq-r28d-rollback-v1:" + transfer.canonical(plan)).encode()).hexdigest()


def inspect_rollback(src, dst, request, ids):
    source_pk, source = transfer.account(src, request["source"], lock=True)
    require(scalar(src, f"SELECT count(*) FROM {A}") == 1, "ROLLBACK_SOURCE_INVENTORY")
    row = transfer.intent_row(src, request)
    require(row is not None, "ROLLBACK_TRANSFER_MISSING")
    transfer_id, original_seal, original, state = row
    binding = original["request"]
    require(transfer_id == request["transfer"] and state == "completed"
            and all(binding[key] == request[key] for key in request)
            and original["source_pk"] == source_pk and original["databases"] == ids
            and transfer.digest(original) == original_seal, "ROLLBACK_TRANSFER_BINDING")
    require(original["account"]["consumed_before_micro"] == 0, "ROLLBACK_SOURCE_SCOPE")
    normalized_source = dict(source, consumed_before_micro=0)
    require(normalized_source == original["account"] and source["emergency_stop"]
            and source["allowed_environments"] == "", "ROLLBACK_SOURCE_POLICY")
    require(transfer.history(src, source_pk) == original["rows"]
            and scalar(src, f"SELECT count(*) FROM {R}") == len(original["rows"]),
            "ROLLBACK_SOURCE_HISTORY")
    require(all(scalar(src, f"SELECT count(*) FROM {table}") == 0
                for table in (I, *("public." + name for name in transfer.PROVIDER_TABLES))),
            "ROLLBACK_SOURCE_NON_TEXT")
    receipts = query(dst, f"SELECT transfer_id::text,digest,destination_ledger::text FROM {RECEIPT}")
    require(receipts == [(request["transfer"], original_seal, request["destination"])],
            "ROLLBACK_DESTINATION_RECEIPT")
    local_pk, local = transfer.account(dst, request["destination"], lock=True)
    require(scalar(dst, f"SELECT count(*) FROM {A}") == 1, "ROLLBACK_LOCAL_INVENTORY")
    expected = transfer.destination_policy(original)
    require(dict(local, finalized_micro=expected["finalized_micro"]) == expected,
            "ROLLBACK_LOCAL_POLICY")
    require(all(scalar(dst, f"SELECT count(*) FROM {table}") == 0 for table in (X, I)),
            "ROLLBACK_LOCAL_NON_TEXT")
    local_rows = transfer.history(dst, local_pk)
    require(scalar(dst, f"SELECT count(*) FROM {R}") == len(local_rows), "ROLLBACK_LOCAL_INVENTORY")
    before = {item[0]: item for item in original["rows"]}
    current = {item[0]: item for item in local_rows}
    require(len(before) == len(original["rows"]) and len(current) == len(local_rows)
            and all(current.get(key) == value for key, value in before.items()),
            "ROLLBACK_BASELINE_HISTORY")
    require(all(item[1] == request["environment"] and item[9] == "finalized"
                and type(item[6]) is int and type(item[5]) is int
                and 0 <= item[6] <= item[5] and item[5] > 0 for item in local_rows),
            "ROLLBACK_LOCAL_ROW_SHAPE")
    new_rows = [item for item in local_rows if item[0] not in before]
    amount = sum(item[6] for item in new_rows)
    require(sum(item[6] for item in local_rows) == local["finalized_micro"]
            and local["finalized_micro"] <= local["total_allowance_micro"],
            "ROLLBACK_LOCAL_CONSERVATION")
    require(amount <= binding["allowance"] - original["account"]["finalized_micro"]
            and original["account"]["finalized_micro"] + amount <=
            source["total_allowance_micro"] - source["safety_reserve_micro"],
            "ROLLBACK_CAP")
    plan = {"request": request, "databases": ids, "source_pk": source_pk,
            "transfer_digest": original_seal, "destination_policy": local,
            "new_rows": new_rows, "amount_micro": amount}
    seal = seal_plan(plan)
    stored = query(src, f"SELECT transfer_id::text,digest,payload,amount_micro FROM {ROLLBACK}")
    require(not stored or stored == [(request["transfer"], seal, plan, amount)],
            "ROLLBACK_RECEIPT_CONFLICT")
    booked = bool(stored)
    expected_markers = [(source_pk, "allocation:production:" + request["destination"], binding["allowance"])]
    if booked and amount:
        expected_markers.append((source_pk, "rollback:production:" + request["destination"], amount))
    require(sorted(transfer.source_markers(src, source_pk)) == sorted(expected_markers),
            "ROLLBACK_MARKER_BINDING")
    require(source["consumed_before_micro"] == (amount if booked else 0), "ROLLBACK_SOURCE_CONSERVATION")
    return plan, seal, booked


def book_rollback(src, request, plan, seal):
    amount, pk = plan["amount_micro"], plan["source_pk"]
    if amount:
        query(src, f"INSERT INTO {X}(account_id,note,amount_micro,recorded_at)"
              " VALUES (%s,%s,%s,clock_timestamp())",
              [pk, "rollback:production:" + request["destination"], amount])
        query(src, f"UPDATE {A} SET consumed_before_micro=%s WHERE id=%s AND consumed_before_micro=0",
              [amount, pk])
    query(src, f"INSERT INTO {ROLLBACK}(transfer_id,digest,payload,amount_micro) VALUES (%s,%s,%s,%s)",
          [request["transfer"], seal, Json(plan), amount])


def main():
    transfer.process_guard()
    data = json.load(sys.stdin)
    crash = data.get("crash")
    require(crash is None or crash in ("before_source_commit", "after_source_commit"),
            "UNKNOWN_CRASH_POINT")
    with closing(transfer.connect(data["source"], SOURCE_DB)) as src:
        with closing(transfer.connect(data["destination"], DEST_DB)) as dst:
            result = run_rollback(src, dst, data["request"], sys.modules[__name__], True,
                                  checkpoint=lambda point: transfer.checkpoint(point, crash))
    print("ROLLBACK " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except TransferHold as exc:
        print("HOLD " + str(exc), flush=True)
        sys.exit(2)
    except Exception as exc:
        print("LAB_ERROR " + type(exc).__name__ + " " + str(getattr(exc, "pgcode", "")), file=sys.stderr)
        sys.exit(1)
