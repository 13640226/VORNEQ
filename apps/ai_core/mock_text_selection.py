"""AI-10-02: executable local-only model selection contract.

No HTTP route, persistence, SDK, network, live catalog registration or financial
authorization. Synthetic adapters demonstrate the explicit provider/model pair
through the existing resolver, not a second production routing framework.
"""
from django.conf import settings

from apps.ai_core.chat_input_budget import InputBudget
from apps.ai_core.model_limits import LEGACY_MESSAGE_CHARS, LEGACY_REQUEST_BYTES
from apps.ai_core.provider_registry import (
    AuthorizationDenied, Capability, InvalidConfiguration, InvalidEnvironment,
    ModelSpec, Modality, ProviderSpec, ProviderType, Registry, REGISTRY_POLICY,
    NOT_APPLICABLE,
)
from apps.ai_core.provider_resolution import _resolve, _valid_actor
from apps.ai_core.sanitization import UnsafePrompt
from apps.ai_core.staging_policy import hosted_runtime

_TEXT = frozenset({Capability.TEXT_GENERATION})
# All values are fixture limits in UTF-8 bytes, not external model claims.
_LAB_CATALOG = Registry(
    tuple(ProviderSpec(pid, _TEXT, False, provider_type=ProviderType.MOCK,
                       compliance_review_status=NOT_APPLICABLE,
                       data_retention_status=NOT_APPLICABLE, dpa_status=NOT_APPLICABLE)
          for pid in ("mock-text-a", "mock-text-b")),
    tuple(ModelSpec(mid, pid, _TEXT, enabled=True,
                    input_modalities={Modality.TEXT}, output_modalities={Modality.TEXT},
                    max_input_tokens=cap, availability_status=REGISTRY_POLICY)
          for pid, mid, cap in (("mock-text-a", "compact", 128),
                                ("mock-text-b", "detailed", 200))),
)


def _compact(_question):
    return "Offline mock: compact response."


def _detailed(_question):
    return "Offline mock: detailed response. No external model was contacted."


_HANDLERS = {("mock-text-a", "compact"): _compact,
             ("mock-text-b", "detailed"): _detailed}


def run_mock_text(*, provider_id, model_id, actor, question):
    """Resolve and dispatch exactly once; a failure never selects another model."""
    environment = getattr(settings, "VORNEQ_ENV", None)
    if environment != "development" or hosted_runtime():
        raise InvalidEnvironment("mock text lab requires local development")
    if not _valid_actor(actor):
        raise AuthorizationDenied("mock text lab requires a valid synthetic actor")
    if (not isinstance(provider_id, str) or not provider_id or len(provider_id) > 64
            or not isinstance(model_id, str) or not model_id or len(model_id) > 100):
        raise InvalidConfiguration("explicit provider and model required")
    result = _resolve(Capability.TEXT_GENERATION, actor=actor, environment=environment,
                      model_id=model_id, provider_id=provider_id, ledger_bound=False,
                      feature_enabled=None, scope="user", registry=_LAB_CATALOG,
                      allow_legacy=False)
    if (result.paid or result.provider.provider_type is not ProviderType.MOCK
            or result.model is None or result.authorizes_paid_call):
        raise InvalidConfiguration("only offline mock models are supported")
    handler = _HANDLERS.get((provider_id, model_id))
    if handler is None:
        raise InvalidConfiguration("mock adapter not registered")
    cap = min(LEGACY_MESSAGE_CHARS, result.model.max_input_tokens)
    if not isinstance(question, str) or not question.strip():
        raise UnsafePrompt("empty question")
    clean = InputBudget(question_chars=cap, question_utf8_bytes=cap,
                        body_bytes=LEGACY_REQUEST_BYTES).screen_question(question)
    return {"mode": "OFFLINE_MOCK", "provider_id": result.provider.provider_id,
            "model_id": result.model.model_id, "paid": False, "answer": handler(clean)}
