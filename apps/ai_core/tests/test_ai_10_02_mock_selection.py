"""AI-10-02: deterministic, offline, no paid-provider activation."""
import os
import sys
import io
import json
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from apps.ai_core import provider_registry as reg
from apps.ai_core import mock_text_selection as selection
from apps.ai_core.provider_resolution import resolve
from apps.ai_core.sanitization import UnsafePrompt
from apps.ai_core.providers.exceptions import ProviderUnavailable

DEV = dict(VORNEQ_ENV="development", VORNEQ_AI_EMERGENCY_STOP=False)
A = ("mock-text-a", "compact")
B = ("mock-text-b", "detailed")


@override_settings(**DEV)
class OfflineSelectionTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, pair=A, **kwargs):
        return selection.run_mock_text(provider_id=pair[0], model_id=pair[1],
                                       actor=kwargs.pop("actor", 1),
                                       question=kwargs.pop("question", "Synthetic question"), **kwargs)

    def test_selects_two_explicit_models_without_network_or_ledger(self):
        with mock.patch("socket.socket", side_effect=AssertionError("network")), \
                mock.patch("socket.create_connection", side_effect=AssertionError("network")), \
                mock.patch.dict(sys.modules, {"openai": None}), \
                mock.patch("apps.ai_ledger.service.reserve", side_effect=AssertionError("ledger")):
            a, b = self.invoke(A), self.invoke(B)
        for result, pair in ((a, A), (b, B)):
            self.assertEqual((result["provider_id"], result["model_id"]), pair)
            self.assertIs(result["paid"], False)
            self.assertEqual(result["mode"], "OFFLINE_MOCK")
        self.assertNotEqual(a["answer"], b["answer"])

    def test_no_implicit_selection_wrong_pair_or_paid_provider(self):
        for pair in ((None, "compact"), ("mock-text-a", None), ("mock-text-a", "detailed"),
                     ("mock-text-b", "compact"), ("openai-text", "compact"),
                     ("unknown", "compact"), ([], "compact"), ("mock-text-a", [])):
            with self.subTest(pair=pair), self.assertRaises(reg.RegistryError):
                self.invoke(pair)

    def test_rejects_non_actor_and_invalid_prompt(self):
        for actor in (None, True, 0, -1, "1"):
            with self.subTest(actor=actor), self.assertRaises(reg.AuthorizationDenied):
                self.invoke(actor=actor)
        for q in (None, "", "x" * 129, "\u0633" * 65, "a\x00b"):
            with self.subTest(q=repr(q)), self.assertRaises(UnsafePrompt):
                self.invoke(question=q)
        self.invoke(question="\u0633" * 64)
        self.invoke(B, question="x" * 129)

    def test_hosted_and_emergency_stop_denied(self):
        for env in ("staging", "production", "invalid"):
            with override_settings(VORNEQ_ENV=env), self.assertRaises(reg.InvalidEnvironment):
                self.invoke()
        for key in ("RENDER", "RENDER_SERVICE_ID"):
            with mock.patch.dict(os.environ, {key: "synthetic"}), self.assertRaises(reg.InvalidEnvironment):
                self.invoke()
        with override_settings(VORNEQ_AI_EMERGENCY_STOP=True), self.assertRaises(reg.EmergencyStopActive):
            self.invoke()

    def test_no_fallback_after_provider_failure(self):
        a = mock.Mock(side_effect=ProviderUnavailable("synthetic"))
        b = mock.Mock()
        with mock.patch.dict(selection._HANDLERS, {A: a, B: b}), self.assertRaises(ProviderUnavailable):
            self.invoke(A)
        a.assert_called_once()
        b.assert_not_called()

    def test_production_catalog_unchanged(self):
        for pair in (A, B):
            with self.assertRaises(reg.ProviderUnavailable):
                resolve(reg.Capability.TEXT, actor=1, environment="development",
                        provider_id=pair[0], model_id=pair[1])
        self.assertEqual({p.provider_id for p in reg.CATALOG.providers()},
                         {"openai-text", "openai-image", "mock-image", "mock-voice"})

    def test_command_reports_exact_selection_and_requires_explicit_opt_in(self):
        from django.core.management.base import CommandError
        out = io.StringIO()
        with self.assertRaises(CommandError):
            call_command("ai_mock_text", provider=A[0], model=A[1], stdout=out)
        call_command("ai_mock_text", provider=B[0], model=B[1], offline_lab=True, stdout=out)
        self.assertEqual(json.loads(out.getvalue())["model_id"], B[1])

    def test_disabled_provider_model_cannot_resolve(self):
        p = reg.ProviderSpec("disabled", {reg.Capability.TEXT}, False, enabled=False)
        m = reg.ModelSpec("m", "disabled", {reg.Capability.TEXT}, enabled=True)
        with self.assertRaises(reg.ProviderDisabled):
            reg.Registry([p], [m]).model("disabled", "m")
