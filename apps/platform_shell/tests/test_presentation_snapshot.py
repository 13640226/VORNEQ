"""V11.1F-B1: request-scoped presentation snapshot, adapters, declarations, checks and boundaries."""
import ast
import os
import time
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from apps.ai_core import deploy_authorization as proof
from apps.platform_shell.capabilities import BaseCapability, CapabilityInvoker, ExecutableCapabilityRegistry
from apps.platform_shell.checks import platform_checks
from apps.platform_shell.context_processors import platform_shell
from apps.platform_shell.presentation.contract import Admission, Availability, ContractViolation, Readiness, Reason
from apps.platform_shell.presentation.declarations import (PresentationDeclaration, PresentationDeclarationRegistry,
                                                           presentation_declarations)
from apps.platform_shell.presentation.snapshot import REQUEST_ATTRIBUTE, build_snapshot, get_snapshot
from apps.platform_shell.registry import AppManifest, PlatformRegistry, registry

User = get_user_model()
HERE = Path(__file__).resolve()
ADAPTER = "apps.platform_shell.tests.test_presentation_snapshot"


# --- test adapters (module-level so the dotted-path loader can import them) ---
def offer_home(request):
    return Availability(Admission.ENTRY_OFFERED, destination_name="home")


def offer_missing_route(request):
    return Availability(Admission.ENTRY_OFFERED, destination_name="missing:route")


def offer_only_for_alice(request):
    if getattr(request.user, "username", "") == "alice":
        return Availability(Admission.ENTRY_OFFERED, destination_name="home")
    return Availability(Admission.DENIED, Reason.NOT_PERMITTED)


def explode(request):
    raise RuntimeError("predicate failure")


def wrong_type(request):
    return True


def stale(request):
    raise proof.ReleaseEvidenceUnavailable("not cached")


def private_registries(*declarations):
    platform = PlatformRegistry()
    platform.register(AppManifest(slug="t-public", label="Public", url_name="home", order=1))
    platform.register(AppManifest(slug="t-private", label="Private", url_name="home", order=2,
                                  requires_authentication=True))
    decl = PresentationDeclarationRegistry(platform)
    for d in declarations:
        decl.register(d)
    return platform, decl


def decl(pid, adapter, readiness=Readiness.RELEASED, **kw):
    return PresentationDeclaration(presentation_id=pid, title=pid, category="test", readiness=readiness,
                                   adapter=f"{ADAPTER}:{adapter}" if adapter else None, **kw)


class SnapshotBehaviourTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.alice = User.objects.create_user(username="alice")
        self.bob = User.objects.create_user(username="bob")

    def req(self, user):
        request = self.factory.get("/en/")
        request.user = user
        return request

    def snap(self, user, *declarations, env="development"):
        platform, d = private_registries(*declarations)
        with override_settings(VORNEQ_ENV=env):
            return build_snapshot(self.req(user), registry=platform, declarations=d)

    def test_manifest_entries_follow_authentication(self):
        guest = self.snap(AnonymousUser())
        self.assertIs(guest.for_app("t-public").admission, Admission.ENTRY_OFFERED)
        self.assertIs(guest.for_app("t-private").admission, Admission.DENIED)
        self.assertIs(guest.for_app("t-private").reason, Reason.AUTH_REQUIRED)
        self.assertIsNone(guest.for_app("t-private").destination)
        self.assertIs(self.snap(self.alice).for_app("t-private").admission, Admission.ENTRY_OFFERED)

    def test_request_scoped_lazy_and_not_shared_between_users(self):
        request_a, request_b = self.req(self.alice), self.req(self.bob)
        self.assertNotIn(REQUEST_ATTRIBUTE, request_a.__dict__)
        context = platform_shell(request_a)
        self.assertNotIn(REQUEST_ATTRIBUTE, request_a.__dict__)  # lazy until a template reads it
        first = get_snapshot(request_a)
        self.assertIs(get_snapshot(request_a), first)
        self.assertIsNot(get_snapshot(request_b), first)
        self.assertIsNotNone(context["vorneq_presentation"].get("ui.app.discover"))

    def test_cross_user_leakage(self):
        d = decl("ui.t.alice_only", "offer_only_for_alice")
        self.assertIs(self.snap(self.alice, d).get("ui.t.alice_only").admission, Admission.ENTRY_OFFERED)
        bob = self.snap(self.bob, d).get("ui.t.alice_only")
        self.assertIs(bob.admission, Admission.DENIED)
        self.assertIsNone(bob.destination)

    def test_snapshot_and_lookup_are_immutable(self):
        from dataclasses import FrozenInstanceError
        from apps.platform_shell.presentation.snapshot import PresentationSnapshot
        snapshot = get_snapshot(self.req(self.alice))
        with self.assertRaises(FrozenInstanceError):
            snapshot.entries = ()
        with self.assertRaises(TypeError):
            snapshot._by_id["ui.injected"] = None
        with self.assertRaises(ContractViolation):
            PresentationSnapshot((snapshot.entries[0], snapshot.entries[0]))

    def test_missing_adapter_import_fails_closed_in_hosted_runtime(self):
        declaration = PresentationDeclaration(
            presentation_id="ui.t.bad_import", title="Bad adapter", category="test",
            readiness=Readiness.RELEASED, adapter="invalid_vorneq_module:adapter")
        with self.assertRaises(ModuleNotFoundError):
            self.snap(self.alice, declaration)
        e = self.snap(self.alice, declaration, env="production").get("ui.t.bad_import")
        self.assertIs(e.admission, Admission.UNKNOWN)
        self.assertIsNone(e.destination)

    def test_guest_zero_query_with_real_declarations(self):
        request = self.req(AnonymousUser())
        with self.assertNumQueries(0):
            snapshot = build_snapshot(request)
        for pid in ("ui.ai.chat", "ui.ai.chat_history", "ui.ai.image_studio"):
            self.assertIs(snapshot.get(pid).admission, Admission.DENIED)
            self.assertIs(snapshot.get(pid).reason, Reason.AUTH_REQUIRED)

    def test_missing_route_is_denied(self):
        e = self.snap(self.alice, decl("ui.t.missing", "offer_missing_route")).get("ui.t.missing")
        self.assertIs(e.admission, Admission.DENIED)
        self.assertIs(e.reason, Reason.ROUTE_MISSING)
        platform = PlatformRegistry()
        platform.register(AppManifest(slug="broken", label="Broken", url_name="missing:route"))
        entry = build_snapshot(self.req(self.alice), registry=platform,
                               declarations=PresentationDeclarationRegistry(platform)).for_app("broken")
        self.assertIs(entry.reason, Reason.ROUTE_MISSING)
        self.assertIsNone(entry.destination)

    def test_predicate_failure_fails_closed_when_hosted_and_raises_otherwise(self):
        d = decl("ui.t.explode", "explode")
        with self.assertRaises(RuntimeError):
            self.snap(self.alice, d)
        e = self.snap(self.alice, d, env="staging").get("ui.t.explode")
        self.assertIs(e.admission, Admission.UNKNOWN)
        self.assertIs(e.reason, Reason.PREDICATE_ERROR)

    def test_unknown_state_contract_violation(self):
        d = decl("ui.t.wrong", "wrong_type")
        with self.assertRaises(ContractViolation):
            self.snap(self.alice, d)
        e = self.snap(self.alice, d, env="production").get("ui.t.wrong")
        self.assertIs(e.admission, Admission.UNKNOWN)
        self.assertIs(e.reason, Reason.CONTRACT_VIOLATION)

    def test_stale_release_evidence_is_unknown(self):
        e = self.snap(self.alice, decl("ui.t.stale", "stale")).get("ui.t.stale")
        self.assertIs(e.admission, Admission.UNKNOWN)
        self.assertIs(e.reason, Reason.RELEASE_EVIDENCE_STALE)

    def test_foundation_and_disabled_entries_cannot_be_offered(self):
        foundation = self.snap(self.alice, decl("ui.t.found", "offer_home", Readiness.FOUNDATION)).get("ui.t.found")
        self.assertIs(foundation.admission, Admission.DENIED)
        self.assertIs(foundation.reason, Reason.NOT_RELEASED)
        self.assertIsNone(foundation.destination)
        suspended = self.snap(self.alice, decl("ui.t.susp", None, Readiness.SUSPENDED)).get("ui.t.susp")
        self.assertIs(suspended.reason, Reason.FEATURE_DISABLED)

    def test_real_music_entries_are_foundation_without_destination(self):
        snapshot = build_snapshot(self.req(self.alice))
        for pid in ("ui.music.core_v2", "ui.music.studio"):
            e = snapshot.get(pid)
            self.assertIs(e.readiness, Readiness.FOUNDATION)
            self.assertIs(e.admission, Admission.DENIED)
            self.assertIsNone(e.destination)
            self.assertIsNone(e.app_slug)

    @override_settings(VORNEQ_AI_CONVERSATIONS_ENABLED=True, VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY="authenticated")
    def test_read_only_history_never_offers_new_inference(self):
        with patch("apps.ai_core.chat_page.history_runtime_ready", return_value=True), \
                patch("apps.ai_core.chat_page.is_chat_enabled", return_value=False):
            snapshot = build_snapshot(self.req(self.alice))
        history, chat = snapshot.get("ui.ai.chat_history"), snapshot.get("ui.ai.chat")
        self.assertIs(history.admission, Admission.READ_ONLY)
        self.assertIsNone(history.destination)
        self.assertIsNotNone(history.read_only_destination)
        self.assertIs(chat.admission, Admission.DENIED)

    @override_settings(VORNEQ_AI_CONVERSATIONS_ENABLED=True, VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY="authenticated")
    def test_history_is_never_offered_to_anonymous_users(self):
        from apps.ai_core.chat_page import history_available_for
        with patch("apps.ai_core.chat_page.history_runtime_ready", return_value=True):
            self.assertFalse(history_available_for(AnonymousUser()))

    def test_presentation_never_executes_authorizes_or_calls_network(self):
        boom = AssertionError("presentation must not call this")
        with patch.object(CapabilityInvoker, "invoke", side_effect=boom) as invoke, \
                patch("apps.core.capabilities.read_artifact.ReadArtifactCapability.authorize", side_effect=boom), \
                patch("apps.core.capabilities.read_artifact.ReadArtifactCapability.execute", side_effect=boom), \
                patch.object(proof, "_get", side_effect=boom) as network:
            for user in (AnonymousUser(), self.alice):
                build_snapshot(self.req(user))
        invoke.assert_not_called()
        network.assert_not_called()


class ReleaseEvidenceCacheOnlyTests(SimpleTestCase):
    """No network and no cache poisoning in presentation; real admission path unchanged."""

    SHA = "a" * 40

    def setUp(self):
        proof._tested_cache.clear()
        proof._cache.clear()
        self.addCleanup(proof._tested_cache.clear)
        self.addCleanup(proof._cache.clear)

    @patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": "t"})
    def test_cache_only_never_waits_for_inflight_verification(self):
        with patch.object(proof, "_get", side_effect=AssertionError("network")) as network:
            with proof._lock:
                with proof.cached_release_evidence_only(), self.assertRaises(proof.ReleaseEvidenceUnavailable):
                    proof.tested_main_commit(self.SHA)
                with proof.cached_release_evidence_only(), self.assertRaises(proof.ReleaseEvidenceUnavailable):
                    proof._verified_release("staging", self.SHA)
            network.assert_not_called()

    @patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": "t"})
    def test_cache_only_raises_without_network_or_cache_write(self):
        with patch.object(proof, "_get", side_effect=AssertionError("network")) as network:
            with proof.cached_release_evidence_only(), self.assertRaises(proof.ReleaseEvidenceUnavailable):
                proof.tested_main_commit(self.SHA)
            with proof.cached_release_evidence_only(), self.assertRaises(proof.ReleaseEvidenceUnavailable):
                proof._verified_release("staging", self.SHA)
        network.assert_not_called()
        self.assertEqual(proof._tested_cache, {})
        self.assertEqual(proof._cache, {})

    @patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": "t"})
    def test_cache_only_uses_valid_bounded_evidence(self):
        with patch.object(proof, "_tested_main_reason", return_value="VERIFIED"):
            self.assertEqual(proof.tested_main_commit(self.SHA), "VERIFIED")
        with patch.object(proof, "_get", side_effect=AssertionError("network")), proof.cached_release_evidence_only():
            self.assertEqual(proof.tested_main_commit(self.SHA), "VERIFIED")

    @patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": "t"})
    def test_expired_evidence_is_stale_in_presentation(self):
        key = next(iter(proof._tested_cache), None)
        self.assertIsNone(key)
        with patch.object(proof, "_tested_main_reason", return_value="VERIFIED"):
            proof.tested_main_commit(self.SHA)
        (key, (_, reason)), = proof._tested_cache.items()
        proof._tested_cache[key] = (time.monotonic() - 1, reason)
        with proof.cached_release_evidence_only(), self.assertRaises(proof.ReleaseEvidenceUnavailable):
            proof.tested_main_commit(self.SHA)

    @patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": "t"})
    def test_real_admission_path_still_fails_closed_on_network_failure(self):
        with patch.object(proof, "_get", side_effect=OSError("network down")):
            self.assertEqual(proof.tested_main_commit(self.SHA), "TESTED_MAIN_EVIDENCE_UNAVAILABLE")
            self.assertFalse(proof._verified_release("staging", self.SHA))

    def test_context_is_reset_after_use(self):
        with proof.cached_release_evidence_only():
            self.assertTrue(proof._CACHE_ONLY.get())
        self.assertFalse(proof._CACHE_ONLY.get())

    def test_view_hint_helpers_fail_closed_on_stale_evidence(self):
        from apps.ai_core import presentation
        user = type("U", (), {"is_authenticated": True})()
        with patch.object(presentation, "_chat_entry_gates", side_effect=proof.ReleaseEvidenceUnavailable()):
            self.assertFalse(presentation.chat_entry_available(user))
        with patch("apps.ai_core.views_global.global_ai_available", side_effect=proof.ReleaseEvidenceUnavailable()):
            self.assertFalse(presentation.global_ai_available_cached_only())


class DeclarationRegistryTests(SimpleTestCase):
    def test_id_separation_and_validation(self):
        platform = PlatformRegistry()
        platform.register(AppManifest(slug="a", label="A", url_name="home", capabilities=("ui.clash", "exec_v1")))
        d = PresentationDeclarationRegistry(platform)
        for bad in ("exec_v1", "x.y", "ui.", "ui.clash"):
            with self.subTest(pid=bad), self.assertRaises(ValueError):
                d.register(decl(bad, None, Readiness.FOUNDATION))
        with self.assertRaises(ValueError):
            d.register(decl("ui.unknown_app", None, Readiness.FOUNDATION, app_slug="missing"))
        with self.assertRaises(ValueError):
            d.register(decl("ui.no_adapter", None, Readiness.RELEASED))
        with self.assertRaises(ValueError):
            d.register(PresentationDeclaration(presentation_id="ui.bad_path", title="t", category="c",
                                               readiness=Readiness.LAB_ONLY, adapter="no-colon"))
        d.register(decl("ui.ok", None, Readiness.FOUNDATION))
        with self.assertRaises(ValueError):
            d.register(decl("ui.ok", None, Readiness.FOUNDATION))
        d.freeze()
        with self.assertRaises(RuntimeError):
            d.register(decl("ui.after_freeze", None, Readiness.FOUNDATION))

    def test_real_presentation_ids_do_not_collide_with_capabilities(self):
        capabilities = {c for m in registry.all() for c in m.capabilities}
        ids = {d.presentation_id for d in presentation_declarations.all()}
        self.assertTrue(ids)
        self.assertFalse(ids & capabilities)
        self.assertTrue(all(i.startswith("ui.") for i in ids))


class RegistryFreezeTests(SimpleTestCase):
    def test_freeze_blocks_registration_but_not_executable_registration(self):
        platform = PlatformRegistry()
        platform.register(AppManifest(slug="f", label="F", url_name="home", capabilities=("frozen_cap_v1",)))
        platform.freeze()
        with self.assertRaises(RuntimeError):
            platform.register(AppManifest(slug="g", label="G", url_name="home"))

        class FrozenCap(BaseCapability):
            name = "frozen_cap_v1"
            input_schema = dict
            output_schema = dict

            def authorize(self, context, input_data):
                return False

            def execute(self, context, input_data):
                return {}

        executable = ExecutableCapabilityRegistry(platform)
        executable.register(FrozenCap)
        self.assertEqual(executable.all(), ("frozen_cap_v1",))

    def test_global_registry_is_not_auto_frozen(self):
        # Compatibility finding: launcher/workspace tests register into the global
        # registry at runtime; auto-freeze is deferred until they use private registries.
        self.assertFalse(registry.frozen)


class SystemCheckTests(SimpleTestCase):
    def test_project_registry_has_no_errors(self):
        messages = platform_checks()
        self.assertEqual([m.id for m in messages if m.level >= 40], [])

    def test_real_navigation_orders_are_unique_and_stable(self):
        messages = platform_checks()
        self.assertNotIn("platform_shell.W001", [message.id for message in messages])
        primary = [manifest.slug for manifest in registry.all() if manifest.show_in_primary_nav]
        self.assertEqual(primary, ["discover", "notes", "documents", "marketplace"])

    def test_detects_missing_route_order_collision_unknown_slug_and_bad_adapter(self):
        platform = PlatformRegistry()
        platform.register(AppManifest(slug="x", label="X", url_name="missing:route", order=5))
        platform.register(AppManifest(slug="y", label="Y", url_name="home", order=5, capabilities=("ui.clash",)))
        other = PlatformRegistry()
        other.register(AppManifest(slug="only-elsewhere", label="O", url_name="home"))
        d = PresentationDeclarationRegistry(other)
        d.register(decl("ui.clash", None, Readiness.FOUNDATION))
        d.register(decl("ui.orphan", None, Readiness.FOUNDATION, app_slug="only-elsewhere"))
        d.register(PresentationDeclaration(presentation_id="ui.badadapter", title="t", category="c",
                                           readiness=Readiness.LAB_ONLY, adapter="apps.nope.module:fn"))
        ids = sorted(m.id for m in platform_checks(registry=platform, declarations=d))
        self.assertEqual(ids, ["platform_shell.E001", "platform_shell.E002", "platform_shell.E003",
                               "platform_shell.E004", "platform_shell.W001"])


class PresentationBoundaryTests(SimpleTestCase):
    """Static guard: presentation code never reaches execution, providers, ledgers or writes."""

    FILES = ["apps/platform_shell/presentation/contract.py", "apps/platform_shell/presentation/declarations.py",
             "apps/platform_shell/presentation/snapshot.py", "apps/ai_core/presentation.py"]
    FORBIDDEN_IMPORTS = ("invoker", "executable_registry", "ai_ledger", "providers", "paid_provider",
                         "budgeted_provider", "global_budget", "staging_budget", "media_contracts")
    FORBIDDEN_CALLS = {"authorize", "execute", "invoke", "reserve", "reserve_global_request", "save", "create",
                       "update", "delete", "bulk_create", "get_or_create", "update_or_create", "urlopen", "_get",
                       "verify_deployment", "lru_cache", "cache"}

    def test_static_boundaries(self):
        root = Path(settings.BASE_DIR)
        for rel in self.FILES:
            tree = ast.parse((root / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [getattr(node, "module", None) or ""] + [a.name for a in node.names]
                    for name in names:
                        with self.subTest(file=rel, name=name):
                            self.assertFalse(any(f in name for f in self.FORBIDDEN_IMPORTS), name)
                if isinstance(node, ast.Call):
                    func = node.func
                    called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                    with self.subTest(file=rel, call=called):
                        self.assertNotIn(called, self.FORBIDDEN_CALLS)
                if isinstance(node, ast.Global):
                    self.fail(f"{rel}: module state mutation via 'global'")
