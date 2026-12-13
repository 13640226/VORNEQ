"""Durable rollback orchestration. Authority and DB access are explicit.

A rollback records actual additional costs; it does not release an allocation,
reactivate an account, change routing, or assert distributed atomicity.
"""
import uuid

from apps.ai_ledger.durable_transfer import TransferHold, require


def validate_rollback(request):
    require(set(request) == {"transfer", "source", "destination", "environment"},
            "ROLLBACK_REQUEST_FIELDS")
    try:
        for key in ("transfer", "source", "destination"):
            require(str(uuid.UUID(request[key])) == request[key], "ROLLBACK_REQUEST_UUID")
    except (ValueError, TypeError, AttributeError):
        raise TransferHold("ROLLBACK_REQUEST_UUID") from None
    require(request["source"] != request["destination"] and request["environment"] == "production",
            "ROLLBACK_SCOPE")


def run_rollback(src, dst, request, backend, confirm, checkpoint=None):
    """Lock and validate both frozen histories; book once and verify readback.

    Adapter transactions must be durable and top-level. Acquire source locks
    first; retain destination locks through source commit. The destination is
    never written by this coordinator. A lost source acknowledgement is
    resolved by exact receipt/payload comparison, never by amount alone.
    """
    request = dict(request)
    validate_rollback(request)
    require(type(confirm) is bool, "ROLLBACK_CONFIRM_TYPE")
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
    with dst:
        with src:
            backend.lock_source(src)
            backend.lock_local(dst)
            plan, seal, booked = backend.inspect_rollback(src, dst, request, ids)
            if confirm and not booked:
                backend.book_rollback(src, request, plan, seal)
                require(backend.inspect_rollback(src, dst, request, ids) == (plan, seal, True),
                        "ROLLBACK_READBACK")
            checkpoint("before_source_commit")
        checkpoint("after_source_commit")
    return {"digest": seal, "amount_micro": plan["amount_micro"],
            "state": ("already_booked" if booked else "booked" if confirm else "planned"),
            "accounts_frozen": True, "allocation_retained": True}
