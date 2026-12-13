"""MM-01-FIX error types.

All errors extend the existing ``provider_registry`` hierarchy so callers that
already catch ``RegistryError`` keep failing closed without code changes.
"""
from apps.ai_core.provider_registry import AuthorizationDenied, InvalidConfiguration


class ExternalDispatchDenied(AuthorizationDenied):
    """MM-01-FIX never dispatches to an external provider, unconditionally."""

    code = "external_dispatch_denied"


class RightsDenied(AuthorizationDenied):
    code = "rights_denied"


class ContractViolation(InvalidConfiguration):
    code = "contract_violation"


class TextRejected(InvalidConfiguration):
    code = "text_rejected"


class PricingRejected(InvalidConfiguration):
    code = "pricing_rejected"


class TariffRejected(PricingRejected):
    code = "tariff_rejected"


class IdempotencyConflict(InvalidConfiguration):
    """Same idempotency key, different content fingerprint."""

    code = "idempotency_conflict"


class TransitionDenied(InvalidConfiguration):
    code = "transition_denied"
