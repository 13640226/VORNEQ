"""R5 synthetic export regression: one statement and deterministic PG snapshot."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.ai_core.conversations import repository, service
from apps.ai_core.models import AIConversation, AIMessage, AIMessageFeedback, AIConversationAttachment
from apps.ai_core.tests.test_conversations_v1 import CONV


class ExactEvidenceMixin:
    def run(self, result=None):
        if result is None:
            result = self.defaultTestResult()
        keys = ("failures", "errors", "skipped", "expectedFailures", "unexpectedSuccesses")
        before = {key: len(getattr(result, key, [])) for key in keys}
        print("01BA_R6_START " + self.id(), flush=True)
        ret = super().run(result)
        changed = [key for key in keys if len(getattr(result, key, [])) > before[key]]
        print("01BA_R6_END " + self.id() + " " + (",".join(changed) if changed else "NO_RECORDED_FAILURE"), flush=True)
        return ret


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
class ExportContractTests(ExactEvidenceMixin, TestCase):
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
        full_size = len(json.dumps(service.export(owner, conv.pk), cls=DjangoJSONEncoder).encode("utf-8"))
        for setting, limit in (("MAX_EXPORT_ROWS", 1), ("MAX_EXPORT_BYTES", full_size-1)):
            with self.subTest(setting=setting), patch.object(service, setting, limit):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 413)
                self.assertEqual(response.json(), {"error":"export_too_large"})
                self.assertNotIn("Content-Disposition", response)

    def test_exact_wire_byte_boundary_and_header_only(self):
        owner, conv, msg, att = fixture()
        AIMessage.objects.filter(pk=msg.pk).update(content="سلام 🎵 e\u0301 \"quoted\"")
        self.client.force_login(owner)
        url = reverse("ai_core:conversation-export", args=[conv.pk])
        for empty in (False, True):
            if empty:
                AIMessage.objects.filter(conversation=conv).delete()
                AIConversationAttachment.objects.filter(conversation=conv).delete()
                AIConversation.objects.filter(pk=conv.pk).update(message_count=0)
            full = self.client.get(url)
            self.assertEqual(full.status_code, 200)
            exact = len(full.content)
            with patch.object(service, "MAX_EXPORT_BYTES", exact):
                reply = self.client.get(url)
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.content, full.content)
            with patch.object(service, "MAX_EXPORT_BYTES", exact-1):
                refused = self.client.get(url)
                self.assertEqual(refused.status_code, 413)
                self.assertNotIn("Content-Disposition", refused)

    def test_sql_row_limit_includes_overflow_sentinel(self):
        owner, conv, _, _ = fixture()
        with patch.object(service, "MAX_EXPORT_ROWS", 1):
            with CaptureQueriesContext(connection) as queries:
                with self.assertRaises(service.ExportTooLarge):
                    service.export(owner, conv.pk)
        selects = [q["sql"] for q in queries if "SELECT" in q["sql"].upper()]
        self.assertEqual(len(selects), 1)
        self.assertRegex(selects[0].upper(), r"\bLIMIT\s+3\b")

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
class ExportSnapshotTests(ExactEvidenceMixin, TransactionTestCase):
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


    def test_snapshot_across_fetch_chunks(self):
        owner, conv, _, att = fixture()
        AIMessage.objects.bulk_create([
            AIMessage(conversation=conv, sequence=i, role="user", content="old-"+str(i))
            for i in range(2, 301)
        ], batch_size=100)
        AIConversation.objects.filter(pk=conv.pk).update(message_count=300)

        def writer():
            AIMessage.objects.filter(conversation_id=conv.pk, sequence=300).update(content="new-300")
            AIConversationAttachment.objects.filter(pk=att.pk).delete()
            AIConversationAttachment.objects.create(
                conversation_id=conv.pk, filename="new.pdf", mime_type="application/pdf",
                byte_size=1, sha256="b"*64, extraction_kind="text",
                sections=[{"locator":"page:1","text":"new"}])

        old = self._after_first_row(owner, conv, writer)
        self.assertEqual(len(old["messages"]), 300)
        self.assertEqual(old["messages"][-1]["content"], "old-300")
        self.assertEqual(old["attachments"][0]["filename"], "old.pdf")
        new = service.export(owner, conv.pk)
        self.assertEqual(new["messages"][-1]["content"], "new-300")
        self.assertEqual(new["attachments"][0]["filename"], "new.pdf")


@override_settings(**dict(CONV, VORNEQ_AI_FEEDBACK_ENABLED=True))
class ExportResourceEvidenceTests(ExactEvidenceMixin, TestCase):
    @classmethod
    def setUpClass(cls):
        if sys.version_info[:2] != (3, 12) or connection.vendor != "postgresql":
            raise unittest.SkipTest("Resource evidence requires PostgreSQL 18.7 and Python 3.12")
        if connection.pg_version // 10000 != 18:
            raise unittest.SkipTest("Resource evidence requires PostgreSQL 18")
        if connection.settings_dict["NAME"] != "test_vorneq":
            raise RuntimeError("Unexpected Django test database")
        with connection.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit')")
            if cur.fetchone() != ("test_vorneq", "vorneq", "180007", "on", "on"):
                raise RuntimeError("Unexpected resource qualification runtime")
        super().setUpClass()

    def _seed(self, n):
        owner = get_user_model().objects.create_user(username="r6-resource-owner", password="synthetic-only")
        conv = AIConversation.objects.create(owner=owner, title="resource", message_count=n)
        AIMessage.objects.bulk_create([
            AIMessage(conversation=conv, sequence=i, role="user",
                      content="x"*256 + str(i)) for i in range(1, n+1)
        ], batch_size=250)
        return owner, conv

    @staticmethod
    def _rss_kib():
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
        raise RuntimeError("Linux VmRSS missing")

    def test_10000_export_scoped_python_allocation_and_elapsed(self):
        owner, conv = self._seed(10000)
        # LAB-only database deadline; not a claim about a production timeout.
        with connection.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '30s'")
        self.assertFalse(tracemalloc.is_tracing())
        rss_before = self._rss_kib()
        tracemalloc.start()
        start = time.perf_counter()
        try:
            with CaptureQueriesContext(connection) as queries:
                out = service.export(owner, conv.pk)
            wire = json.dumps(out, cls=DjangoJSONEncoder).encode("utf-8")
            elapsed = time.perf_counter() - start
            current, peak = tracemalloc.get_traced_memory()
            rss_after = self._rss_kib()
        finally:
            tracemalloc.stop()
        print("01BA_R6_RESOURCE " + json.dumps({
            "scenario": "10000_messages_256_ascii_chars_plus_sequence",
            "rows": len(out["messages"]), "wire_bytes": len(wire),
            "seconds_instrumented": elapsed, "python_traced_peak_bytes": peak,
            "python_traced_current_bytes": current, "rss_before_kib": rss_before,
            "rss_after_kib": rss_after, "rss_endpoint_delta_kib": rss_after-rss_before,
            "selects": sum("SELECT" in q["sql"].upper() for q in queries),
            "lab_statement_timeout_ms": 30000,
        }), flush=True)
        self.assertEqual(len(out["messages"]), 10000)
        self.assertEqual([x["sequence"] for x in out["messages"]], list(range(1,10001)))
        self.assertEqual(sum("SELECT" in q["sql"].upper() for q in queries), 1)
        self.assertLessEqual(len(wire), service.MAX_EXPORT_BYTES)

    def test_real_row_limit_boundary_refuses_next_row(self):
        owner, conv = self._seed(service.MAX_EXPORT_ROWS)
        with connection.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '30s'")
        out = service.export(owner, conv.pk)
        self.assertEqual(len(out["messages"]), service.MAX_EXPORT_ROWS)
        AIMessage.objects.create(conversation=conv, sequence=service.MAX_EXPORT_ROWS+1,
                                 role="user", content="extra")
        AIConversation.objects.filter(pk=conv.pk).update(message_count=service.MAX_EXPORT_ROWS+1)
        with self.assertRaises(service.ExportTooLarge):
            service.export(owner, conv.pk)
        self.client.force_login(owner)
        reply = self.client.get(reverse("ai_core:conversation-export", args=[conv.pk]))
        self.assertEqual(reply.status_code, 413)
        self.assertEqual(reply.json(), {"error":"export_too_large"})
        self.assertNotIn("Content-Disposition", reply)
        print("01BA_R6_BOUNDARY " + json.dumps({
            "accepted": service.MAX_EXPORT_ROWS, "refused": service.MAX_EXPORT_ROWS+1,
            "http_status": reply.status_code}), flush=True)
