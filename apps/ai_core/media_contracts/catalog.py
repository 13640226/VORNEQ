"""Offline V2 contract catalog: 17 operations, 12 synthetic models, synthetic tariffs.

Every contract is ``LOCAL_SYNTHETIC``. The provider ``mock-multimodal-v2`` is a
MOCK, never paid, and is not part of the production ``CATALOG``. Tariffs here
use ``source_ref="synthetic"`` and can never price an external dispatch.
"""
from datetime import datetime, timezone
from types import MappingProxyType

from apps.ai_core.provider_registry import (
    NOT_APPLICABLE, REGISTRY_POLICY, Capability as C, Modality as M, ModelSpec,
    ProviderSpec, ProviderType, Registry,
)

from .capability import (
    CapabilityContract, ExecutionClass, InputSlot, InstructionMode, InstructionPolicy,
    OutputSlot, ParamSpec,
)
from .pricing import PricingComponent, PricingUnit as U
from .rights import Purpose
from .tariff import SYNTHETIC_SOURCE, TariffStatus, TariffVersion

PROVIDER_V2 = "mock-multimodal-v2"
SYNTHETIC_MODEL_VERSION = "synthetic-1"
NONE, OPT, REQ = (InstructionPolicy(InstructionMode.NONE), InstructionPolicy(InstructionMode.OPTIONAL),
                  InstructionPolicy(InstructionMode.REQUIRED))
LANG = ParamSpec("language", str, maximum=16)


def _c(op, cap, inputs, instruction, outputs, units, purpose, model, *, params=(), voice=False,
       resource="cpu_small"):
    return CapabilityContract(
        operation=op, contract_version=1, capability=cap, inputs=tuple(inputs),
        instruction=instruction, outputs=tuple(outputs),
        execution_class=ExecutionClass.LOCAL_SYNTHETIC, pricing_units=frozenset(units),
        rights_purpose=purpose, voice_required=voice, resource_class=resource,
        allowed_models=frozenset({(PROVIDER_V2, model)}), parameters=tuple(params))


def _out(modality, n=1):
    return OutputSlot("result", modality, n)


def _src(modality):
    return InputSlot("source", modality, 1, 1)


_CONTRACTS = (
    _c("chat", C.TEXT_GENERATION, (), REQ, [_out(M.TEXT)], {U.TOKEN_IN, U.TOKEN_OUT}, None, "mm-text-1"),
    _c("image_generate", C.IMAGE_GENERATION, (), REQ, [_out(M.IMAGE, 4)], {U.IMAGE}, None,
       "mm-image-gen-1", params=[ParamSpec("count", int, 1, 4)]),
    _c("image_analyze", C.IMAGE_ANALYSIS, [_src(M.IMAGE)], OPT, [_out(M.TEXT)],
       {U.IMAGE, U.TOKEN_OUT}, Purpose.ANALYZE, "mm-vision-1"),
    _c("video_generate", C.VIDEO_GENERATION, (), REQ, [_out(M.VIDEO)],
       {U.GENERATION, U.MILLISECOND_OUT}, None, "mm-video-gen-1",
       params=[ParamSpec("duration_ms", int, 1000, 60000)], resource="gpu_large"),
    _c("video_analyze", C.VIDEO_ANALYSIS, [_src(M.VIDEO)], OPT, [_out(M.TEXT)],
       {U.MILLISECOND_IN, U.FRAME, U.TOKEN_OUT}, Purpose.ANALYZE, "mm-video-an-1",
       resource="cpu_decode"),
    _c("audio_analyze", C.AUDIO_ANALYSIS, [_src(M.AUDIO)], OPT, [_out(M.TEXT)],
       {U.MILLISECOND_IN, U.TOKEN_OUT}, Purpose.ANALYZE, "mm-audio-an-1", resource="cpu_decode"),
    _c("speech_to_text", C.SPEECH_TO_TEXT, [_src(M.AUDIO)], NONE, [_out(M.TEXT)],
       {U.MILLISECOND_IN}, Purpose.ANALYZE, "mm-audio-an-1", params=[LANG], resource="cpu_decode"),
    _c("text_to_speech", C.TEXT_TO_SPEECH, (), REQ, [_out(M.AUDIO)], {U.MILLISECOND_OUT}, None,
       "mm-speech-1", params=[LANG], voice=True),
    _c("voice", C.REALTIME_VOICE, [_src(M.AUDIO)], NONE, [_out(M.AUDIO)],
       {U.MILLISECOND_IN, U.MILLISECOND_OUT}, Purpose.ANALYZE, "mm-speech-1", voice=True),
    _c("music_analyze", C.MUSIC_ANALYSIS, [_src(M.AUDIO)], OPT, [_out(M.TEXT)],
       {U.MILLISECOND_IN, U.COMPUTE_MILLISECOND}, Purpose.ANALYZE, "mm-music-an-1",
       resource="cpu_decode"),
    _c("midi_analyze", C.MUSIC_ANALYSIS, [_src(M.MIDI)], OPT, [_out(M.TEXT)],
       {U.COMPUTE_MILLISECOND}, Purpose.ANALYZE, "mm-music-an-1"),
    _c("music_generate", C.MUSIC_GENERATION, (), REQ, [_out(M.AUDIO)],
       {U.GENERATION, U.MILLISECOND_OUT}, None, "mm-music-gen-1",
       params=[ParamSpec("duration_ms", int, 1000, 600000)], resource="gpu_large"),
    _c("compose", C.MUSIC_COMPOSITION, [InputSlot("melody", M.MIDI, 0, 1)], OPT, [_out(M.MIDI)],
       {U.COMPUTE_MILLISECOND}, Purpose.TRANSFORM, "mm-composer-1",
       params=[ParamSpec("tempo_bpm", int, 20, 400), ParamSpec("bars", int, 1, 256),
               ParamSpec("seed", int, 0, 2**31 - 1), ParamSpec("key", str, maximum=16),
               ParamSpec("style", str, maximum=32)]),
    _c("vocal_generate", C.VOCAL_GENERATION, (), REQ, [_out(M.AUDIO)], {U.MILLISECOND_OUT}, None,
       "mm-vocal-1", params=[LANG], voice=True, resource="gpu_large"),
    _c("mix", C.AUDIO_MIXING, [InputSlot("stem", M.AUDIO, 1, 8)], OPT, [_out(M.AUDIO)],
       {U.MILLISECOND_IN, U.COMPUTE_MILLISECOND}, Purpose.TRANSFORM, "mm-dsp-1",
       resource="cpu_dsp"),
    _c("master", C.AUDIO_MASTERING, [_src(M.AUDIO)], OPT, [_out(M.AUDIO)],
       {U.MILLISECOND_IN, U.COMPUTE_MILLISECOND}, Purpose.TRANSFORM, "mm-dsp-1",
       params=[ParamSpec("target_lufs", int, -30, -5)], resource="cpu_dsp"),
    _c("live_vision", C.IMAGE_ANALYSIS,
       [InputSlot("frame", M.IMAGE, 1, 4), InputSlot("audio", M.AUDIO, 0, 1)], OPT, [_out(M.TEXT)],
       {U.FRAME, U.MILLISECOND_IN, U.TOKEN_OUT}, Purpose.ANALYZE, "mm-vision-1"),
)
CONTRACTS = MappingProxyType({c.operation: c for c in _CONTRACTS})
if len(CONTRACTS) != len(_CONTRACTS):
    raise ImportError("duplicate operation in V2 contract catalog")


def _model_specs():
    served = {}
    for contract in _CONTRACTS:
        for _, model in contract.allowed_models:
            served.setdefault(model, []).append(contract)
    return tuple(
        ModelSpec(model, PROVIDER_V2, {c.capability for c in contracts}, enabled=True,
                  input_modalities=frozenset().union(*(c.input_modalities for c in contracts)),
                  output_modalities=frozenset().union(*(c.output_modalities for c in contracts)),
                  availability_status=REGISTRY_POLICY)
        for model, contracts in sorted(served.items()))


REGISTRY_V2 = Registry(
    [ProviderSpec(PROVIDER_V2, {c.capability for c in _CONTRACTS}, False,
                  provider_type=ProviderType.MOCK, compliance_review_status=NOT_APPLICABLE,
                  data_retention_status=NOT_APPLICABLE, dpa_status=NOT_APPLICABLE,
                  data_processing_region="local", display_name="Mock multimodal V2 (offline)")],
    _model_specs(),
)

SYNTHETIC_EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)
_SYNTHETIC_RATES = {
    U.TOKEN_IN: (1, 1000, 1), U.TOKEN_OUT: (3, 1000, 1), U.IMAGE: (500, 1, 1),
    U.MILLISECOND_IN: (1, 100, 1000), U.MILLISECOND_OUT: (2, 100, 1000), U.FRAME: (7, 1, 1),
    U.GENERATION: (1000, 1, 1), U.BYTE_SECOND: (1, 10**9, 1), U.COMPUTE_MILLISECOND: (1, 1000, 100),
}


def synthetic_tariff(operation, *, status=TariffStatus.APPROVED, version=1,
                     effective_from=SYNTHETIC_EPOCH, effective_until=None):
    contract = CONTRACTS[operation]
    (_, model), = contract.allowed_models
    components = tuple(PricingComponent(u, *_SYNTHETIC_RATES[u])
                       for u in sorted(contract.pricing_units, key=lambda u: u.value))
    return TariffVersion(
        tariff_id=f"syn-{operation}", version=version, provider_id=PROVIDER_V2, model_id=model,
        model_version=SYNTHETIC_MODEL_VERSION, operation=operation, currency="USD", components=components,
        effective_from=effective_from, effective_until=effective_until,
        source_ref=SYNTHETIC_SOURCE, verified_at=SYNTHETIC_EPOCH, status=status)
