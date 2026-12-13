"""Durable transfer orchestration; database authority is supplied explicitly.

No database credentials, DDL, test imports, subprocess exits, or runtime
activation are implemented here. A qualified adapter must enforce database
identity, durable transactions, immutable receipts and restricted writes.
"""
import uuid


class TransferHold(Exception):
    """Fail closed without releasing source allocation or activating destination."""


def require(condition, reason):
    if not condition:
        raise TransferHold(reason)


def validate_request(request):
    require(set(request) == {"transfer", "source", "destination", "environment", "allowance"},
            "REQUEST_FIELDS")
    try:
        for key in ("transfer", "source", "destination"):
            require(str(uuid.UUID(request[key])) == request[key], "REQUEST_UUID")
    except (ValueError, TypeError, AttributeError):
        raise TransferHold("REQUEST_UUID") from None
    require(request["source"] != request["destination"] and request["environment"] == "production"
            and type(request["allowance"]) is int and request["allowance"] > 0, "REQUEST_SCOPE")


def run_transfer(src, dst, request, backend, checkpoint=None):
    """Run the scoped text-transfer protocol, leaving both accounts frozen.

    Adapter transactions must be top-level and durable; the source lock is held
    over the destination transaction. A receipt is verified again on retries.
    No successful result is emitted before acknowledgement commits.
    """
    request = dict(request)
    validate_request(request)
    if checkpoint is None:
        def checkpoint(_point):
            pass
    with src:
        src_id = backend.identity(src, backend.SOURCE_DB)
    with dst:
        dst_id = backend.identity(dst, backend.DEST_DB)
    require(src_id["oid"] != dst_id["oid"] and src_id["cluster"] == dst_id["cluster"],
            "DATABASE_PAIR_IDENTITY")
    ids = {"source": src_id, "destination": dst_id}
    note = "allocation:" + request["environment"] + ":" + request["destination"]
    with src:
        pk, payload = backend.source_snapshot(src, request, ids)
        marker = [(pk, note, request["allowance"])]
        row = backend.intent_row(src, request)
        if row is None:
            require(backend.source_markers(src, pk) == [], "UNBOUND_SOURCE_ALLOCATION")
            seal = backend.digest(payload)
            backend.prepare_intent(src, request, payload, seal, marker[0])
        else:
            backend.verify_intent(row, request, payload)
        require(backend.source_markers(src, pk) == marker, "SOURCE_MARKER_BINDING")
        checkpoint("before_source_commit")
    checkpoint("after_source_commit")

    with src:
        pk, payload = backend.source_snapshot(src, request, ids)
        seal, state = backend.verify_intent(backend.intent_row(src, request), request, payload)
        require(backend.source_markers(src, pk) == [(pk, note, request["allowance"])],
                "SOURCE_MARKER_BINDING")
        with dst:
            backend.lock_destination(dst)
            backend.copy_or_verify(dst, payload, seal, state)
            checkpoint("before_destination_commit")
        checkpoint("after_destination_commit")
        if state == "prepared":
            backend.mark_completed(src, request)
        require(backend.verify_intent(backend.intent_row(src, request), request, payload)
                == (seal, "completed"), "ACK_READBACK")
        checkpoint("before_ack_commit")
    checkpoint("after_ack_commit")
    return seal
