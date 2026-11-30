"""Restore-aware fixture dispatch; existing lab paths are NOT live routes."""
from . import bound_ledger as ledger, lab_https_authorization as auth
from . import lab_https_transport as transport
from .restore_witness_lab import RestoreWitness, _guard


def dispatch(plan, *, witness, grant, signature, authority_key, certificate, cancel,
             idle_ms=5000, total_ms=30000):
    _guard()
    if type(witness) is not RestoreWitness:
        raise ledger.BindingRefused("fixture witness required")
    transport._check_limits(cancel,idle_ms,total_ms)
    auth.verify(plan,grant,signature=signature,authority_key=authority_key,certificate=certificate)
    if cancel.is_set():
        raise ledger.BindingRefused("fixture cancelled before witness")
    witness.burn(grant)
    try:
        result = transport.dispatch_lab(plan,grant=grant,signature=signature,
                                        authority_key=authority_key,certificate=certificate,
                                        cancel=cancel,idle_ms=idle_ms,total_ms=total_ms)
    except BaseException:
        # If dispatch never consumed or settlement is unknown, the pending
        # witness remains burned; terminal() refuses to manufacture evidence.
        witness.terminal(grant)
        raise
    witness.terminal(grant)
    return result
