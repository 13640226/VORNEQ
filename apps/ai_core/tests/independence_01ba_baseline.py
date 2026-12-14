"""Synthetic native export baseline. NOT a production or migration script."""
import hashlib
import json
import time
import uuid
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from apps.ai_core.conversations import service, repository
from apps.ai_core.models import AIConversation, AIMessage, AIConversationAttachment
from apps.ai_core.tests.test_conversations_v1 import CONV
from apps.ai_core.tests.test_global_ai_api import NoNetworkMixin


@override_settings(**CONV)
class NativeExportBaselineTests(NoNetworkMixin, TestCase):
    def setUp(self):
        super().setUp()
        # Extra check; the outer runner MUST independently verify disposable DB
        # and network identity BEFORE Django creates or migrates any database.
        self.assertEqual(connection.vendor, "postgresql")
        self.assertEqual(connection.settings_dict["NAME"], "test_vorneq")
        self.owner = get_user_model().objects.create_user(
            username="lab-01ba-owner", email="lab-01ba-owner@example.invalid",
            password="synthetic-only")
        self.other = get_user_model().objects.create_user(
            username="lab-01ba-other", email="lab-01ba-other@example.invalid",
            password="synthetic-only")

    def _fixture(self, n):
        c = AIConversation.objects.create(
            owner=self.owner, title="Synthetic export", language="fa",
            selected_model="synthetic-historical-model", message_count=n)
        text = "\u0633\u0644\u0627\u0645\u200c\u062f\u0646\u06cc\u0627 | Deutsch e\u0301 | English \U0001f3b5"
        # Deliberately seed historic data directly, without bypassing a live
        # product admission path or invoking a provider.
        AIMessage.objects.bulk_create([
            AIMessage(conversation=c, sequence=i, role="user" if i % 2 else "assistant",
                      content=f"{i}:{text}", status=AIMessage.STATUS_COMPLETED)
            for i in range(1, n+1)
        ], batch_size=250)
        return c, text

    def _check_count(self, n):
        c, text = self._fixture(n)
        import resource
        start = time.perf_counter()
        with CaptureQueriesContext(connection) as queries:
            out = service.export(self.owner, c.id)
        wire = json.dumps(out, ensure_ascii=False).encode("utf-8")
        print("01BA_METRIC " + json.dumps({
            "scenario": n, "returned": len(out["messages"]),
            "seconds": time.perf_counter()-start, "json_utf8_bytes": len(wire),
            "queries": len(queries), "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }), flush=True)
        self.assertEqual(out["selected_model"], c.selected_model)
        self.assertEqual(len(out["messages"]), n, "silent truncation or incomplete export")
        self.assertEqual([x["sequence"] for x in out["messages"]], list(range(1,n+1)))
        self.assertEqual([x["content"] for x in out["messages"]], [f"{i}:{text}" for i in range(1,n+1)])

    def test_owner_denied_exact_exception(self):
        c, _ = self._fixture(1)
        with self.assertRaises(repository.ConversationNotFound):
            service.export(self.other, c.id)
        with self.assertRaises(repository.ConversationNotFound):
            service.export(self.owner, uuid.uuid4())

    def test_cross_owner_http_404(self):
        c, _ = self._fixture(1)
        self.client.force_login(self.other)
        response = self.client.get(reverse("ai_core:conversation-export", args=[c.id]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error":"not_found"})

    def test_own_trash_export_preserves_history(self):
        c, _ = self._fixture(1)
        service.move_to_trash(self.owner, c.id)
        self.assertEqual(len(service.export(self.owner, c.id)["messages"]), 1)
        with self.assertRaises(repository.ConversationNotFound):
            service.export(self.other, c.id)

    def test_attachment_metadata_and_sections(self):
        c, _ = self._fixture(1)
        raw=b"synthetic"
        row=AIConversationAttachment.objects.create(
            conversation=c, filename="synthetic.pdf", mime_type="application/pdf",
            byte_size=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
            extraction_kind="text", sections=[{"text":"synthetic extracted text"}])
        data=service.export(self.owner,c.id)["attachments"]
        self.assertEqual(len(data),1)
        for key in ("filename","mime_type","byte_size","sha256","sections"):
            self.assertEqual(data[0][key],getattr(row,key))
        self.assertFalse(data[0]["provider_sent"])

    def test_attachment_historical_nine_complete(self):
        c, _ = self._fixture(0)
        for i in range(9):
            raw=f"synthetic-{i}".encode()
            AIConversationAttachment.objects.create(
                conversation=c,filename=f"synthetic-{i}.pdf",mime_type="application/pdf",
                byte_size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                extraction_kind="text",sections=[{"text":raw.decode()}])
        self.assertEqual(len(service.export(self.owner,c.id).get("attachments",[])),9,
                         "silent historical attachment truncation")

    def test_export_count_00000(self):
        self._check_count(0)

    def test_export_count_00001(self):
        self._check_count(1)

    def test_export_count_00499(self):
        self._check_count(499)

    def test_export_count_00500(self):
        self._check_count(500)

    def test_export_count_00999(self):
        self._check_count(999)

    def test_export_count_01000(self):
        self._check_count(1000)

    def test_export_count_01001(self):
        self._check_count(1001)

    def test_export_count_10000(self):
        self._check_count(10000)
