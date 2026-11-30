"""AI-10-03B: immutable synthetic billing contract, never a paid grant."""
from dataclasses import dataclass
import hashlib
import json
import uuid

from apps.ai_core.providers import claude_offline
from apps.ai_core.providers.offline_text_contract import WirePlan


class LabRefused(ValueError):
    """Fixed diagnostic only; no request or upstream content."""


@dataclass(frozen=True)
class FixtureTariff:
    version: str
    provider_id: str
    model_id: str
    input_units_per_token: int
    output_units_per_token: int
    input_token_bound: int


# Integer synthetic units, NOT USD, actual prices or a model tokenizer.
TARIFF = FixtureTariff("fixture-v1", claude_offline.PROVIDER_ID,
                       claude_offline.MODEL_ID, 2, 5, claude_offline.MAX_USAGE_INPUT)


@dataclass(frozen=True)
class BoundRequest:
    request_id: uuid.UUID
    actor_id: int
    provider_id: str
    model_id: str
    tariff_version: str
    body_sha256: str
    binding_sha256: str
    input_token_bound: int
    max_output_tokens: int
    reserved_units: int


def _canonical_plan(plan, *, allow_stream=False):
    if (type(plan) is not WirePlan or type(plan.body) is not bytes
            or not 1 <= len(plan.body) <= 4096
            or plan.provider_id != TARIFF.provider_id or plan.model_id != TARIFF.model_id):
        raise LabRefused("invalid fixture plan")
    try:
        body = json.loads(plan.body)
        language = body["system"].removeprefix(claude_offline.SYSTEM + " Language: ")
        stream = body["stream"]
        if type(stream) is not bool or (stream and not allow_stream):
            raise LabRefused("unsupported fixture stream mode")
        canonical = claude_offline.prepare(
            model_id=plan.model_id, question=body["messages"][0]["content"],
            language=language, max_output_tokens=plan.max_output_tokens, stream=stream)
    except (ValueError, RuntimeError, TypeError, KeyError, IndexError, AttributeError):
        raise LabRefused("invalid fixture body") from None
    if canonical != plan:
        raise LabRefused("noncanonical fixture body")
    return canonical


def bind(plan, *, request_id, actor_id, tariff=TARIFF, allow_stream=False):
    """Only the fixed synthetic tariff is accepted; no caller-supplied rate."""
    if (type(request_id) is not uuid.UUID or request_id.version != 4
            or type(actor_id) is not int or not 1 <= actor_id <= 2**63 - 1
            or type(tariff) is not FixtureTariff or tariff != TARIFF):
        raise LabRefused("invalid fixture identity or tariff")
    plan = _canonical_plan(plan, allow_stream=allow_stream)
    body_hash = hashlib.sha256(plan.body).hexdigest()
    fields = ["VORNEQ_OFFLINE_DISPATCH_V1", str(request_id), actor_id,
              plan.provider_id, plan.model_id, "text_fixture", tariff.version,
              tariff.input_units_per_token, tariff.output_units_per_token,
              tariff.input_token_bound, plan.max_output_tokens, body_hash]
    digest = hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode("ascii")).hexdigest()
    return BoundRequest(request_id, actor_id, plan.provider_id, plan.model_id,
                        tariff.version, body_hash, digest, tariff.input_token_bound,
                        plan.max_output_tokens,
                        tariff.input_token_bound * tariff.input_units_per_token
                        + plan.max_output_tokens * tariff.output_units_per_token)


def observed_units(bound, usage):
    if (type(bound) is not BoundRequest or bound.tariff_version != TARIFF.version
            or bound.provider_id != TARIFF.provider_id or bound.model_id != TARIFF.model_id
            or type(usage) is not tuple or len(usage) != 2
            or any(type(v) is not int or v <= 0 for v in usage)
            or usage[0] > bound.input_token_bound or usage[1] > bound.max_output_tokens):
        raise LabRefused("unsupported fixture usage")
    amount = usage[0] * TARIFF.input_units_per_token + usage[1] * TARIFF.output_units_per_token
    if amount > bound.reserved_units:
        raise LabRefused("fixture usage exceeds reservation")
    return amount
