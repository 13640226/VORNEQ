"""CHAT-SOURCES-01: sources first, uncited knowledge second, one provider call either way."""
import json
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from apps.ai_core import sources_first
from apps.ai_core.models import AIMessage
from apps.ai_core.tests.test_global_ai_api import FakeRetriever, good_output
from apps.ai_core.tests import test_v7_03_streaming as v7
from apps.ai_core.web_retrieval import RetrievalTimeout, WebEvidence

ON = dict(VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=True, VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED=True)
RETRIEVER = "apps.ai_core.views_global.default_retriever"
QUESTION = "What is quantum computing?"


def page(title="Quantum computing", excerpt=None, key="1"):
    return WebEvidence(f"web:wikipedia:en:{key}", title, f"https://en.wikipedia.org/wiki/P{key}", "Wikipedia (en)",
                       excerpt or "[SYNTHETIC] Quantum computing uses quantum states to process information in new ways.",
                       "2026-12-23T12:00:00+00:00")


class Provider(v7.FakeStreamProvider):
    """Counts both kinds of paid calls."""

    def __init__(self, grounded=None):
        super().__init__(["Uncited ", "answer."])
        self.grounded, self.grounded_calls = grounded or good_output, 0

    def generate(self, *, question, language, sources, prior_turns=(), mode="grounded"):
        self.grounded_calls += 1
        return self.grounded(sources, language)

    @property
    def paid(self):
        return self.calls + self.grounded_calls


class IsLookupTests(SimpleTestCase):
    def test_single_questions(self):
        for language, text, expected in (
                ("en", QUESTION, True), ("en", "What is Python?", True), ("de", "Was ist Photosynthese?", True),
                ("fa", "چرا آسمان آبی است؟", True), ("de", "Wie viele Planeten gibt es?", True),
                ("en", "Write a poem about the sea", False), ("en", "How do I sort a list in Python?", False),
                ("de", "Schreibe eine E-Mail an meinen Chef", False), ("de", "Übersetze das ins Englische", False),
                ("fa", "یک ایمیل رسمی بنویس", False), ("en", "x " * 150, False), ("en", "line one\nline two", False)):
            with self.subTest(text=text[:40]):
                self.assertIs(sources_first.is_lookup(text, language), expected)

    def test_follow_ups_never_search_for_the_wrong_subject(self):
        from apps.ai_core.chat_strings import FOLLOWUPS
        for language, chips in FOLLOWUPS.items():
            for text in chips.split("|"):
                with self.subTest(text=text):
                    self.assertFalse(sources_first.is_lookup(text, language, has_history=True))
        self.assertFalse(sources_first.is_lookup("Wann wurde er geboren?", "de", has_history=True))
        self.assertTrue(sources_first.is_lookup("Wann wurde er geboren?", "de", has_history=True,
                                                search_question="einstein geboren"))
        self.assertTrue(sources_first.is_lookup("Wie viele Planeten gibt es?", "de", has_history=True))


class FlagTests(SimpleTestCase):
    def test_needs_both_flags_and_exact_true(self):
        for general, first, expected in ((True, True, True), (False, True, False), (True, False, False),
                                         (True, "true", False)):
            with override_settings(VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=general,
                                   VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED=first):
                self.assertIs(sources_first.enabled(), expected)

    def test_flag_off_never_searches(self):
        with override_settings(VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=True, VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED=False):
            self.assertIsNone(sources_first.find(QUESTION, "en", retriever_factory=lambda: self.fail("searched")))

    def test_weak_match_is_not_a_source(self):
        weak = FakeRetriever((page("Steam engine", "[SYNTHETIC] Computing history mentions many early machines and engineers."),))
        outcome, found = sources_first.lookup("quantum entanglement photon computing", "en", retriever_factory=lambda: weak)
        self.assertEqual((outcome, found), ("none", None))

    def test_personal_data_is_never_sent_to_the_search(self):
        from apps.ai_core.web_retrieval import WikipediaRetriever
        wiki = WikipediaRetriever(fetch=lambda *a, **k: self.fail("network"))
        outcome, _found = sources_first.lookup("Who is max@example.com?", "en", retriever_factory=lambda: wiki)
        self.assertEqual(outcome, "unavailable")

    def test_log_has_only_a_fixed_outcome(self):
        with override_settings(**ON), self.assertLogs("apps.ai_core.sources_first", "INFO") as logs:
            sources_first.find(QUESTION, "en", retriever_factory=lambda: FakeRetriever((page(),)))
        self.assertEqual(logs.records[0].getMessage(), "ai_sources_first outcome=found")

    def test_free_check_command_never_calls_a_model(self):
        out = StringIO()
        with patch("apps.ai_core.views_global.default_retriever", return_value=FakeRetriever((page(),))), \
                patch("apps.ai_core.views_global.paid_text_provider", side_effect=AssertionError("paid")):
            call_command("ai_sources_check", question=QUESTION, language="en", stdout=out)
            call_command("ai_sources_check", sample=True, stdout=out)
        self.assertIn("found       en  " + QUESTION + "  ->  Quantum computing", out.getvalue())
        self.assertIn("/20 ", out.getvalue())
        self.assertIn("MODEL_CALLS=0", out.getvalue())


@override_settings(**{**v7.BASE, **ON})
class SourcesFirstChatTests(v7.StreamingFlowTests):
    """Runs every existing stream test with the flag on (search finds nothing), plus the new cases."""

    def setUp(self):
        super().setUp()
        nothing = patch(RETRIEVER, return_value=FakeRetriever(()))
        nothing.start()
        self.addCleanup(nothing.stop)

    def ask(self, provider, retriever, stream=True, question=QUESTION):
        with patch(RETRIEVER, return_value=retriever):
            if stream:
                _response, raw = self.post(provider, question=question)
                return raw
            with patch("apps.ai_core.views_global.paid_text_provider", return_value=provider):
                return self.client.post(reverse("ai_core:conversation-messages", args=[self.conversation.id]),
                                        data=json.dumps({"question": question, "language": "en"}),
                                        content_type="application/json").json()

    def last(self):
        return AIMessage.objects.filter(role=AIMessage.ROLE_ASSISTANT).latest("sequence")

    def final(self, raw):
        events = v7.frames(raw if isinstance(raw, bytes) else b"".join(raw))
        return [e["type"] for e in events], events[-1]["payload"].get("response")

    def test_stream_with_sources_is_checked_and_costs_one_call(self):
        provider, retriever = Provider(), FakeRetriever((page(),))
        types, body = self.final(self.ask(provider, retriever))
        self.assertEqual(types, ["response.created", "response.completed"])
        self.assertEqual(body["mode"], "grounded_draft")
        self.assertEqual(body["citations"][0]["url"], "https://en.wikipedia.org/wiki/P1")
        self.assertEqual((provider.paid, provider.grounded_calls, len(retriever.calls)), (1, 1, 1))
        self.assertEqual(self.last().status, AIMessage.STATUS_COMPLETED)
        self.assertTrue(self.last().citations)

    def test_stream_without_sources_still_streams(self):
        for retriever in (FakeRetriever(()), FakeRetriever(error=RetrievalTimeout("t"))):
            provider = Provider()
            types, body = self.final(self.ask(provider, retriever))
            self.assertIn("response.delta", types)
            self.assertEqual((body["mode"], body["citations"], provider.paid), ("model_knowledge", [], 1))

    def test_unsupported_number_keeps_the_paid_answer_without_sources(self):
        def invented(sources, language):
            return dict(good_output(sources, language), answer="It was invented in 1742.")
        provider = Provider(invented)
        _types, body = self.final(self.ask(provider, FakeRetriever((page(),))))
        self.assertEqual((body["mode"], body["answer"], body["citations"], body["verified"]),
                         ("model_knowledge", "It was invented in 1742.", [], False))
        self.assertEqual(provider.paid, 1)

    def test_unknown_citation_is_never_shown_as_a_source(self):
        def forged(sources, language):
            out = good_output(sources, language)
            out["citations"][0] = dict(out["citations"][0], source_id="S9")
            return out
        _types, body = self.final(self.ask(Provider(forged), FakeRetriever((page(),))))
        self.assertEqual((body["mode"], body["citations"]), ("model_knowledge", []))

    def test_forged_status_or_link_is_still_rejected(self):
        for change in ({"verified": True}, {"answer": "See https://evil.invalid in 1742."}):
            def bad(sources, language, change=change):
                return dict(good_output(sources, language), **change)
            _types, body = self.final(self.ask(Provider(bad), FakeRetriever((page(),))))
            self.assertIsNone(body)
            self.assertEqual(self.last().status, AIMessage.STATUS_INSUFFICIENT)

    def test_task_goes_straight_to_the_model(self):
        retriever = FakeRetriever((page(),))
        provider = Provider()
        _types, body = self.final(self.ask(provider, retriever, question="Write a poem about quantum computing"))
        self.assertEqual((body["mode"], retriever.calls, provider.paid), ("model_knowledge", [], 1))

    def test_json_path_decides_the_same_way(self):
        provider, retriever = Provider(), FakeRetriever((page(),))
        body = self.ask(provider, retriever, stream=False)
        self.assertEqual((body["mode"], provider.paid, len(retriever.calls)), ("grounded_draft", 1, 1))
        provider.generate_knowledge = lambda **_kw: {"answer": "Uncited.", "language": "en"}
        body = self.ask(provider, FakeRetriever(()), stream=False)
        self.assertEqual((body["mode"], body["citations"], provider.grounded_calls), ("model_knowledge", [], 1))

    def test_flag_off_keeps_the_old_behaviour(self):
        retriever, provider = FakeRetriever((page(),)), Provider()
        with override_settings(VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED=False):
            _types, body = self.final(self.ask(provider, retriever))
        self.assertEqual((body["mode"], retriever.calls), ("model_knowledge", []))
