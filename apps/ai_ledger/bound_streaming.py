"""One-time offline stream dispatch through the durable PostgreSQL receipt.

No live HTTP transport; no caller-supplied iterator/callback; no partial text
or result is returned until the terminal receipt has been settled.
"""
from apps.ai_core.providers import claude_streaming
from . import bound_ledger
from .models import ProviderBoundReservation


def dispatch_fixture(plan, *, account_id, request_id, actor_id, transcript):
    claude_streaming.require_stream(plan)
    kwargs = dict(account_id=account_id, request_id=request_id, actor_id=actor_id)
    # Durable consume BEFORE interpreting any incoming fixture bytes.
    bound_ledger._consume(plan, **kwargs)
    try:
        result = claude_streaming.decode_fixture(plan, transcript)
    except BaseException:
        bound_ledger._settle(plan, usage=None, **kwargs)
        raise
    if bound_ledger._settle(plan, usage=result.usage, **kwargs) != ProviderBoundReservation.FINALIZED:
        raise bound_ledger.BindingRefused("stream receipt not finalized")
    return result
