"""Explicit reasoning effort and usage details in all three text paths; no paid calls."""
import importlib.util
import os
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.ai_core.providers import openai_responses
from apps.ai_core.providers.exceptions import ProviderInvalidResponse, ProviderOutputLimited
from apps.ai_core.providers.openai_responses import OpenAIResponsesProvider
from apps.ai_core.tests.ledger_fakes import allow_paid_adapter_calls

HAS_PROVIDER_DEPS = bool(importlib.util.find_spec("openai") and importlib.util.find_spec("pydantic"))
LOGGER = "apps.ai_core.providers.openai_responses"
SOURCES = [{"source_id": "S1", "source_key": "official:home", "title": "Public",
            "excerpt": "A public excerpt", "evidence_digest": "a" * 64, "url": "/en/"}]


def usage(**changes):
    values = {
        "input_tokens": 1500, "output_tokens": 900,
        "input_tokens_details": SimpleNamespace(cached_tokens=1024, cache_write_tokens=300),
        "output_tokens_details": SimpleNamespace(reasoning_tokens=640),
    }
    return SimpleNamespace(**{**values, **changes})


class UsageDetailTests(SimpleTestCase):
    def test_counts_are_logged_and_nothing_else(self):
        with self.assertLogs(LOGGER, "INFO") as logs:
            openai_responses._log_usage_details(usage())
        self.assertEqual(logs.records[0].getMessage(),
                         "ai_provider_usage input=1500 cached=1024 cache_write=300 output=900 reasoning=640")

    def test_missing_or_untrusted_values_are_unavailable(self):
        bad = usage(input_tokens_details=None,
                    output_tokens_details=SimpleNamespace(reasoning_tokens="PRIVATE TEXT"), output_tokens=True)
        with self.assertLogs(LOGGER, "INFO") as logs:
            openai_responses._log_usage_details(bad)
        self.assertEqual(logs.records[0].getMessage(),
                         "ai_provider_usage input=1500 cached=unavailable cache_write=unavailable "
                         "output=unavailable reasoning=unavailable")

    def test_no_usage_logs_nothing(self):
        with self.assertNoLogs(LOGGER, "INFO"):
            openai_responses._log_usage_details(None)


@skipUnless(HAS_PROVIDER_DEPS, "optional OpenAI/Pydantic dependencies not installed in base CI")
class ExplicitReasoningTests(SimpleTestCase):
    def setUp(self):
        allow_paid_adapter_calls(self, "text")
        self.provider = OpenAIResponsesProvider(model="mock-only", timeout_s=5, max_output_tokens=2048)
        environment = patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-test-only"})
        environment.start()
        self.addCleanup(environment.stop)
        factory = patch("openai.OpenAI")
        self.responses = factory.start().return_value.responses
        self.addCleanup(factory.stop)

    def incomplete(self):
        return SimpleNamespace(status="incomplete", output_parsed=None, usage=usage(),
                               incomplete_details=SimpleNamespace(reason="max_output_tokens"))

    def check(self, call):
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.kwargs["reasoning"], {"effort": "low"})
        self.assertEqual(call.call_args.kwargs["max_output_tokens"], 2048)
        self.assertIs(call.call_args.kwargs["store"], False)
        # Settlement input is unchanged: details are never added to the totals.
        self.assertEqual(self.provider.last_usage, (1500, 900))

    def test_effort_is_accepted_by_the_pinned_sdk(self):
        from typing import get_args
        from openai.types.shared import ReasoningEffort
        allowed = {value for item in get_args(ReasoningEffort) for value in get_args(item)}
        self.assertIn(openai_responses.REASONING_EFFORT, allowed)

    def test_knowledge_path(self):
        self.responses.parse.return_value = self.incomplete()
        with self.assertLogs(LOGGER, "INFO") as logs, self.assertRaises(ProviderOutputLimited):
            self.provider.generate_knowledge(question="What is AI?", language="en")
        self.check(self.responses.parse)
        self.assertTrue(any("reasoning=640" in line for line in logs.output))

    def test_grounded_path(self):
        self.responses.parse.return_value = self.incomplete()
        with self.assertLogs(LOGGER, "INFO") as logs, self.assertRaises(ProviderInvalidResponse):
            self.provider.generate(question="What is AI?", language="en", sources=SOURCES)
        self.check(self.responses.parse)
        self.assertTrue(any("reasoning=640" in line for line in logs.output))

    def test_streaming_path(self):
        self.responses.create.return_value = iter([SimpleNamespace(
            type="response.completed", response=SimpleNamespace(usage=usage(), incomplete_details=None))])
        with self.assertLogs(LOGGER, "INFO") as logs:
            items = list(self.provider.stream_knowledge(question="What is AI?", language="en"))
        self.check(self.responses.create)
        self.assertEqual(items[-1][1].usage, (1500, 900))
        self.assertTrue(any("reasoning=640" in line for line in logs.output))
