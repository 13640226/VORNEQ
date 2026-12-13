"""MM-01 local synthetic contract; no HTTP, media bytes, SDK, database or paid transport."""
from dataclasses import dataclass
from types import MappingProxyType
from uuid import UUID
from django.conf import settings
from .provider_registry import (
    Capability as C, Modality as M, ProviderSpec, ModelSpec, ProviderType,
    Registry, REGISTRY_POLICY, NOT_APPLICABLE, InvalidConfiguration,
    InvalidEnvironment, AuthorizationDenied, EmergencyStopActive,
)
from .provider_resolution import _resolve
from .staging_policy import hosted_runtime

# Operation contracts are explicit; capture and storage are not model operations.
# Each entry: capability, required input modalities, output modality, rights class.
OPERATIONS = MappingProxyType({
    "chat": (C.TEXT_GENERATION, {M.TEXT}, M.TEXT, "none"),
    "image_generate": (C.IMAGE_GENERATION, {M.TEXT}, M.IMAGE, "none"),
    "image_analyze": (C.IMAGE_ANALYSIS, {M.TEXT, M.IMAGE}, M.TEXT, "media"),
    "video_generate": (C.VIDEO_GENERATION, {M.TEXT}, M.VIDEO, "none"),
    "video_analyze": (C.VIDEO_ANALYSIS, {M.TEXT, M.VIDEO}, M.TEXT, "media"),
    "audio_analyze": (C.AUDIO_ANALYSIS, {M.TEXT, M.AUDIO}, M.TEXT, "media"),
    "speech_to_text": (C.SPEECH_TO_TEXT, {M.AUDIO}, M.TEXT, "media"),
    "text_to_speech": (C.TEXT_TO_SPEECH, {M.TEXT}, M.AUDIO, "synthetic_voice"),
    "voice": (C.REALTIME_VOICE, {M.AUDIO}, M.AUDIO, "synthetic_voice"),
    "music_analyze": (C.MUSIC_ANALYSIS, {M.AUDIO}, M.TEXT, "media"),
    "music_generate": (C.MUSIC_GENERATION, {M.TEXT}, M.AUDIO, "none"),
    "midi_analyze": (C.MUSIC_ANALYSIS, {M.MIDI}, M.TEXT, "media"),
    "compose": (C.MUSIC_COMPOSITION, {M.TEXT}, M.MIDI, "none"),
    "vocal_generate": (C.VOCAL_GENERATION, {M.TEXT}, M.AUDIO, "synthetic_voice"),
    "mix": (C.AUDIO_MIXING, {M.AUDIO}, M.AUDIO, "media"),
    "master": (C.AUDIO_MASTERING, {M.AUDIO}, M.AUDIO, "media"),
    "live_vision": (C.IMAGE_ANALYSIS, {M.IMAGE, M.AUDIO}, M.TEXT, "media"),
})
# Freeze nested sets as well. A separate offline catalog follows AI-10-02;
# the production catalog and all paid call paths are unchanged.
OPERATIONS = MappingProxyType({k: (c, frozenset(i), o, r)
                               for k, (c, i, o, r) in OPERATIONS.items()})
PROVIDER = "mock-multimodal"
_CATALOG = Registry(
    [ProviderSpec(PROVIDER, {v[0] for v in OPERATIONS.values()}, False,
                  provider_type=ProviderType.MOCK,
                  compliance_review_status=NOT_APPLICABLE,
                  data_retention_status=NOT_APPLICABLE, dpa_status=NOT_APPLICABLE)],
    [ModelSpec(k, PROVIDER, {c}, enabled=True, input_modalities=i,
               output_modalities={o}, availability_status=REGISTRY_POLICY)
     for k, (c, i, o, _) in OPERATIONS.items()],
)
# This is a fixed synthetic fixture set, not actual media validation.
FIXTURES = MappingProxyType({
    "image-fixture": M.IMAGE, "video-fixture": M.VIDEO,
    "audio-fixture": M.AUDIO, "midi-fixture": M.MIDI,
})

@dataclass(frozen=True)
class SyntheticAsset:
    fixture: str
    owner_id: int
    conversation_id: UUID
    asset_id: UUID

@dataclass(frozen=True)
class MockRequest:
    owner_id: int
    conversation_id: UUID
    request_id: UUID
    operation: str
    provider_id: str
    model_id: str
    prompt: str = ""
    assets: tuple[SyntheticAsset, ...] = ()
    rights: str = "none"

def _uuid(v):
    return type(v) is UUID and v.int != 0

def run_mock(request):
    """Return a labeled synthetic receipt; never an actual analysis or generated asset.

    IDs are synthetic claims, not authentication or durable admission. No real
    media or arbitrary voice reference is accepted. No retries or fallback.
    """
    if getattr(settings, "VORNEQ_ENV", None) != "development" or hosted_runtime():
        raise InvalidEnvironment("local development only")
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False) is not False:
        raise EmergencyStopActive("emergency stop active")
    if getattr(settings, "VORNEQ_AI_MULTIMODAL_LAB_ENABLED", False) is not True:
        raise AuthorizationDenied("explicit lab opt-in required")
    if type(request) is not MockRequest:
        raise InvalidConfiguration("synthetic request required")
    if (type(request.owner_id) is not int or request.owner_id <= 0
            or not _uuid(request.conversation_id) or not _uuid(request.request_id)):
        raise AuthorizationDenied("invalid synthetic identity")
    if (type(request.operation) is not str or request.operation not in OPERATIONS
            or request.provider_id != PROVIDER or type(request.provider_id) is not str
            or type(request.model_id) is not str or request.model_id != request.operation):
        raise InvalidConfiguration("explicit operation/model pair required")
    capability, required, output, rights = OPERATIONS[request.operation]
    if type(request.rights) is not str or request.rights != rights:
        raise AuthorizationDenied("synthetic rights class required")
    if type(request.prompt) is not str:
        raise InvalidConfiguration("invalid prompt")
    try:
        # Fixture input bound, not a production model or media size claim.
        encoded = request.prompt.encode("utf-8")
    except UnicodeError:
        raise InvalidConfiguration("invalid prompt") from None
    if len(encoded) > 4096 or any(ord(c) < 32 and c not in "\n\t" for c in request.prompt):
        raise InvalidConfiguration("invalid prompt")
    modalities = {M.TEXT} if request.prompt.strip() else set()
    if type(request.assets) is not tuple or len(request.assets) > 4:
        raise InvalidConfiguration("invalid fixture count")
    seen = set()
    for asset in request.assets:
        if (type(asset) is not SyntheticAsset or type(asset.owner_id) is not int
                or asset.owner_id != request.owner_id or asset.conversation_id != request.conversation_id
                or not _uuid(asset.conversation_id) or not _uuid(asset.asset_id)):
            raise AuthorizationDenied("fixture scope mismatch")
        if type(asset.fixture) is not str or asset.fixture not in FIXTURES or asset.asset_id in seen:
            raise InvalidConfiguration("invalid or duplicate fixture")
        seen.add(asset.asset_id)
        modalities.add(FIXTURES[asset.fixture])
    if modalities != required:
        raise InvalidConfiguration("input modality mismatch")
    resolved = _resolve(capability, actor=request.owner_id, environment="development",
                        model_id=request.model_id, provider_id=request.provider_id,
                        ledger_bound=False, feature_enabled=True, scope="user",
                        registry=_CATALOG, allow_legacy=False)
    if (resolved.paid or resolved.authorizes_paid_call or resolved.provider.provider_type is not ProviderType.MOCK
            or resolved.model.input_modalities != required or resolved.model.output_modalities != {output}):
        raise InvalidConfiguration("offline resolution required")
    return {"mode": "OFFLINE_SYNTHETIC_CONTRACT", "request_id": str(request.request_id),
            "operation": request.operation, "provider_id": PROVIDER, "model_id": request.model_id,
            "output_modality": output.value, "fixture_count": len(seen),
            "paid": False, "estimated_micro": 0, "observed_micro": 0,
            "provider_sent": False, "persistent": False, "actual_media_generated": False,
            "actual_analysis_performed": False, "durable_admission": False}
