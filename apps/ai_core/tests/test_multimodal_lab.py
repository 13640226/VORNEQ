"""MM-01 synthetic-only capability and boundary qualification."""
from dataclasses import replace
from uuid import UUID, uuid4
from unittest.mock import patch
from django.test import SimpleTestCase, override_settings
from apps.ai_core import multimodal_lab as mm
from apps.ai_core.provider_registry import (
    CATALOG, Modality, RegistryError, AuthorizationDenied,
    InvalidEnvironment, EmergencyStopActive, InvalidConfiguration,
)

@override_settings(VORNEQ_ENV="development", VORNEQ_AI_MULTIMODAL_LAB_ENABLED=True,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class MultimodalLabTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        env = patch.dict("os.environ", {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.conv = uuid4()

    def request(self, operation="image_analyze"):
        _, required, _, rights = mm.OPERATIONS[operation]
        assets = tuple(mm.SyntheticAsset(f, 1, self.conv, uuid4())
                       for f, m in mm.FIXTURES.items() if m in required)
        return mm.MockRequest(1, self.conv, uuid4(), operation, mm.PROVIDER, operation,
                              "Synthetic question" if Modality.TEXT in required else "", assets, rights)

    def test_all_operations_offline(self):
        with patch("socket.socket", side_effect=AssertionError("network")), \
             patch("socket.create_connection", side_effect=AssertionError("network")), \
             patch("apps.ai_ledger.service.reserve", side_effect=AssertionError("ledger")):
            for op, (_, _, output, _) in mm.OPERATIONS.items():
                with self.subTest(op=op):
                    req = self.request(op)
                    result = mm.run_mock(req)
                    self.assertEqual(result["output_modality"], output.value)
                    self.assertEqual(result["request_id"], str(req.request_id))
                    self.assertEqual(result["mode"], "OFFLINE_SYNTHETIC_CONTRACT")
                    for key in ("paid", "provider_sent", "persistent", "actual_media_generated",
                                "actual_analysis_performed", "durable_admission"):
                        self.assertIs(result[key], False)
                    self.assertEqual((result["estimated_micro"], result["observed_micro"]), (0, 0))

    def test_catalog_unchanged(self):
        self.assertNotIn(mm.PROVIDER, {p.provider_id for p in CATALOG.providers()})

    def test_default_off_and_non_boolean(self):
        for flag in (False, None, "true", 1):
            with override_settings(VORNEQ_AI_MULTIMODAL_LAB_ENABLED=flag), self.assertRaises(AuthorizationDenied):
                mm.run_mock(self.request())

    def test_hosted_denied(self):
        for env in ("staging", "production", "invalid"):
            with override_settings(VORNEQ_ENV=env), self.assertRaises(InvalidEnvironment):
                mm.run_mock(self.request())
        for key in ("RENDER", "RENDER_SERVICE_ID"):
            with patch.dict("os.environ", {key: "synthetic"}), self.assertRaises(InvalidEnvironment):
                mm.run_mock(self.request())

    def test_emergency_stop(self):
        for value in (True, None, "false", 0):
            with override_settings(VORNEQ_AI_EMERGENCY_STOP=value), self.assertRaises(EmergencyStopActive):
                mm.run_mock(self.request())

    def test_actor_and_identity(self):
        for changes in ({"owner_id":True}, {"owner_id":0}, {"owner_id":"1"},
                        {"request_id":UUID(int=0)}, {"conversation_id":"not uuid"}):
            with self.assertRaises(AuthorizationDenied):
                mm.run_mock(replace(self.request(), **changes))

    def test_scope_mismatch(self):
        r = self.request()
        for asset in (replace(r.assets[0], owner_id=2), replace(r.assets[0], conversation_id=uuid4()),
                      replace(r.assets[0], owner_id=True)):
            with self.assertRaises(AuthorizationDenied):
                mm.run_mock(replace(r, assets=(asset,)))

    def test_only_fixed_fixture_ids(self):
        r = self.request()
        for fixture in ("../../private", "https://example.invalid/a", b"raw", "unknown"):
            with self.assertRaises(InvalidConfiguration):
                mm.run_mock(replace(r, assets=(replace(r.assets[0], fixture=fixture),)))

    def test_duplicate_and_count(self):
        r = self.request()
        for assets in ((r.assets[0], r.assets[0]), (r.assets[0],)*5, list(r.assets)):
            with self.assertRaises(InvalidConfiguration):
                mm.run_mock(replace(r, assets=assets))

    def test_wrong_modalities(self):
        r = self.request()
        for changes in ({"assets":()}, {"prompt":""},
                        {"assets":(replace(r.assets[0],fixture="video-fixture"),)}):
            with self.assertRaises(InvalidConfiguration):
                mm.run_mock(replace(r, **changes))

    def test_no_routing_or_fallback(self):
        for changes in ({"provider_id":"openai-text"}, {"provider_id":None},
                        {"model_id":"music_generate"}, {"operation":"unknown"}, {"operation":[]}):
            with self.assertRaises(RegistryError):
                mm.run_mock(replace(self.request(), **changes))
        with patch("apps.ai_core.multimodal_lab._resolve", side_effect=InvalidConfiguration("synthetic")) as resolver:
            with self.assertRaises(InvalidConfiguration):
                mm.run_mock(self.request())
            resolver.assert_called_once()

    def test_rights_and_voice_reference(self):
        for op in ("vocal_generate", "text_to_speech", "voice", "music_analyze", "image_analyze"):
            with self.assertRaises(AuthorizationDenied):
                mm.run_mock(replace(self.request(op), rights="none"))
        r = self.request("vocal_generate")
        asset = mm.SyntheticAsset("audio-fixture",1,self.conv,uuid4())
        with self.assertRaises(InvalidConfiguration):
            mm.run_mock(replace(r,assets=(asset,)))

    def test_prompt_limits_and_non_echo(self):
        for prompt in ("x"*4097, "\ud800", "x\x00y", b"raw"):
            with self.assertRaises(InvalidConfiguration):
                mm.run_mock(replace(self.request("chat"),prompt=prompt))
        r = replace(self.request("chat"),prompt="\u0645\u0648\u0633\u06cc\u0642\u06cc")
        self.assertNotIn(r.prompt,str(mm.run_mock(r)))

    def test_no_durable_replay_claim(self):
        r = self.request("compose")
        self.assertEqual(mm.run_mock(r),mm.run_mock(r))
        self.assertIs(mm.run_mock(r)["durable_admission"],False)
