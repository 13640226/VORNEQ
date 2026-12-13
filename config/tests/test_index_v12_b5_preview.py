"""Native Django template design qualification; intentionally no finance endpoint."""
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.urls import NoReverseMatch, resolve, reverse, Resolver404
from django.utils import translation

from apps.platform_shell.presentation.contract import Readiness
from apps.platform_shell.presentation.declarations import presentation_declarations
from apps.platform_shell.registry import registry


class Markup(HTMLParser):
    def __init__(self, value):
        super().__init__()
        self.nodes = []
        self.feed(value)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


class FinancialWorkspacePreviewTests(SimpleTestCase):
    def render(self, language="en", **context):
        with translation.override(language):
            return render_to_string("financial_research/_dashboard_preview.html", context)

    def test_preview_localized_all_three_languages(self):
        for lang, heading, hold in (
            ("en", "Financial research dashboard preview", "Live trading and broker access disabled."),
            ("de", "Vorschau des Finanzforschungs-Dashboards", "Live-Handel und Brokerzugriff deaktiviert."),
            ("fa", "پیش‌نمایش داشبورد پژوهش مالی", "معاملات واقعی و دسترسی به بروکر غیرفعال است."),
        ):
            with self.subTest(lang=lang):
                html = self.render(lang)
                self.assertIn(heading, html)
                self.assertIn(hold, html)

    def test_preview_has_no_executable_markup(self):
        for tag, attrs in Markup(self.render()).nodes:
            self.assertNotIn(tag, {"a", "button", "form", "input", "select", "textarea",
                                   "iframe", "script", "object", "embed", "img"})
            self.assertFalse({"href", "src", "action", "formaction", "tabindex"} & attrs.keys())
            self.assertFalse(any(key.startswith("on") for key in attrs))

    def test_market_data_and_result_are_labeled_examples(self):
        html = self.render()
        for value in ("Synthetic example, not a market quotation.",
                      "Illustrative result, not a verified run.", "−0.20", "1.09005", "1.09009",
                      "Fixture only; no investment recommendation."):
            self.assertIn(value, html)

    def test_no_verified_evidence_claim(self):
        html = self.render()
        for check in ("PROVENANCE", "SPEC_BINDING", "TIMING", "ORACLE", "PROCESS_REPLAY"):
            self.assertIn(check + ": NOT_TESTED", html)
        self.assertNotIn("FIXTURE_PASS", html)
        self.assertNotIn("execution_digest", html)

    def test_chart_has_textual_alternative(self):
        nodes = Markup(self.render()).nodes
        self.assertTrue(any(tag == "svg" and attrs.get("aria-hidden") == "true"
                            for tag, attrs in nodes))
        self.assertEqual(sum(tag == "table" for tag, _ in nodes), 1)
        self.assertEqual(sum(tag == "caption" for tag, _ in nodes), 1)
        self.assertEqual(sum(tag == "th" and attrs.get("scope") == "row"
                             for tag, attrs in nodes), 5)

    def test_context_cannot_promote_preview(self):
        self.assertEqual(self.render(), self.render(result="FIXTURE_PASS",
                         broker_enabled=True, is_authenticated=True, price="LIVE"))

    def test_finance_has_no_route_or_manifest(self):
        item = presentation_declarations.get("ui.finance.research_studio")
        self.assertIsNotNone(item)
        self.assertIs(item.readiness, Readiness.LAB_ONLY)
        self.assertIsNone(item.adapter)
        self.assertIsNone(registry.get("financial-intelligence"))
        with self.assertRaises(NoReverseMatch):
            reverse("financial_research:dashboard")
        for lang in ("en", "de", "fa"):
            with self.subTest(lang=lang), self.assertRaises(Resolver404):
                resolve("/" + lang + "/financial-research/")

    def test_design_css_is_scoped_and_unwired(self):
        root = Path(settings.BASE_DIR)
        css = (root / "assets/css/financial-research-preview.css").read_text(encoding="utf-8")
        self.assertIn(".vq-fin-preview", css)
        self.assertIn("var(--color-bg-surface)", css)
        self.assertNotIn("url(", css)
        index = (root / "templates/index.html").read_text(encoding="utf-8")
        self.assertNotIn("financial-research-preview.css", index)
        self.assertNotIn("financial_research/_dashboard_preview.html", index)
