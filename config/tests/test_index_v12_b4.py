"""B4: finance presentation is a non-operational native declaration."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from apps.platform_shell.presentation.contract import Admission, CapabilityPresentation, Readiness, Reason
from apps.platform_shell.presentation.declarations import presentation_declarations
from apps.platform_shell.presentation.snapshot import PresentationSnapshot
from apps.platform_shell.registry import registry
from config.index_composition import compose_index
from config.tests.test_homepage_v3 import NoProviderMixin, home_fragment
from config.tests.test_index_v11_1b import Tree

PID = "ui.finance.research_studio"


class IndexFinancialFoundationTests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="index-b4-synthetic",
                                                        password="synthetic-only")

    def test_native_declaration_no_executable_manifest(self):
        item = presentation_declarations.get(PID)
        self.assertIsNotNone(item)
        self.assertIs(item.readiness, Readiness.LAB_ONLY)
        self.assertIsNone(item.adapter)
        self.assertIsNone(item.app_slug)
        self.assertFalse(item.public)
        self.assertIsNone(registry.get("financial-intelligence"))

    def test_real_snapshot_and_localized_disabled_card(self):
        expected = {"en": ("Financial Intelligence Studio", "Laboratory only"),
                    "de": ("Studio für Finanzanalyse", "Nur Labor"),
                    "fa": ("استودیو هوش مالی", "فقط آزمایشگاهی")}
        for signed_in in (False, True):
            if signed_in:
                self.client.force_login(self.user)
            for lang, labels in expected.items():
                with self.subTest(signed_in=signed_in, lang=lang), translation.override(lang):
                    response = self.client.get(reverse("home"))
                    self.assertEqual(response.status_code, 200)
                    html = home_fragment(response.content.decode())
                    cards = [(tag, attrs, ancestors) for tag, attrs, ancestors in Tree(html).nodes
                             if attrs.get("data-vq-index-card") == "financial-research"]
                    self.assertEqual(len(cards), 1)
                    tag, attrs, ancestors = cards[0]
                    self.assertEqual(tag, "div")
                    self.assertEqual(attrs.get("aria-disabled"), "true")
                    self.assertEqual(attrs["data-state"], "RESTRICTED")
                    self.assertNotIn("href", attrs)
                    self.assertTrue(any(a.get("data-workspace") == "financial" for _, a in ancestors))
                    for label in labels:
                        self.assertIn(label, html)

    def test_missing_snapshot_restricted(self):
        groups, _, _ = compose_index(PresentationSnapshot(()), {}, authenticated=False)
        card = groups[-1].cards[0]
        self.assertIsNone(card.href)
        self.assertEqual(card.state, "RESTRICTED")
        with translation.override("en"):
            self.assertEqual(str(card.status), "Restricted")

    def test_wrong_actor_never_inherits_lab_status(self):
        e = CapabilityPresentation(PID, None, "Finance", "financial", Readiness.LAB_ONLY,
                                   Admission.DENIED, Reason.NOT_RELEASED, None, None, True, False)
        with translation.override("en"):
            groups, _, _ = compose_index(PresentationSnapshot((e,)), {}, authenticated=False)
            self.assertEqual(groups[-1].cards[0].status, "Restricted")

    def test_forged_operational_entry_never_offers_destination(self):
        e = CapabilityPresentation(PID, None, "Finance", "financial", Readiness.RELEASED,
                                   Admission.ENTRY_OFFERED, Reason.NONE, "/fake-broker/", None,
                                   True, False)
        with translation.override("en"):
            groups, _, _ = compose_index(PresentationSnapshot((e,)), {}, authenticated=True)
            card = groups[-1].cards[0]
            self.assertEqual(card.state, "RESTRICTED")
            self.assertEqual(card.status, "Restricted")
            self.assertIsNone(card.href)

    def test_foundation_never_imports_lab_or_resolves_finance_route(self):
        # The projection consumes a snapshot, not a financial adapter or engine.
        with patch("config.index_composition.reverse") as route:
            groups, _, _ = compose_index(PresentationSnapshot(()), {}, authenticated=False)
        self.assertEqual(groups[-1].cards[0].key, "financial-research")
        self.assertNotIn("financial", str(route.call_args_list))
