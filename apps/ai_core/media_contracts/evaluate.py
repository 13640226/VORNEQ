"""MM-01-FIX V2 synthetic evaluation: contract checks only, nothing executed.

Gates are identical to MM-01 ``run_mock`` (development only, not hosted,
emergency stop, explicit lab opt-in). Asset scope stays bound to the request's
conversation exactly as in MM-01: no project-level access is granted until a
real project authorization exists. The result is a labeled synthetic quote:
no reservation, no ledger write, no provider call, no persistence.
"""
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from uuid import UUID

from django.conf import settings

from apps.ai_core.multimodal_lab import FIXTURES
from apps.ai_core.provider_registry import (
    AuthorizationDenied, EmergencyStopActive, InvalidEnvironment, ProviderType,
)
from apps.ai_core.provider_resolution import _resolve
from apps.ai_core.staging_policy import hosted_runtime

from . import fin12_states as fin
from .capability import InstructionMode, assert_dispatch_allowed
from .catalog import CONTRACTS, REGISTRY_V2, SYNTHETIC_MODEL_VERSION
from .errors import ContractViolation, RightsDenied
from .identity import REQUEST_DOMAIN, IdempotencyKey, classify, digest, is_sha256_hex
from .pricing import PricingUnit, checked_int, total_cost
from .rights import check_asset_grant, check_voice
from .tariff import require_usable
from .text_policy import normalize_text


@dataclass(frozen=True)
class SyntheticAssetV2:
    fixture: str
    owner_id: int
    conversation_id: UUID
    asset_id: UUID
    version: int
    content_digest: str


@dataclass(frozen=True)
class SlotInput:
    role: str
    asset: SyntheticAssetV2


@dataclass(frozen=True)
class MediaRequestV2:
    owner_id: int
    conversation_id: UUID
    request_id: UUID
    operation: str
    contract_version: int
    provider_id: str
    model_id: str
    tariff_id: str
    tariff_version: int
    tariff_digest: str
    max_authorized_micro: int
    max_quantities: tuple            # ((PricingUnit, int), ...)
    instruction: str = ""
    parameters: tuple = ()           # ((name, value), ...)
    inputs: tuple = ()               # (SlotInput, ...)
    grants: tuple = ()               # (RightsGrant, ...)
    voice: object = None             # VoiceConsent | CatalogVoice | None
    project_id: UUID | None = None   # carried into the fingerprint only


def _uuid(value):
    return type(value) is UUID and value.int != 0


def _lab_gate():
    if getattr(settings, "VORNEQ_ENV", None) != "development" or hosted_runtime():
        raise InvalidEnvironment("local development only")
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False) is not False:
        raise EmergencyStopActive("emergency stop active")
    if getattr(settings, "VORNEQ_AI_MULTIMODAL_LAB_ENABLED", False) is not True:
        raise AuthorizationDenied("explicit lab opt-in required")


def _parameters(contract, raw):
    if type(raw) is not tuple:
        raise ContractViolation("parameters must be a tuple of pairs")
    specs = {s.name: s for s in contract.parameters}
    out = {}
    for pair in raw:
        if type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str:
            raise ContractViolation("malformed parameter")
        name, value = pair
        spec = specs.get(name)
        if spec is None or name in out:
            raise ContractViolation("unknown or repeated parameter")
        if type(value) is not spec.kind:
            raise ContractViolation(f"parameter {name} has the wrong type")
        if spec.kind is int and not spec.minimum <= value <= spec.maximum:
            raise ContractViolation(f"parameter {name} out of range")
        if spec.kind is str:
            value = normalize_text(value, max_bytes=spec.maximum)
            if not value or chr(10) in value or chr(9) in value:
                raise ContractViolation(f"parameter {name} must be one non-empty line")
        out[name] = value
    return out


def _inputs(request, contract):
    if type(request.inputs) is not tuple or len(request.inputs) > 8:
        raise ContractViolation("invalid input list")
    slots = {s.role: s for s in contract.inputs}
    by_role = {role: [] for role in slots}
    seen = set()
    for item in request.inputs:
        if type(item) is not SlotInput or type(item.asset) is not SyntheticAssetV2:
            raise ContractViolation("synthetic slot input required")
        asset = item.asset
        if (type(asset.owner_id) is not int or asset.owner_id != request.owner_id
                or asset.conversation_id != request.conversation_id
                or not _uuid(asset.conversation_id) or not _uuid(asset.asset_id)):
            raise AuthorizationDenied("asset outside the request's owner/conversation scope")
        slot = slots.get(item.role) if type(item.role) is str else None
        if slot is None:
            raise ContractViolation("unknown input role")
        if type(asset.fixture) is not str or FIXTURES.get(asset.fixture) is not slot.modality:
            raise ContractViolation("input modality does not match its slot")
        if type(asset.version) is not int or asset.version < 1 or not is_sha256_hex(asset.content_digest):
            raise ContractViolation("asset version identity required")
        if asset.asset_id in seen:
            raise ContractViolation("duplicate asset")
        seen.add(asset.asset_id)
        by_role[item.role].append(asset)
    for role, slot in slots.items():
        if not slot.min_count <= len(by_role[role]) <= slot.max_count:
            raise ContractViolation(f"slot {role} expects {slot.min_count}..{slot.max_count} inputs")
    return by_role


def _rights(request, contract, by_role, now):
    # Canonicalize grants in the same slot order as the input fingerprint.
    assets = [a for slot in contract.inputs for a in _ordered_assets(slot, by_role)]
    if type(request.grants) is not tuple:
        raise RightsDenied("grants must be a tuple")
    used = []
    if assets and contract.rights_purpose is None:
        raise ContractViolation("contract accepts no rights-bearing inputs")
    for asset in assets:
        for grant in request.grants:
            try:
                check_asset_grant(grant, actor_ref=request.owner_id, asset_id=asset.asset_id,
                                  asset_version_digest=asset.content_digest, asset_version=asset.version,
                                  purpose=contract.rights_purpose, now=now)
            except RightsDenied:
                continue
            used.append(grant)
            break
        else:
            raise RightsDenied("no valid grant for an input asset")
    if (len(request.grants) != len(used) or len({g.grant_id for g in used}) != len(used)):
        raise RightsDenied("unused, unrelated or shared grant supplied")
    voice = None
    if contract.voice_required:
        voice = check_voice(request.voice, actor_ref=request.owner_id,
                            request_uuid=request.request_id, now=now)
    elif request.voice is not None:
        raise ContractViolation("operation takes no voice")
    return used, voice


def _ordered_assets(slot, by_role):
    assets = by_role[slot.role]
    return assets if slot.ordered else sorted(assets, key=lambda a: (a.content_digest, str(a.asset_id)))


def _known_quantity_floors(contract, params, by_role):
    """Synthetic structural floors only; never measured billable usage."""
    floors = {}
    if PricingUnit.IMAGE in contract.pricing_units:
        floors[PricingUnit.IMAGE] = params.get("count", 1) if contract.operation == "image_generate" else sum(len(v) for v in by_role.values())
    if PricingUnit.FRAME in contract.pricing_units and "frame" in by_role:
        floors[PricingUnit.FRAME] = len(by_role["frame"])
    if PricingUnit.GENERATION in contract.pricing_units:
        floors[PricingUnit.GENERATION] = 1
    if PricingUnit.MILLISECOND_OUT in contract.pricing_units and "duration_ms" in params:
        floors[PricingUnit.MILLISECOND_OUT] = params["duration_ms"]
    return floors


def evaluate_v2(request, *, tariffs, now, prior=()):
    """Validate a V2 request and return a synthetic quote receipt."""
    _lab_gate()
    if type(request) is not MediaRequestV2:
        raise ContractViolation("V2 request required")
    if (type(request.owner_id) is not int or request.owner_id <= 0
            or not _uuid(request.conversation_id) or not _uuid(request.request_id)
            or (request.project_id is not None and not _uuid(request.project_id))):
        raise AuthorizationDenied("invalid synthetic identity")
    key = IdempotencyKey(request.owner_id, request.request_id)
    state = fin.S.VALIDATED

    contract = CONTRACTS.get(request.operation) if type(request.operation) is str else None
    if contract is None or request.contract_version != contract.contract_version \
            or type(request.contract_version) is not int:
        raise ContractViolation("unknown operation or contract version")
    if (type(request.provider_id) is not str or type(request.model_id) is not str
            or (request.provider_id, request.model_id) not in contract.allowed_models):
        raise ContractViolation("model not allowed for this operation")
    assert_dispatch_allowed(contract)

    mode = contract.instruction.mode
    instruction = normalize_text(request.instruction, max_bytes=contract.instruction.max_bytes)
    if mode is InstructionMode.NONE and instruction:
        raise ContractViolation("operation takes no instruction")
    if mode is InstructionMode.REQUIRED and not instruction.strip():
        raise ContractViolation("instruction required")
    params = _parameters(contract, request.parameters)
    by_role = _inputs(request, contract)
    grants, voice = _rights(request, contract, by_role, now)
    state = fin.transition(state, fin.E.RIGHTS_PASSED)

    resolved = _resolve(contract.capability, actor=request.owner_id, environment="development",
                        model_id=request.model_id, provider_id=request.provider_id,
                        ledger_bound=False, feature_enabled=True, scope="user",
                        registry=REGISTRY_V2, allow_legacy=False)
    if (resolved.paid or resolved.authorizes_paid_call
            or resolved.provider.provider_type is not ProviderType.MOCK
            or not contract.input_modalities <= resolved.model.input_modalities
            or not contract.output_modalities <= resolved.model.output_modalities):
        raise ContractViolation("offline resolution required")
    state = fin.transition(state, fin.E.RESOLVED)

    if not isinstance(tariffs, Mapping):
        raise ContractViolation("tariff mapping required")
    if type(request.tariff_id) is not str or type(request.tariff_version) is not int:
        raise ContractViolation("invalid tariff identity")
    tariff = require_usable(tariffs.get((request.tariff_id, request.tariff_version)),
                            tariff_id=request.tariff_id, version=request.tariff_version,
                            pinned_digest=request.tariff_digest, provider_id=request.provider_id,
                            model_id=request.model_id, operation=contract.operation,
                            now=now, external=False, model_version=SYNTHETIC_MODEL_VERSION)
    if tariff.units != contract.pricing_units:
        raise ContractViolation("tariff units do not match the contract")
    state = fin.transition(state, fin.E.TARIFF_PINNED)

    if type(request.max_quantities) is not tuple or not all(
            type(p) is tuple and len(p) == 2 and type(p[0]) is PricingUnit
            for p in request.max_quantities):
        raise ContractViolation("max quantities must be (PricingUnit, int) pairs")
    quantities = dict(request.max_quantities)
    if len(quantities) != len(request.max_quantities):
        raise ContractViolation("duplicate quantity unit")
    quote = total_cost(tariff.components, quantities)
    for unit, floor in _known_quantity_floors(contract, params, by_role).items():
        if quantities[unit] < floor:
            raise ContractViolation("quantity below known structural minimum")
    if quote > checked_int(request.max_authorized_micro, "authorized maximum"):
        raise ContractViolation("quote exceeds the authorized maximum")
    state = fin.transition(state, fin.E.QUOTED)

    fingerprint = digest({
        "actor": request.owner_id, "conversation": request.conversation_id,
        "project": request.project_id, "operation": contract.operation,
        "contract_version": contract.contract_version, "provider": request.provider_id,
        "model": request.model_id, "model_version": tariff.model_version,
        "instruction": instruction, "parameters": params,
        "inputs": [[slot.role, [[a.asset_id, a.version, a.content_digest] for a in (
            _ordered_assets(slot, by_role))]]
            for slot in contract.inputs],
        "grants": [asdict(g) for g in grants],
        "voice": None if voice is None else [type(voice).__name__, asdict(voice)],
        "tariff": [tariff.tariff_id, tariff.version, tariff.digest],
        "max_quantities": {u.value: q for u, q in quantities.items()},
        "max_authorized_micro": request.max_authorized_micro,
    }, domain=REQUEST_DOMAIN)
    admission = classify(prior, key, fingerprint)

    return {
        "mode": "OFFLINE_SYNTHETIC_CONTRACT_V2", "operation": contract.operation,
        "contract_version": contract.contract_version, "provider_id": request.provider_id,
        "model_id": request.model_id, "request_id": str(request.request_id),
        "content_fingerprint": fingerprint, "admission": admission.value,
        "fin12_state": state.value, "quote_micro": quote, "tariff_source": tariff.source_ref,
        "output_modalities": sorted(m.value for m in contract.output_modalities),
        "input_count": sum(len(v) for v in by_role.values()),
        "paid": False, "reserved": False, "observed_micro": 0, "provider_sent": False,
        "persistent": False, "actual_media_generated": False,
        "actual_analysis_performed": False, "durable_admission": False,
        "replay_protection": "NONE_IN_MEMORY_ONLY", "redispatch_allowed": False,
    }
