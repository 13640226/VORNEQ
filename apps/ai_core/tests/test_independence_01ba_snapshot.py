"""R5 synthetic export regression: one statement and deterministic PG snapshot."""
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.ai_core.conversations import repository, service
from apps.ai_core.models import AIConversation, AIMessage, AIMessageFeedback, AIConversationAttachment
from apps.ai_core.tests.test_conversations_v1 import CONV


def fixture():
    owner = get_user_model().objects.create_user(username="r5-owner", password="synthetic-only")
    conv = AIConversation.objects.create(owner=owner, title="before", selected_model="historical-pin",
                                         message_count=1)
    msg = AIMessage.objects.create(conversation=conv, sequence=1, role="assistant", content="before",
                                   model="historical-actual", status="completed")
    AIMessageFeedback.objects.create(message=msg, rating="like")
    att = AIConversationAttachment.objects.create(
        conversation=conv, filename="old.pdf", mime_type="application/pdf", byte_size=1,
        sha256="a"*64, extraction_kind="text", sections=[{"locator":"page:1","text":"old"}])
    return owner, conv, msg, att


@override_settings(**dict(CONV, VORNEQ_AI_FEEDBACK_ENABLED=True))
class ExportContractTests(TestCase):
    def test_one_statement_and_model_fields(self):
        owner, conv, msg, att = fixture()
        with CaptureQueriesContext(connection) as queries:
            out = service.export(owner, conv.pk)
        selects = [q for q in queries if "SELECT" in q["sql"].upper()]
        self.assertEqual(len(selects), 1)
        self.assertEqual(out["selected_model"], "historical-pin")
        self.assertEqual(out["messages"][0]["model"], "historical-actual")
        self.assertEqual(out["messages"][0]["feedback"], "like")
        self.assertEqual(out["attachments"][0]["sections"], att.sections)

    def test_resource_refusal_has_no_partial_download(self):
        owner, conv, _, _ = fixture()
        self.client.force_login(owner)
        url = reverse("ai_core:conversation-export", args=[conv.pk])
        for setting, limit in (("MAX_EXPORT_ROWS", 1), ("MAX_EXPORT_BYTES", 1024)):
            with self.subTest(setting=setting), patch.object(service, setting, limit):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 413)
                self.assertEqual(response.json(), {"error":"export_too_large"})
                self.assertNotIn("Content-Disposition", response)

    def test_foreign_records_never_included(self):
        owner, conv, _, _ = fixture()
        other = get_user_model().objects.create_user(username="r5-other", password="synthetic-only")
        foreign = AIConversation.objects.create(owner=other, title="foreign", message_count=1)
        AIMessage.objects.create(conversation=foreign, sequence=1, role="user", content="foreign secret")
        with self.assertRaises(repository.ConversationNotFound):
            service.export(owner, foreign.pk)
        self.assertNotIn("foreign secret", str(service.export(owner, conv.pk)))


@override_settings(**dict(CONV, VORNEQ_AI_FEEDBACK_ENABLED=True))
@skipUnless(connection.vendor == "postgresql", "Native PostgreSQL MVCC scenario")
class ExportSnapshotTests(TransactionTestCase):
    def _after_first_row(self, owner, conv, writer):
        original = repository.export_rows

        def interleaved(*args, **kwargs):
            rows = original(*args, **kwargs)
            try:
                first = next(rows)
                self.assertEqual(first["x_kind"], 0)
                yield first
                def work():
                    try:
                        with transaction.atomic():
                            writer()
                    finally:
                        connections.close_all()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(work).result(timeout=15)
                yield from rows
            finally:
                rows.close()

        with patch.object(repository, "export_rows", side_effect=interleaved):
            return service.export(owner, conv.pk)

    def test_committed_rename_finalize_feedback_attachment_change(self):
        owner, conv, msg, att = fixture()

        def writer():
            AIConversation.objects.filter(pk=conv.pk).update(title="after", message_count=2)
            AIMessage.objects.filter(pk=msg.pk).update(content="after", finalized_at=timezone.now())
            AIMessage.objects.create(conversation_id=conv.pk, sequence=2, role="user", content="new")
            AIMessageFeedback.objects.filter(message_id=msg.pk).update(rating="dislike")
            AIConversationAttachment.objects.filter(pk=att.pk).update(sections=[{"text":"after"}])

        old = self._after_first_row(owner, conv, writer)
        self.assertEqual(old["title"], "before")
        self.assertEqual([x["content"] for x in old["messages"]], ["before"])
        self.assertEqual(old["messages"][0]["feedback"], "like")
        self.assertEqual(old["attachments"][0]["sections"], att.sections)
        new = service.export(owner, conv.pk)
        self.assertEqual(new["title"], "after")
        self.assertEqual([x["content"] for x in new["messages"]], ["after", "new"])
        self.assertEqual(new["messages"][0]["feedback"], "dislike")
        self.assertEqual(new["attachments"][0]["sections"], [{"text":"after"}])

    def test_concurrent_permanent_delete_snapshot(self):
        owner, conv, _, _ = fixture()
        cid = conv.pk
        def writer():
            AIConversation.objects.filter(pk=cid).delete()
        old = self._after_first_row(owner, conv, writer)
        self.assertEqual(len(old["messages"]), 1)
        self.assertEqual(len(old["attachments"]), 1)
        with self.assertRaises(repository.ConversationNotFound):
            service.export(owner, cid)
