"""Pure FIN12 job state machine (MM-01-FIX). No database, no ledger writes.

Financial authorization precedes dispatch: a reservation exists before the
dispatch intent. After ``DISPATCH_INTENT`` a lost connection is ``UNCERTAIN``:
there is no automatic release, no re-dispatch and no cancellation. Only signed
provider evidence (terminal receipt or proof of non-execution) or a recovery
grant moves it on. A quarantined result is settled but never published.
"""
from enum import Enum
from types import MappingProxyType

from .errors import TransitionDenied


class S(str, Enum):
    VALIDATED = "validated"
    RIGHTS_OK = "rights_ok"
    RESOLVED = "resolved"
    TARIFF_PINNED = "tariff_pinned"
    QUOTED = "quoted"
    RESERVED = "reserved"
    QUEUED = "queued"
    CLAIMED = "claimed"
    DISPATCH_INTENT = "dispatch_intent"
    DISPATCHED = "dispatched"
    RESULT_RECEIVED = "result_received"
    RESULT_VALID = "result_valid"
    SETTLED = "settled"
    PUBLISHED_PRIVATE = "published_private"
    QUARANTINED_RESULT = "quarantined_result"
    SETTLED_WITHHELD = "settled_withheld"
    FAILED_BEFORE_DISPATCH = "failed_before_dispatch"
    CANCELLED_BEFORE_DISPATCH = "cancelled_before_dispatch"
    RELEASED = "released"
    UNCERTAIN = "uncertain"
    RECOVERY_REQUIRED = "recovery_required"
    RECONCILIATION_REQUIRED = "reconciliation_required"
    RECONCILIATION_WITHHELD = "reconciliation_withheld"


class E(str, Enum):
    RIGHTS_PASSED = "rights_passed"
    RESOLVED = "resolved"
    TARIFF_PINNED = "tariff_pinned"
    QUOTED = "quoted"
    RESERVED = "reserved"
    ENQUEUED = "enqueued"
    CLAIMED = "claimed"
    INTENT_RECORDED = "intent_recorded"
    DISPATCH_ACK = "dispatch_ack"
    CONNECTION_LOST = "connection_lost"
    RESULT = "result"
    RESULT_VALID = "result_valid"
    RESULT_INVALID = "result_invalid"
    SETTLE_OK = "settle_ok"
    SETTLE_OVER_RESERVE = "settle_over_reserve"
    RECONCILED = "reconciled"
    PUBLISH = "publish"
    FAIL = "fail"
    CANCEL = "cancel"
    RELEASE = "release"
    SIGNED_TERMINAL_RECEIPT = "signed_terminal_receipt"
    SIGNED_NOT_EXECUTED = "signed_not_executed"
    RECOVERY_GRANT = "recovery_grant"


Fin12State, Fin12Event = S, E

PRE_RESERVATION = frozenset({S.VALIDATED, S.RIGHTS_OK, S.RESOLVED, S.TARIFF_PINNED, S.QUOTED})
RESERVED_PRE_DISPATCH = frozenset({S.RESERVED, S.QUEUED, S.CLAIMED})

_FORWARD = {
    (S.VALIDATED, E.RIGHTS_PASSED): S.RIGHTS_OK,
    (S.RIGHTS_OK, E.RESOLVED): S.RESOLVED,
    (S.RESOLVED, E.TARIFF_PINNED): S.TARIFF_PINNED,
    (S.TARIFF_PINNED, E.QUOTED): S.QUOTED,
    (S.QUOTED, E.RESERVED): S.RESERVED,
    (S.RESERVED, E.ENQUEUED): S.QUEUED,
    (S.QUEUED, E.CLAIMED): S.CLAIMED,
    (S.CLAIMED, E.INTENT_RECORDED): S.DISPATCH_INTENT,
    (S.DISPATCH_INTENT, E.DISPATCH_ACK): S.DISPATCHED,
    (S.DISPATCH_INTENT, E.CONNECTION_LOST): S.UNCERTAIN,
    (S.DISPATCHED, E.RESULT): S.RESULT_RECEIVED,
    (S.DISPATCHED, E.CONNECTION_LOST): S.UNCERTAIN,
    (S.RESULT_RECEIVED, E.RESULT_VALID): S.RESULT_VALID,
    (S.RESULT_RECEIVED, E.RESULT_INVALID): S.QUARANTINED_RESULT,
    (S.RESULT_VALID, E.SETTLE_OK): S.SETTLED,
    (S.RESULT_VALID, E.SETTLE_OVER_RESERVE): S.RECONCILIATION_REQUIRED,
    (S.RECONCILIATION_REQUIRED, E.RECONCILED): S.SETTLED,
    (S.QUARANTINED_RESULT, E.SETTLE_OK): S.SETTLED_WITHHELD,
    (S.QUARANTINED_RESULT, E.SETTLE_OVER_RESERVE): S.RECONCILIATION_WITHHELD,
    (S.RECONCILIATION_WITHHELD, E.RECONCILED): S.SETTLED_WITHHELD,
    (S.SETTLED, E.PUBLISH): S.PUBLISHED_PRIVATE,
    (S.UNCERTAIN, E.SIGNED_TERMINAL_RECEIPT): S.RESULT_RECEIVED,
    (S.UNCERTAIN, E.SIGNED_NOT_EXECUTED): S.RELEASED,
    (S.UNCERTAIN, E.RECOVERY_GRANT): S.RECOVERY_REQUIRED,
    (S.RECOVERY_REQUIRED, E.SIGNED_TERMINAL_RECEIPT): S.RESULT_RECEIVED,
    (S.RECOVERY_REQUIRED, E.SIGNED_NOT_EXECUTED): S.RELEASED,
    (S.FAILED_BEFORE_DISPATCH, E.RELEASE): S.RELEASED,
    (S.CANCELLED_BEFORE_DISPATCH, E.RELEASE): S.RELEASED,
}
def _build_transitions():
    edges = dict(_FORWARD)
    for state in PRE_RESERVATION | RESERVED_PRE_DISPATCH:
        edges[(state, E.FAIL)] = S.FAILED_BEFORE_DISPATCH
        edges[(state, E.CANCEL)] = S.CANCELLED_BEFORE_DISPATCH
    return MappingProxyType(edges)


TRANSITIONS = _build_transitions()

TERMINAL = frozenset({S.PUBLISHED_PRIVATE, S.SETTLED_WITHHELD, S.RELEASED})


def transition(state, event, *, reservation_held=None):
    """Return the next state or raise ``TransitionDenied``.

    ``RELEASE`` after a pre-dispatch failure is only valid when a reservation
    was actually held; the caller states that explicitly.
    """
    if type(state) is not S or type(event) is not E:
        raise TransitionDenied("unknown state or event")
    nxt = TRANSITIONS.get((state, event))
    if nxt is None:
        raise TransitionDenied(f"{state.value} does not accept {event.value}")
    if event is E.RELEASE and reservation_held is not True:
        raise TransitionDenied("release requires a held reservation")
    return nxt


def replay(events, *, start=S.VALIDATED, reservation_held=None):
    state = start
    for event in events:
        state = transition(state, event, reservation_held=reservation_held)
    return state
