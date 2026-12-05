"""MM-01-FIX evaluate_v2: gates, slots, rights, tariff, fingerprint, no side effects."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import SimpleTestCase, override_settings

from apps.ai_core import multimodal_lab as v1
from apps.ai_core.media_contracts import evaluate as ev
from apps.ai_core.media_contracts.capability import ExecutionClass
from apps.ai_core.media_contracts.catalog import CONTRACTS, PROVIDER_V2, synthetic_tariff
from apps.ai_core.media_contracts.errors import (
    ContractViolation, ExternalDispatchDenied, IdempotencyConflict, PricingRejected,
    RightsDenied, TariffRejected, TextRejected,
)
from apps.ai_core.media_contracts.pricing import PricingUnit
from apps.ai_core.media_contracts.rights import (
    CatalogVoice, Purpose, RightsBasis, RightsGrant, VoiceConsent,
)
from apps.ai_core.media_contracts.tariff import TariffStatus
from apps.ai_core.provider_registry import (
    AuthorizationDenied, EmergencyStopActive, InvalidEnvironment, RegistryError,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
TARIFFS = {(t.tariff_id, t.version): t for t in (synthetic_tariff(op) for op in CONTRACTS)}
FIXTURE_FOR = {m: f for f, m in v1.FIXTURES.items()}
QUANTITY = 1000
# Git blob content of apps/ai_core/multimodal_lab.py at bbc29c4d (sealed MM-01 candidate).
V1_SOURCE_SHA256 = "d4aba94c712594b45ebfcf544344dd4b8756836cc10f69a9c3db0351273d9f3e"


def _digest(n):
    return sha256(str(n).encode()).hexdigest()


@override_settings(VORNEQ_ENV="development", VORNEQ_AI_MULTIMODAL_LAB_ENABLED=True,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class EvaluateV2Tests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.conv = uuid4()
        self.counter = 0

    def asset(self, modality, **over):
        self.counter += 1
        base = dict(fixture=FIXTURE_FOR[modality], owner_id=1, conversation_id=self.conv,
                    asset_id=uuid4(), version=1, content_digest=_digest(self.counter))
        base.update(over)
        return ev.SyntheticAssetV2(**base)

    def grant_for(self, asset, purpose, **over):
        base = dict(grant_id=uuid4(), version=1, actor_ref=1, asset_id=asset.asset_id,
                    asset_version_digest=asset.content_digest, purposes=frozenset({purpose}),
                    basis=RightsBasis.OWNER, valid_from=NOW - timedelta(days=1))
        base.update(over)
        return RightsGrant(**base)

    def request(self, op="image_analyze", **over):
        contract = CONTRACTS[op]
        (provider, model), = contract.allowed_models
        tariff = TARIFFS[(f"syn-{op}", 1)]
        inputs, grants = [], []
        for slot in contract.inputs:
            for _ in range(slot.min_count):
                a = self.asset(slot.modality)
                inputs.append(ev.SlotInput(slot.role, a))
                grants.append(self.grant_for(a, contract.rights_purpose))
        voice = None
        if contract.voice_required:
            voice = CatalogVoice("catalog-voice-1", "license-ref-1", True)
        mode = contract.instruction.mode.value
        base = dict(
            owner_id=1, conversation_id=self.conv, request_id=uuid4(), operation=op,
            contract_version=1, provider_id=provider, model_id=model,
            tariff_id=tariff.tariff_id, tariff_version=1, tariff_digest=tariff.digest,
            max_authorized_micro=10**12,
            max_quantities=tuple((u, QUANTITY) for u in sorted(contract.pricing_units, key=lambda u: u.value)),
            instruction="Synthetic instruction" if mode == "required" else "",
            inputs=tuple(inputs), grants=tuple(grants), voice=voice)
        base.update(over)
        return ev.MediaRequestV2(**base)

    def run_v2(self, request, **kwargs):
        kwargs.setdefault("tariffs", TARIFFS)
        kwargs.setdefault("now", NOW)
        return ev.evaluate_v2(request, **kwargs)

    # ------------------------------------------------------------ all operations
    def test_all_17_operations_offline_without_side_effects(self):
        with patch("socket.socket", side_effect=AssertionError("network")), \
             patch("socket.create_connection", side_effect=AssertionError("network")), \
             patch("apps.ai_ledger.service.reserve", side_effect=AssertionError("ledger")):
            for op, contract in CONTRACTS.items():
                with self.subTest(op=op):
                    result = self.run_v2(self.request(op))
                    self.assertEqual(result["mode"], "OFFLINE_SYNTHETIC_CONTRACT_V2")
                    self.assertEqual(result["fin12_state"], "quoted")
                    self.assertEqual(result["tariff_source"], "synthetic")
                    self.assertGreater(result["quote_micro"], 0)
                    for key in ("paid", "reserved", "provider_sent", "persistent",
                                "actual_media_generated", "actual_analysis_performed",
                                "durable_admission", "redispatch_allowed"):
                        self.assertIs(result[key], False)
                    self.assertEqual(result["replay_protection"], "NONE_IN_MEMORY_ONLY")
                    self.assertEqual(result["observed_micro"], 0)

    # ------------------------------------------------------------------- gates
    def test_gates_identical_to_v1(self):
        r = self.request()
        for flag in (False, None, "true", 1):
            with override_settings(VORNEQ_AI_MULTIMODAL_LAB_ENABLED=flag), self.assertRaises(AuthorizationDenied):
                self.run_v2(r)
        for env in ("staging", "production", "invalid"):
            with override_settings(VORNEQ_ENV=env), self.assertRaises(InvalidEnvironment):
                self.run_v2(r)
        for key in ("RENDER", "RENDER_SERVICE_ID"):
            with patch.dict("os.environ", {key: "synthetic"}), self.assertRaises(InvalidEnvironment):
                self.run_v2(r)
        for value in (True, None, "false", 0):
            with override_settings(VORNEQ_AI_EMERGENCY_STOP=value), self.assertRaises(EmergencyStopActive):
                self.run_v2(r)

    def test_external_dispatch_always_denied(self):
        for cls in (ExecutionClass.EXTERNAL, ExecutionClass.LOCAL_PROCESSING):
            patched = dict(CONTRACTS)
            patched["chat"] = replace(CONTRACTS["chat"], execution_class=cls)
            with self.subTest(cls=cls), patch.object(ev, "CONTRACTS", patched), \
                    patch.object(ev, "_resolve", side_effect=AssertionError("resolved")), \
                    self.assertRaises(ExternalDispatchDenied):
                self.run_v2(self.request("chat"))

    def test_identity(self):
        for change in ({"owner_id": True}, {"owner_id": 0}, {"owner_id": "1"},
                       {"request_id": UUID(int=0)}, {"conversation_id": "x"},
                       {"project_id": UUID(int=0)}):
            with self.subTest(change=change), self.assertRaises(AuthorizationDenied):
                self.run_v2(replace(self.request(), **change))

    # ------------------------------------------------------- contract and model
    def test_model_and_operation_separated(self):
        r = self.request("image_analyze")
        for change in ({"model_id": "image_analyze"}, {"model_id": "mm-dsp-1"},
                       {"provider_id": "mock-multimodal"}, {"provider_id": "openai-text"},
                       {"operation": "unknown"}, {"operation": None}, {"contract_version": 2},
                       {"contract_version": True}):
            with self.subTest(change=change), self.assertRaises(RegistryError):
                self.run_v2(replace(r, **change))
        live = self.request("live_vision")
        self.assertEqual(live.model_id, r.model_id)          # one model, two operations
        self.run_v2(live)

    # ------------------------------------------------------- slots and inputs
    def test_cardinality_enforced(self):
        r = self.request("image_analyze")
        extra = ev.SlotInput("source", self.asset(ev.FIXTURES["image-fixture"]))
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(r, inputs=r.inputs + (extra,)))     # F2: two images, max one
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(r, inputs=(), grants=()))            # missing input
        mix = self.request("mix")
        stems = tuple(ev.SlotInput("stem", self.asset(ev.FIXTURES["audio-fixture"])) for _ in range(9))
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(mix, inputs=stems))

    def test_live_vision_multiple_frames_and_optional_audio(self):
        r = self.request("live_vision")
        frames = [self.asset(ev.FIXTURES["image-fixture"]) for _ in range(4)]
        audio = self.asset(ev.FIXTURES["audio-fixture"])
        inputs = tuple(ev.SlotInput("frame", a) for a in frames) + (ev.SlotInput("audio", audio),)
        grants = tuple(self.grant_for(a, Purpose.ANALYZE) for a in frames + [audio])
        self.assertEqual(self.run_v2(replace(r, inputs=inputs, grants=grants))["input_count"], 5)
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(r, inputs=inputs + (ev.SlotInput("frame", self.asset(ev.FIXTURES["image-fixture"])),),
                                grants=grants))

    def test_wrong_role_modality_duplicate_and_identity(self):
        r = self.request("image_analyze")
        a = r.inputs[0].asset
        cases = [
            (ev.SlotInput("frame", a),),
            (ev.SlotInput("source", replace(a, fixture="video-fixture")),),
            (ev.SlotInput("source", replace(a, fixture="../../private")),),
            (ev.SlotInput("source", replace(a, version=0)),),
            (ev.SlotInput("source", replace(a, version=True)),),
            (ev.SlotInput("source", replace(a, content_digest="A" * 64)),),
            ("source",),
            (v1.SyntheticAsset("image-fixture", 1, self.conv, uuid4()),),
        ]
        for inputs in cases:
            with self.subTest(inputs=inputs), self.assertRaises(ContractViolation):
                self.run_v2(replace(r, inputs=inputs))
        mix = self.request("mix")
        dup = mix.inputs * 2
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(mix, inputs=dup))

    def test_conversation_scope_preserved_without_project_authorization(self):
        r = self.request("image_analyze")
        a = r.inputs[0].asset
        project = uuid4()
        for asset in (replace(a, conversation_id=uuid4()), replace(a, owner_id=2),
                      replace(a, owner_id=True)):
            with self.subTest(asset=asset), self.assertRaises(AuthorizationDenied):
                self.run_v2(replace(r, inputs=(ev.SlotInput("source", asset),), project_id=project))

    # ------------------------------------------------------------ instruction
    def test_instruction_separated_from_media(self):
        stt = self.request("speech_to_text")
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(stt, instruction="transcribe"))
        music = self.request("music_analyze")
        self.run_v2(replace(music, instruction="Tempo and key, please"))   # F3 fixed
        self.run_v2(music)
        chat = self.request("chat")
        for empty in ("", "   "):
            with self.subTest(empty=empty), self.assertRaises(ContractViolation):
                self.run_v2(replace(chat, instruction=empty))
        for bad in ("a" + chr(0x202E) + "b", "x" * 4097, "a" + chr(13) + "b", b"raw"):
            with self.subTest(bad=bad), self.assertRaises(TextRejected):
                self.run_v2(replace(chat, instruction=bad))
        persian = "".join(map(chr, (0x0645, 0x06CC))) + chr(0x200C) + "".join(map(chr, (0x062E, 0x0648, 0x0627, 0x0647, 0x0645)))
        self.run_v2(replace(chat, instruction=persian))

    def test_parameters(self):
        c = self.request("compose")
        ok = (("tempo_bpm", 120), ("bars", 8), ("key", "A minor"), ("seed", 7))
        self.run_v2(replace(c, parameters=ok))
        for params in ((("tempo_bpm", 19),), (("tempo_bpm", True),), (("tempo_bpm", 120.0),),
                       (("bars", 1), ("bars", 2)), (("unknown", 1),), (("key", "A" * 17),),
                       (("key", ""),), (("key", "A" + chr(10) + "B"),), [("bars", 1)], (("bars",),)):
            with self.subTest(params=params), self.assertRaises((ContractViolation, TextRejected)):
                self.run_v2(replace(c, parameters=params))

    # ----------------------------------------------------------------- rights
    def test_rights_required_and_bound(self):
        r = self.request("image_analyze")
        a = r.inputs[0].asset
        cases = [
            (),
            (self.grant_for(a, Purpose.TRANSFORM),),
            (self.grant_for(a, Purpose.ANALYZE, actor_ref=2),),
            (self.grant_for(a, Purpose.ANALYZE, revoked_at=NOW),),
            (self.grant_for(a, Purpose.ANALYZE, valid_until=NOW),),
            (self.grant_for(a, Purpose.ANALYZE, asset_version_digest="b" * 64),),
            r.grants + (self.grant_for(self.asset(ev.FIXTURES["image-fixture"]), Purpose.ANALYZE),),
        ]
        for grants in cases:
            with self.subTest(grants=grants), self.assertRaises(RightsDenied):
                self.run_v2(replace(r, grants=grants))
        chat = self.request("chat")
        with self.assertRaises(RightsDenied):
            self.run_v2(replace(chat, grants=r.grants))

    def test_voice_rules(self):
        tts = self.request("text_to_speech")
        consent = VoiceConsent(uuid4(), 1, "subject-1", "voice-own", 1,
                               frozenset({Purpose.GENERATE_VOICE}), NOW - timedelta(days=1),
                               request_scope=tts.request_id)
        self.run_v2(replace(tts, voice=consent))
        for voice in (None, replace(consent, grantee_actor_ref=2), replace(consent, revoked_at=NOW),
                      replace(consent, request_scope=uuid4()), CatalogVoice("v", "l", False), "voice-own"):
            with self.subTest(voice=voice), self.assertRaises(RightsDenied):
                self.run_v2(replace(tts, voice=voice))
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(self.request("chat"), voice=CatalogVoice("v", "l", True)))

    # ----------------------------------------------------------------- tariff
    def test_tariff_pinning(self):
        r = self.request("chat")
        cases = [
            {"tariff_digest": "0" * 64}, {"tariff_version": 2}, {"tariff_id": "syn-image_generate"},
        ]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(TariffRejected):
                self.run_v2(replace(r, **change))
        draft = synthetic_tariff("chat", status=TariffStatus.DRAFT)
        with self.assertRaises(TariffRejected):
            self.run_v2(replace(r, tariff_digest=draft.digest), tariffs={("syn-chat", 1): draft})
        with self.assertRaises(TariffRejected):
            self.run_v2(r, now=datetime(2025, 6, 1, tzinfo=timezone.utc))
        with self.assertRaises(ContractViolation):
            self.run_v2(r, tariffs=[TARIFFS[("syn-chat", 1)]])

    def test_quote_bounds(self):
        r = self.request("chat")
        self.assertEqual(self.run_v2(r)["quote_micro"], 4)      # ceil(1000*1/1000)+ceil(1000*3/1000)
        with self.assertRaises(ContractViolation):
            self.run_v2(replace(r, max_authorized_micro=3))
        for change in ({"max_quantities": ((PricingUnit.TOKEN_IN, 1),)},
                       {"max_quantities": r.max_quantities + ((PricingUnit.TOKEN_IN, 1),)},
                       {"max_quantities": (("token_in", 1), ("token_out", 1))},
                       {"max_quantities": ((PricingUnit.TOKEN_IN, -1), (PricingUnit.TOKEN_OUT, 1))},
                       {"max_quantities": ((PricingUnit.TOKEN_IN, True), (PricingUnit.TOKEN_OUT, 1))},
                       {"max_authorized_micro": True}, {"max_authorized_micro": -1}):
            with self.subTest(change=change), self.assertRaises((ContractViolation, PricingRejected)):
                self.run_v2(replace(r, **change))

    # --------------------------------------------------------------- identity
    def test_fingerprint_and_idempotency(self):
        r = self.request("mix")
        a1, a2 = self.asset(ev.FIXTURES["audio-fixture"]), self.asset(ev.FIXTURES["audio-fixture"])
        g = (self.grant_for(a1, Purpose.TRANSFORM), self.grant_for(a2, Purpose.TRANSFORM))
        ordered = replace(r, inputs=(ev.SlotInput("stem", a1), ev.SlotInput("stem", a2)), grants=g)
        swapped = replace(ordered, inputs=ordered.inputs[::-1])
        first = self.run_v2(ordered)
        self.assertNotEqual(first["content_fingerprint"], self.run_v2(swapped)["content_fingerprint"])
        fresh_uuid = replace(ordered, request_id=uuid4())
        self.assertEqual(first["content_fingerprint"], self.run_v2(fresh_uuid)["content_fingerprint"])
        key = ev.IdempotencyKey(1, ordered.request_id)
        prior = [(key, first["content_fingerprint"])]
        self.assertEqual(self.run_v2(ordered, prior=prior)["admission"], "same_request")
        self.assertEqual(self.run_v2(fresh_uuid, prior=prior)["admission"], "possible_duplicate")
        with self.assertRaises(IdempotencyConflict):
            self.run_v2(replace(ordered, instruction="louder"), prior=prior)
        variants = [replace(ordered, instruction="x"),
                    replace(ordered, max_authorized_micro=10**11),
                    replace(ordered, project_id=uuid4()),
                    replace(ordered, inputs=(ev.SlotInput("stem", replace(a1, content_digest=_digest("z"))),
                                             ordered.inputs[1]),
                            grants=(self.grant_for(replace(a1, content_digest=_digest("z")), Purpose.TRANSFORM), g[1]))]
        fps = {self.run_v2(v)["content_fingerprint"] for v in variants}
        self.assertEqual(len(fps), len(variants))
        self.assertNotIn(first["content_fingerprint"], fps)

    def test_receipt_does_not_echo_instruction(self):
        secret = "synthetic-private-instruction-123"
        self.assertNotIn(secret, str(self.run_v2(replace(self.request("chat"), instruction=secret))))


    def test_r2_full_voice_evidence_bound_to_fingerprint(self):
        tts = self.request("text_to_speech")
        consent = VoiceConsent(uuid4(), 1, "subject-1", "voice-own", 1,
                               frozenset({Purpose.GENERATE_VOICE}), NOW - timedelta(days=1))
        base = replace(tts, voice=consent)
        fp = self.run_v2(base)["content_fingerprint"]
        for changed in (replace(consent, consent_id=uuid4()), replace(consent, subject_ref="subject-2"),
                        replace(consent, request_scope=tts.request_id)):
            self.assertNotEqual(fp, self.run_v2(replace(base, voice=changed))["content_fingerprint"])
        cat = CatalogVoice("v", "license-a", True)
        self.assertNotEqual(self.run_v2(replace(tts, voice=cat))["content_fingerprint"],
                            self.run_v2(replace(tts, voice=replace(cat, license_ref="license-b")))["content_fingerprint"])
        with self.assertRaises(RightsDenied):
            self.run_v2(replace(base, voice=replace(consent, consent_id=UUID(int=0))))

    def test_r2_unordered_slot_and_grants_are_canonical(self):
        r = self.request("mix")
        a1, a2 = self.asset(ev.FIXTURES["audio-fixture"]), self.asset(ev.FIXTURES["audio-fixture"])
        grants = (self.grant_for(a1, Purpose.TRANSFORM), self.grant_for(a2, Purpose.TRANSFORM))
        req = replace(r, inputs=(ev.SlotInput("stem", a1), ev.SlotInput("stem", a2)), grants=grants)
        changed = replace(CONTRACTS["mix"], inputs=(replace(CONTRACTS["mix"].inputs[0], ordered=False),))
        with patch.object(ev, "CONTRACTS", dict(CONTRACTS, mix=changed)):
            fp = self.run_v2(req)["content_fingerprint"]
            self.assertEqual(fp, self.run_v2(replace(req, inputs=req.inputs[::-1], grants=req.grants[::-1]))["content_fingerprint"])
            self.assertEqual(fp, self.run_v2(replace(req, grants=req.grants[::-1]))["content_fingerprint"])
        with self.assertRaises(RightsDenied):
            self.run_v2(replace(req, grants=(grants[0], replace(grants[1], grant_id=grants[0].grant_id))))

    def test_r2_version_and_grant_content_identity(self):
        r = self.request("image_analyze")
        a = r.inputs[0].asset
        changed = replace(r, inputs=(ev.SlotInput("source", replace(a, version=2)),))
        with self.assertRaises(RightsDenied):
            self.run_v2(changed)
        self.run_v2(replace(changed, grants=(replace(r.grants[0], asset_version=2),)))
        self.assertNotEqual(self.run_v2(r)["content_fingerprint"],
                            self.run_v2(replace(r, grants=(replace(r.grants[0], commercial_use=True),)))["content_fingerprint"])

    def test_r2_structural_quantity_floors(self):
        for op, unit, params, n in (
            ("image_generate", PricingUnit.IMAGE, (("count", 4),), 3),
            ("image_analyze", PricingUnit.IMAGE, (), 0),
            ("live_vision", PricingUnit.FRAME, (), 0),
            ("music_generate", PricingUnit.MILLISECOND_OUT, (("duration_ms", 3000),), 2999),
            ("video_generate", PricingUnit.GENERATION, (), 0),
        ):
            r = self.request(op, parameters=params)
            q = tuple((u, n if u is unit else v) for u, v in r.max_quantities)
            with self.subTest(op=op), self.assertRaises(ContractViolation):
                self.run_v2(replace(r, max_quantities=q))

    def test_r2_tariff_model_version_is_independent(self):
        r = self.request("chat")
        for changes in ({"model_version": "synthetic-2"}, {"source_ref": "unverified"},
                        {"verified_at": NOW + timedelta(seconds=1)}):
            t = replace(TARIFFS[(r.tariff_id, r.tariff_version)], **changes)
            with self.subTest(changes=changes), self.assertRaises(TariffRejected):
                self.run_v2(replace(r, tariff_digest=t.digest), tariffs={(t.tariff_id, t.version): t})


class V1CompatibilityTests(SimpleTestCase):
    def test_sealed_v1_module_unchanged(self):
        source = Path(v1.__file__).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(sha256(source).hexdigest(), V1_SOURCE_SHA256)

    def test_v2_provider_distinct_from_v1(self):
        self.assertNotEqual(PROVIDER_V2, v1.PROVIDER)
