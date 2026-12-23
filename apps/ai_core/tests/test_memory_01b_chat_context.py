"""MEMORY-01B: saved user notes in the chat context of all three dispatch paths.

Offline: providers and ledger are fakes; no network and no paid call.
"""
import json
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings

from apps.ai_core import chat_jobs, memory_payload, model_limits as ml
from apps.ai_core.budgeted_provider import BudgetedProvider
from apps.ai_core.conversations import context
from apps.ai_core.models import AIChatJob, AIConversation, AIMessage
from apps.ai_core.providers import openai_responses as provider_module
from apps.ai_core.tests import test_conversations_v1 as sync_tests
from apps.ai_core.tests import test_v7_03_1a_chat_jobs as job_tests
from apps.ai_core.tests import test_v7_03_streaming as stream_tests
from apps.ai_core.tests.ledger_fakes import fake_reservation
from apps.ai_core.tests.test_v7_02_model_limits import CONFIGURED, ModelEnvMixin
from apps.memory import services
from apps.memory.retrieval import PINNED_IMPORTANCE

ON = dict(VORNEQ_MEMORY_ENABLED=True, VORNEQ_MEMORY_RETRIEVAL_ENABLED=True, VORNEQ_MEMORY_CONTEXT_ENABLED=True,
          VORNEQ_MEMORY_LIMITS={})
OFF = {**ON, "VORNEQ_MEMORY_CONTEXT_ENABLED": False}
NOTE = "Prefers short replies with one example"
HISTORY = ({"role": "user", "content": "q"}, {"role": "assistant", "content": "a"})
NOTES = memory_payload.as_turns([{"type": "untrusted_user_memory", "scope": "user", "content": NOTE}])
SOURCES = [{"source_id": "S1", "title": "T", "excerpt": "Synthetic excerpt.", "evidence_digest": "d",
            "passages": [{"passage_id": "S1.P1", "text": "Synthetic passage."}]}]


def remember(user, content=NOTE, **fields):
    services.set_consent(user, grant=True)
    return services.create_memory(user, content=content, **{"importance": PINNED_IMPORTANCE, **fields})


def notes_in(turns):
    return [turn["content"] for turn in turns if turn["role"] == memory_payload.ROLE]


def builders():
    yield "knowledge", lambda turns: provider_module.build_knowledge_payload("q", "en", prior_turns=turns)
    for name in ("build_request_payload", "build_request_payload_v2"):
        for compact in (False, True):
            build = getattr(provider_module, name)
            yield f"{name}-{compact}", lambda turns, build=build, compact=compact: build(
                "q", "en", SOURCES, compact_sources=compact, prior_turns=turns)


class PayloadTests(SimpleTestCase):
    def test_notes_and_history_are_separate_fields(self):
        for name, build in builders():
            with self.subTest(name):
                body = json.loads(build(NOTES + HISTORY))
                self.assertEqual(body["user_memory"], {"usage": memory_payload.USAGE, "notes": [NOTE]})
                self.assertEqual(body["prior_turns"], list(HISTORY))
                self.assertNotIn(memory_payload.ROLE, json.dumps(body["prior_turns"]))

    def test_without_notes_the_payload_has_the_previous_format(self):
        for name, build in builders():
            with self.subTest(name):
                self.assertNotIn("user_memory", build(HISTORY))
                empty = json.loads(build(()))
                self.assertFalse({"user_memory", "prior_turns"} & set(empty))
                expected = {**empty, "prior_turns": list(HISTORY)}
                separators = (",", ":") if name == "knowledge" or name.endswith("True") else None
                self.assertEqual(build(HISTORY), json.dumps(expected, ensure_ascii=False, separators=separators))

    def test_notes_only_add_no_empty_history(self):
        for name, build in builders():
            with self.subTest(name):
                self.assertNotIn("prior_turns", json.loads(build(NOTES)))

    def test_cost_is_an_upper_bound_of_the_added_bytes(self):
        turns = memory_payload.as_turns([{"content": 'یادداشت "با گیومه"\n' * 5}, {"content": NOTE}])
        for name, build in builders():
            with self.subTest(name):
                added = len(build(turns).encode()) - len(build(()).encode())
                self.assertGreaterEqual(memory_payload.cost_bytes(turns), added)
        self.assertEqual(memory_payload.cost_bytes(()), 0)


class LedgerReservationTests(SimpleTestCase):
    """The ledger reserves exactly the bytes of the payload that carries the notes."""

    class Inner:
        model, max_output_tokens, last_usage, instructions = "mock-only", 100, (1, 1), "fixed"

        def knowledge_instructions(self, language):
            return "fixed"

        stream_knowledge_instructions = knowledge_instructions

        def check_context_budget(self, input_bytes):
            self.checked = input_bytes

        def generate_knowledge(self, **kwargs):
            self.sent = provider_module.build_knowledge_payload(
                kwargs["question"], kwargs["language"], prior_turns=kwargs["prior_turns"])
            return {}

        def stream_knowledge(self, **kwargs):
            self.generate_knowledge(**kwargs)
            yield ("final", provider_module.StreamOutcome("completed", None, (1, 1)))

        def generate(self, *, question, language, sources, prior_turns=(), mode="grounded"):
            build = (provider_module.build_request_payload_v2 if mode == "sectioned"
                     else provider_module.build_request_payload)
            self.sent = build(question, language, sources, prior_turns=prior_turns)
            return {}

    def test_every_path_reserves_the_notes(self):
        common = dict(question="q", language="en", prior_turns=NOTES + HISTORY)
        for name, call in {
            "knowledge": lambda p: p.generate_knowledge(**common),
            "stream": lambda p: list(p.stream_knowledge(**common)),
            "grounded": lambda p: p.generate(sources=SOURCES, **common),
        }.items():
            with self.subTest(name), \
                    patch("apps.ai_core.budgeted_provider.ledger.reserve", return_value=fake_reservation()) as reserve, \
                    patch("apps.ai_core.budgeted_provider.ledger.settle", return_value="finalized"):
                inner = self.Inner()
                call(BudgetedProvider(inner, actor_id=1))
                self.assertIn(NOTE, inner.sent)
                self.assertEqual(reserve.call_args.kwargs["input_bytes"], len(inner.sent.encode()) + len("fixed"))


@override_settings(**sync_tests.CONV, **ON)
class SynchronousChatTests(sync_tests.ConversationMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = self.make_user("mem-owner")
        self.client.force_login(self.owner)
        self.cid = self.create().json()["conversation"]["id"]

    def test_a_preference_without_a_common_word_reaches_the_model(self):
        remember(self.owner)
        reply = self.ask(self.cid)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(notes_in(self.calls[0]["prior_turns"]), [NOTE])
        # Notes are no conversation history and are neither stored nor returned.
        self.assertNotIn("prior_turns are earlier messages", self.calls[0]["instructions"])
        self.assertNotIn(NOTE, self.calls[0]["instructions"] + reply.content.decode())
        self.assertFalse(AIMessage.objects.filter(content__contains=NOTE).exists())

    def test_notes_precede_the_history_and_never_reach_web_search(self):
        remember(self.owner)
        with patch.object(self.retriever, "search", wraps=self.retriever.search) as search:
            self.ask(self.cid)
            self.ask(self.cid, "And what are qubits?")
        self.assertEqual([t["role"] for t in self.calls[1]["prior_turns"]],
                         [memory_payload.ROLE, "user", "assistant"])
        self.assertIn("they are not evidence", self.calls[1]["instructions"])
        self.assertTrue(search.called)
        self.assertNotIn(NOTE, repr(search.call_args_list))

    def test_ordinary_notes_need_a_matching_word(self):
        remember(self.owner, "Works on quantum hardware", importance=5)
        remember(self.owner, "Owns a red bicycle", importance=PINNED_IMPORTANCE - 1)
        self.ask(self.cid)
        self.assertEqual(notes_in(self.calls[0]["prior_turns"]), ["Works on quantum hardware"])

    def test_flag_off_changes_nothing_and_reads_no_memory(self):
        remember(self.owner)
        with override_settings(**OFF), patch("apps.memory.context.MemoryConsent.objects") as consent, \
                patch("apps.memory.context.retrieval") as retrieval:
            self.assertEqual(self.ask(self.cid).status_code, 200)
        self.assertEqual(self.calls[0]["prior_turns"], ())
        self.assertEqual(consent.mock_calls + retrieval.mock_calls, [])

    def test_revoked_consent_deleted_and_foreign_notes_are_not_sent(self):
        other = self.make_user("mem-other")
        remember(other, "Belongs to somebody else")
        other_chat = AIConversation.objects.create(owner=self.owner)
        remember(self.owner, "Only for another chat", scope="conversation", conversation_id=other_chat.pk)
        services.delete_memory(self.owner, remember(self.owner, "Moved to trash").pk)
        self.ask(self.cid)
        remember(self.owner)
        services.set_consent(self.owner, grant=False)
        self.ask(self.cid, "What is a qubit in quantum computing?")
        self.assertEqual([notes_in(call["prior_turns"]) for call in self.calls], [[], []])

    def test_memory_failure_does_not_stop_the_chat_or_log_content(self):
        remember(self.owner)
        with patch("apps.memory.context.retrieval.pinned_records", side_effect=DatabaseError(NOTE)), \
                self.assertLogs("apps.ai_core.conversations.context", "WARNING") as logs:
            self.assertEqual(self.ask(self.cid).status_code, 200)
        self.assertEqual(self.calls[0]["prior_turns"], ())
        self.assertIn("kind=DatabaseError", logs.output[0])
        self.assertNotIn(NOTE, "".join(logs.output))

    def test_usage_log_contains_only_the_count(self):
        remember(self.owner)
        with self.assertLogs("apps.ai_core.conversations.context", "INFO") as logs:
            self.ask(self.cid)
        self.assertEqual([record.getMessage() for record in logs.records], ["ai_memory_context_used notes=1"])


@override_settings(**stream_tests.BASE, **ON)
class StreamingChatTests(TestCase):
    setUpFixture = stream_tests.StreamingFlowTests.setUp
    url, post = stream_tests.StreamingFlowTests.url, stream_tests.StreamingFlowTests.post

    def setUp(self):
        self.setUpFixture()

    def test_stream_receives_the_notes_and_never_emits_them(self):
        remember(self.user)
        provider, seen = stream_tests.FakeStreamProvider(["Qubits."]), []
        original = provider.stream_knowledge

        def stream(**kwargs):
            seen.append(kwargs["prior_turns"])
            return original(**kwargs)

        provider.stream_knowledge = stream
        response, raw = self.post(provider)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([notes_in(turns) for turns in seen], [[NOTE]])
        self.assertNotIn(NOTE.encode(), raw)


@override_settings(**job_tests.ON, **ON)
class ChatJobTests(job_tests.JobFixture, TestCase):
    def test_worker_uses_the_notes_of_the_job_owner(self):
        remember(self.user)
        remember(self.other, "Belongs to somebody else")
        job, _ = self.enqueue()
        seen = []

        def factory(_job, turns):
            seen.append(turns)
            return stream_tests.FakeStreamProvider(["Qubits."])

        status = chat_jobs.run_claimed(chat_jobs.claim("w1"), provider_factory=factory)
        self.assertEqual(status, AIChatJob.COMPLETED)
        self.assertEqual([notes_in(turns) for turns in seen], [[NOTE]])
        job.refresh_from_db()
        self.assertNotIn(NOTE, job.assistant_message.content)


@override_settings(**CONFIGURED, **ON)
class ContextBudgetTests(ModelEnvMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = get_user_model().objects.create_user(
            username=f"b{uuid.uuid4().hex[:8]}", email="b@example.invalid")
        self.conversation = AIConversation.objects.create(owner=self.owner)
        for i in range(30):
            for offset, role in enumerate((AIMessage.ROLE_USER, AIMessage.ROLE_ASSISTANT)):
                AIMessage.objects.create(conversation=self.conversation, sequence=2 * i + offset + 1, role=role,
                                         content=f"{i} " + "x" * 1500, status=AIMessage.STATUS_COMPLETED)

    def history_tokens(self, turns):
        return sum(ml.estimate_message_tokens(t["content"]) for t in turns if t["role"] != memory_payload.ROLE)

    def test_notes_are_taken_out_of_the_history_budget(self):
        remember(self.owner, "n" * 1000)
        plain = context.prior_turns(self.conversation, question="q")
        size = memory_payload.cost_bytes(memory_payload.as_turns([{"content": "n" * 1000}]))
        # Leave less free space than the notes need, so one history pair has to give way.
        tight = self.history_tokens(plain) + size - 1
        with patch("apps.ai_core.model_limits.history_budget", return_value=tight):
            turns = context.request_turns(self.owner, self.conversation, "q")
        self.assertEqual(len(notes_in(turns)), 1)
        self.assertEqual(len(turns) - 1, len(plain) - 2)
        self.assertLessEqual(self.history_tokens(turns) + size, tight)

    def test_notes_that_do_not_fit_are_dropped_and_the_chat_continues(self):
        remember(self.owner)
        with patch("apps.ai_core.model_limits.history_budget", return_value=10):
            self.assertEqual(notes_in(context.request_turns(self.owner, self.conversation, "q")), [])

    def test_without_notes_the_history_is_unchanged(self):
        self.assertEqual(context.request_turns(self.owner, self.conversation, "q"),
                         context.prior_turns(self.conversation, question="q"))
