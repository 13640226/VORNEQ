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
from apps.ai_core.web_retrieval import (USER_AGENT, RetrievalError, RetrievalRateLimited, RetrievalTimeout,
                                        WebEvidence, safe_get_json)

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
        self.fallback_allowed = 0

    def allow_unsourced_fallback(self):
        self.fallback_allowed += 1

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
        for text in ("Who is max@example.com?", "Who called me from +49 151 23456789?"):
            with self.subTest(text=text):
                self.assertEqual(sources_first.lookup(text, "en", retriever_factory=lambda: wiki), ("unavailable", None))
        outcome, _found = sources_first.lookup(QUESTION, "en", search_question="max@example.com computing",
                                               has_history=True, retriever_factory=lambda: wiki)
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
        self.assertIn("found        en  " + QUESTION + "  ->  Quantum computing", out.getvalue())
        self.assertIn("/20 ", out.getvalue())
        self.assertIn("MODEL_CALLS=0", out.getvalue())


# Titles and order as returned by the public search on 2026-12-23; the texts are synthetic.
RECORDED = (
    ("de", "Wie funktioniert eine Solarzelle?", "solarzelle",
     ["Solarzelle", "Organische Solarzelle", "Maximum Power Point Tracking"], ["Solarzelle"]),
    ("de", "Wer war Johannes Gutenberg?", "johannes gutenberg",
     ["Johannes Gutenberg", "Johannes Gutenberg-Universität Mainz", "Gutenberg-Bibel"], ["Johannes Gutenberg"]),
    ("de", "Wie entsteht ein Regenbogen?", "regenbogen",
     ["Regenbogen", "Radio Regenbogen", "Regenbogen (Begriffsklärung)"], ["Regenbogen"]),
    ("en", "Who was Ada Lovelace?", "ada lovelace",
     ["Ada Lovelace", "Ada Lovelace (microarchitecture)", "Ada Lovelace Day"], ["Ada Lovelace"]),
    ("en", "How do vaccines work?", "vaccines", ["Vaccine", "The Vaccines", "COVID-19 vaccine"], ["Vaccine"]),
    ("en", "What causes tides?", "tides", ["Tide", "Tides Foundation", "The Prince of Tides"], ["Tide"]),
    ("en", "How many moons does Jupiter have?", "moons jupiter",
     ["Moons of Jupiter", "Galilean moons", "Jupiter"], ["Moons of Jupiter"]),
    ("fa", "حافظ در چه قرنی زندگی می\u200cکرد؟", "حافظ",
     ["حافظ", "وحشی (مجموعه نمایش خانگی)"], ["حافظ"]),
    ("fa", "ابن\u200cسینا که بود؟", "ابن\u200cسینا", ["ابن سینا", "فهرست آثار ابن سینا"], ["ابن سینا"]),
)


class SubjectTests(SimpleTestCase):
    def found(self, language, question, items):
        items = tuple(WebEvidence(f"web:wikipedia:{language}:{n}", title, f"https://{language}.wikipedia.org/wiki/P{n}",
                                  "Wikipedia", text, "2026-12-23T12:00:00+00:00")
                      for n, (title, text) in enumerate(items, 1))
        retriever = FakeRetriever(items)
        outcome, found = sources_first.lookup(question, language, retriever_factory=lambda: retriever)
        return retriever.calls[0][0], outcome, [s["title"] for s in found.sources] if found else []

    def test_recorded_searches_keep_only_the_article_about_the_subject(self):
        for language, question, query, titles, expected in RECORDED:
            with self.subTest(question=question):
                filler = "[SYNTHETIC] " + "x" * 130 + " " + query + " "
                self.assertEqual(self.found(language, question, [(t, filler + t) for t in titles]),
                                 (query, "found", expected))

    def test_article_that_only_mentions_the_subject_is_not_a_source(self):
        text = "[SYNTHETIC] Eine Armbanduhr mit Lichtantrieb. " + "Uhren und Werke. " * 8 + "Sie nutzt eine Solarzelle."
        self.assertEqual(self.found("de", "Wie funktioniert eine Solarzelle?", [("Citizen Eco-Drive", text)])[1:],
                         ("none", []))

    def test_every_keyword_of_a_short_question_must_occur(self):
        text = "[SYNTHETIC] Als Himmel wird die Ansicht bezeichnet, die sich einem Betrachter beim Blick nach oben bietet."
        self.assertEqual(self.found("de", "Warum ist der Himmel blau?", [("Himmel (planetar)", text)])[1:], ("none", []))

    def test_list_is_never_the_source(self):
        text = "[SYNTHETIC] این یک فهرست درباره پایتخت استرالیا است و هیچ توضیحی درباره خود شهر نمی\u200cدهد."
        self.assertEqual(self.found("fa", "پایتخت استرالیا کجاست؟",
                                    [("فهرست کتابخانه\u200cهای قلمرو پایتخت استرالیا", text)])[1:], ("none", []))

    def test_synonym_in_the_first_words_counts(self):
        text = "[SYNTHETIC] زمین\u200cلرزه یا زلزله لرزش ناگهانی سطح زمین است که با آزاد شدن انرژی رخ می\u200cدهد."
        self.assertEqual(self.found("fa", "زلزله چگونه رخ می\u200cدهد؟", [("زمین\u200cلرزه", text)]),
                         ("زلزله", "found", ["زمین\u200cلرزه"]))

    def test_rate_limit_is_reported_and_user_agent_has_a_contact_url(self):
        limited = FakeRetriever(error=RetrievalRateLimited("rate limited"))
        self.assertEqual(sources_first.lookup(QUESTION, "en", retriever_factory=lambda: limited), ("rate_limited", None))
        self.assertRegex(USER_AGENT, r"^VORNEQ-GlobalAI/[0-9.]+ \(https://github\.com/13640226/VORNEQ;")

        class Connection:
            status = 429

            def __init__(self, *args):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                return self

            def close(self):
                pass
        for status, error in ((429, RetrievalRateLimited), (503, RetrievalError)):
            Connection.status = status
            with self.assertRaises(error):
                safe_get_json("en.wikipedia.org", "/w/api.php", {}, allowed_hosts=frozenset({"en.wikipedia.org"}),
                              resolver=lambda *a, **k: [(0, 0, 0, "", ("208.80.154.224", 443))], connection_class=Connection)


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

    def test_article_without_the_explanation_gives_a_real_uncited_answer(self):
        """CHAT-SOURCES-03: "Why are there seasons?" got "the source does not explain it"."""
        def from_knowledge(sources, language):
            return dict(good_output(sources, language), answer="Because the axis of the Earth is tilted.", citations=[])
        provider = Provider(from_knowledge)
        _types, body = self.final(self.ask(provider, FakeRetriever((page(),))))
        self.assertEqual((body["mode"], body["answer"], body["citations"], body["verified"]),
                         ("model_knowledge", "Because the axis of the Earth is tilted.", [], False))
        self.assertEqual((provider.paid, provider.fallback_allowed), (1, 1))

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


class UnsourcedFallbackInstructionTests(SimpleTestCase):
    """CHAT-SOURCES-03: the rule is sent only with sources-first requests and is reserved for."""

    def provider(self, **options):
        from apps.ai_core.providers.openai_responses import OpenAIResponsesProvider
        return OpenAIResponsesProvider(model="synthetic-model", timeout_s=10, max_output_tokens=256, **options)

    def test_rule_is_off_by_default_and_added_last(self):
        for mode, expected in (("grounded", "citations=[]"), ("sectioned", "passage_ids=[]")):
            inner = self.provider(response_stage2_enabled=True)
            before = inner.instructions_for(QUESTION, "en", mode=mode)
            self.assertNotIn("FINAL RULE", before)
            inner.allow_unsourced_fallback()
            after = inner.instructions_for(QUESTION, "en", mode=mode)
            self.assertTrue(after.startswith(before + " FINAL RULE"))
            self.assertIn(expected, after)

    def test_budget_wrapper_passes_it_to_the_reserved_instructions(self):
        from apps.ai_core.budgeted_provider import BudgetedProvider
        inner = self.provider()
        BudgetedProvider(inner, actor_id=1).allow_unsourced_fallback()
        self.assertIn("FINAL RULE", inner.instructions_for(QUESTION, "en"))
        BudgetedProvider(object(), actor_id=1).allow_unsourced_fallback()  # other providers: no effect

    def test_sectioned_answer_without_passages_is_shown_uncited(self):
        from apps.ai_core.engine.global_grounded import _unsourced
        output = {"language": "en", "sections": [{"kind": "answer", "heading": "", "text": "The axis is tilted.",
                                                  "passage_ids": []}],
                  "model_status": "generated", "grounded_status": "proposed", "verified": False, "error_code": ""}
        body = _unsourced(output, "en", 1000)
        self.assertEqual((body["mode"], body["answer"], body["citations"]), ("model_knowledge", "The axis is tilted.", []))
