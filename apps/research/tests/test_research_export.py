"""K-01a, part 3: JSON and Markdown. Numbers refer to the acceptance tests in the design."""
import hashlib
import json
import re
import uuid
from unittest import mock, skipUnless

from django.core.cache import cache
from django.db import connection
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.ai_core.conversations import repository as conversations
from apps.ai_core.models import AIConversation, AIConversationAttachment, AIMessage
from apps.core.models import Identity
from apps.documents.identity_resolver import IdentityResolver
from apps.documents.models import Document, DocumentAccess, DocumentAuditLog
from apps.documents.services import DocumentService
from apps.notes.models import Note
from apps.notes.services import NoteService
from apps.research import export
from apps.research.models import ProjectItem, ResearchProject
from apps.research.services import NotFound, ResearchService as Research

from .test_research_pages import Pages
from .test_research_service import things

SOURCE = {"source_id": "S1", "title": "Working memory", "url": "https://de.wikipedia.org/wiki/Ged%C3%A4chtnis",
          "publisher": "Wikipedia", "evidence_quote": "A quote.", "retrieved_at": "2026-12-01",
          "evidence_digest": "INTERNAL", "source_key": "INTERNAL",
          "passages": [{"passage_id": "S1.P1", "quote": "A longer quote.", "section_indices": [0]}]}


class ExportCase(Pages):
    """Anna's project with one document, one note and one chat with a source and a file."""

    def setUp(self):
        super().setUp()
        cache.clear()
        Document.objects.update(content="Document text")
        Note.objects.update(content="Note text")
        for kind in ("document", "conversation"):
            Research.add_item(user=self.anna, project_id=self.project.pk, revision=self.revision(), kind=kind,
                              object_id=self.own[kind].pk, comment=f"why {kind}")
        chat = self.own["conversation"]
        AIMessage.objects.create(conversation=chat, sequence=1, role="user", content="A question")
        AIMessage.objects.create(conversation=chat, sequence=2, role="assistant", content="An answer", citations=[SOURCE],
                                 model="INTERNAL", request_id=uuid.uuid4(), ledger_reservation_id=uuid.uuid4())
        AIMessage.objects.create(conversation=chat, sequence=3, role="assistant", content="Half", status="failed",
                                 error_code="INTERNAL")
        AIConversationAttachment.objects.create(
            conversation=chat, filename="PRIVATE.pdf", mime_type="application/pdf", byte_size=1, sha256="a" * 64,
            extraction_kind="pdf")
        allowed = mock.patch("apps.research.export.history_available_for", return_value=True)
        self.chats_allowed = allowed.start()
        self.addCleanup(allowed.stop)

    def download(self, kind="json", texts=True, client=None, language="en"):
        return (client or self.client).post(
            self.url("export", language=language), {"format": kind, **({"texts": "on"} if texts else {})})

    def data(self, **options):
        response = self.download(**options)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content)

    def entry(self, kind, **options):
        return next(entry for entry in self.data(**options)["entries"] if entry["kind"] == kind)


class ContentTests(ExportCase):
    def test_json_holds_the_project_and_its_texts(self):
        data = self.data()
        self.assertEqual(data["format"], "vorneq.research/1")
        self.assertEqual(data["project"]["title"], "Music & reading")
        self.assertEqual(data["project"]["id"], str(self.project.pk))
        self.assertEqual([(e["kind"], e["id"], e["title"], e["comment"]) for e in data["entries"]], [
            ("note", str(self.own["note"].pk), "own note", ""),
            ("document", str(self.own["document"].pk), "own document", "why document"),
            ("conversation", str(self.own["conversation"].pk), "own chat", "why conversation")])
        note, document, chat = data["entries"]
        self.assertEqual((note["content"], document["content"]), ("Note text", "Document text"))
        self.assertEqual([(m["role"], m["content"], m["complete"]) for m in chat["messages"]], [
            ("user", "A question", True), ("assistant", "An answer", True), ("assistant", "Half", False)])
        self.assertEqual(chat["attachments_not_included"], 1)

    def test_sources_are_named_and_marked_as_not_checked(self):
        source = self.entry("conversation")["messages"][1]["sources"][0]
        self.assertEqual(source, {
            "source_id": "S1", "title": "Working memory", "url": SOURCE["url"], "publisher": "Wikipedia",
            "evidence_quote": "A quote.", "retrieved_at": "2026-12-01",
            "passages": [{"passage_id": "S1.P1", "quote": "A longer quote."}]})
        self.assertIs(self.data()["sources_checked"], False)
        text = self.download("markdown").content.decode()
        self.assertIn(f"<{SOURCE['url']}>", text)
        self.assertIn("AI answer, not checked", text)
        self.assertIn("AI answer, not checked – incomplete", text)

    def test_without_texts_only_the_list_leaves(self):
        for kind in ("json", "markdown"):
            text = self.download(kind, texts=False).content.decode()
            for private in ("Document text", "Note text", "A question", "An answer", "Wikipedia"):
                self.assertNotIn(private, text)
            self.assertIn("own document", text)

    def test_nothing_internal_leaves(self):
        """Field by field: whoever adds one has to decide it here."""
        data = self.data()
        self.assertEqual(set(data), {"format", "project", "texts_included", "sources_checked", "entries"})
        self.assertEqual(set(data["project"]), {"id", "title", "question", "revision", "created_at", "updated_at"})
        common = {"kind", "id", "available", "title", "comment", "added_at", "updated_at"}
        for entry, extra in zip(data["entries"], ({"content"}, {"content"}, {"messages", "attachments_not_included"})):
            self.assertEqual(set(entry), common | extra)
        for message in data["entries"][2]["messages"]:
            self.assertLessEqual(set(message), {"role", "complete", "content", "sources"})
        for kind in ("json", "markdown"):
            text = self.download(kind).content.decode()
            identity = str(IdentityResolver.resolve(self.anna).pk)
            for secret in ("INTERNAL", "PRIVATE.pdf", "anna", identity, "/home/", "ledger", "request_id"):
                self.assertNotIn(secret, text)

    def test_r13_the_same_state_gives_the_same_bytes(self):
        for kind, ending in (("json", "json"), ("markdown", "md")):
            first, second = self.download(kind), self.download(kind)
            self.assertEqual(first.content, second.content)
            digest = hashlib.sha256(first.content).hexdigest()
            self.assertEqual(first["X-VORNEQ-Export-SHA256"], digest)
            self.assertEqual(first["Content-Disposition"],
                             f'attachment; filename="vorneq-research-{self.project.pk}-{digest[:12]}.{ending}"')
            self.assertEqual(first["X-Content-Type-Options"], "nosniff")
            self.assertIn("no-store", first["Cache-Control"])
        before = self.download().content
        NoteService.update_note(user=self.anna, note_id=self.own["note"].pk, title="own note", content="changed")
        self.assertNotEqual(before, self.download().content)

    def test_an_empty_project_can_be_exported(self):
        empty = Research.create(user=self.anna, title="Empty")
        for kind in ("json", "markdown"):
            response = self.client.post(self.url("export", empty.pk), {"format": kind, "texts": "on"})
            self.assertContains(response, "Empty")

    def test_markdown_speaks_the_language_of_the_page_and_json_does_not(self):
        for language, word in (("en", "Collection"), ("de", "Sammlung"), ("fa", "مجموعه")):
            self.assertIn(f"## {word} (3)", self.download("markdown", language=language).content.decode())
        self.assertEqual(self.download(language="de").content, self.download(language="fa").content)

    def test_persian_text_is_readable_in_both(self):
        Note.objects.update(content="آیا می‌شود؟\nبله.")
        self.assertIn("آیا می‌شود؟\\nبله.".encode(), self.download().content)
        self.assertIn("> آیا می‌شود؟  \n> بله.".encode(), self.download("markdown").content)


class AccessTests(ExportCase):
    def refused(self, response, status=404):
        self.assertEqual(response.status_code, status)
        self.assertNotIn("Content-Disposition", response)

    def test_r02_foreign_deleted_and_invented_projects(self):
        other = Client()
        other.force_login(self.ben)
        self.refused(self.download(client=other))
        self.refused(self.client.post(self.url("export", uuid.uuid4()), {"format": "json"}))
        with self.assertRaises(NotFound):
            export.collect(user=self.ben, project_id=self.project.pk, texts=True)
        self.post("delete")
        self.refused(self.download())
        self.assertEqual(self.client.get(self.url("export")).status_code, 404)

    def test_r03_r16_r17_sign_in_switch_method_and_token(self):
        self.assertEqual(self.download(client=Client()).status_code, 302)
        with override_settings(VORNEQ_RESEARCH_ENABLED=False):
            self.refused(self.download())
            self.refused(self.download(client=Client()))
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.anna)
        self.refused(self.download(client=strict), 403)
        self.assertContains(self.client.get(self.url("export") + "?format=json&texts=on"), "Export project")
        Identity.objects.filter(pk=IdentityResolver.resolve(self.anna).pk).update(is_active=False)
        self.refused(self.download(), 403)

    def test_ownership_is_asked_again_for_every_object(self):
        """Also for references that should never have got into the table."""
        foreign = things(self.ben, "foreign")
        Document.objects.filter(pk=foreign["document"].pk).update(content="FOREIGN")
        Note.objects.filter(pk=foreign["note"].pk).update(content="FOREIGN")
        AIMessage.objects.create(conversation=foreign["conversation"], sequence=1, role="user", content="FOREIGN")
        DocumentAccess.objects.create(document=foreign["document"], identity=IdentityResolver.resolve(self.anna),
                                      role=DocumentAccess.Role.EDITOR, granted_by=self.ben)
        for kind, thing in foreign.items():
            self.project.items.create(kind=kind, object_id=str(thing.pk))
        for kind in ("json", "markdown"):
            self.assertNotIn(b"foreign", self.download(kind).content.lower())
        self.assertEqual([e["available"] for e in self.data()["entries"]], [True] * 3 + [False] * 3)
        self.assertEqual(DocumentAuditLog.objects.filter(document=foreign["document"], event_type="viewed").count(), 0)

    def test_the_chat_store_itself_refuses_foreign_ids(self):
        ids = [self.own["conversation"].pk]
        self.assertEqual(conversations.owned_messages(self.anna, ids).count(), 3)
        self.assertEqual(conversations.owned_attachment_counts(self.anna, ids), {ids[0]: 1})
        self.assertEqual(conversations.owned_messages(self.ben, ids).count(), 0)
        self.assertEqual(conversations.owned_attachment_counts(self.ben, ids), {})

    def test_r10_things_that_are_gone_leave_no_title_and_no_text(self):
        DocumentService.deactivate_document(user=self.anna, document_id=self.own["document"].pk)
        NoteService.delete_note(user=self.anna, note_id=self.own["note"].pk)
        AIConversation.objects.update(deleted_at=timezone.now())
        for kind in ("json", "markdown"):
            text = self.download(kind).content.decode()
            for private in ("own ", "Document text", "Note text", "A question", "Wikipedia"):
                self.assertNotIn(private, text)
        self.assertEqual([(e["available"], e["title"]) for e in self.data()["entries"]], [(False, None)] * 3)

    def test_invalid_references_do_not_break_the_export(self):
        self.project.items.create(kind="note", object_id="999999999999")
        self.project.items.create(kind="conversation", object_id=str(uuid.uuid4()))
        self.assertEqual([e["available"] for e in self.data()["entries"]], [True] * 3 + [False] * 2)

    def test_chats_follow_the_permission_of_the_chat(self):
        self.chats_allowed.return_value = False
        chat = self.entry("conversation")
        self.assertIs(chat["content_not_available"], True)
        self.assertNotIn("messages", chat)
        text = self.download("markdown").content.decode()
        self.assertNotIn("A question", text)
        self.assertIn("not available at the moment", text)

    def test_reading_is_recorded_but_is_not_a_recent_view(self):
        views = DocumentAuditLog.objects.filter(event_type="viewed")
        self.download(texts=False)
        self.assertEqual(views.count(), 0)
        self.download()
        self.assertEqual([v.metadata for v in views], [{"source": "research_export_v1"}])
        self.assertEqual(DocumentService.personal_home_recently_viewed(user=self.anna), [])

    def test_wrong_choices_give_no_file(self):
        for data in ({}, {"format": "html"}, {"format": ""}):
            self.refused(self.client.post(self.url("export"), data), 400)

    def test_the_originals_and_the_project_stay_as_they_are(self):
        before = self.state(), list(Document.objects.values()), list(Note.objects.values())
        self.download()
        self.assertEqual((self.state(), list(Document.objects.values()), list(Note.objects.values())), before)


class LimitTests(ExportCase):
    def test_r15_too_much_is_refused_and_never_cut(self):
        full = len(self.download().content)
        for kind, model in (("document", Document), ("note", Note), ("chat", AIMessage)):
            with self.subTest(kind=kind), override_settings(VORNEQ_RESEARCH_MAX_EXPORT_BYTES=full + 500):
                saved = dict(model.objects.values_list("pk", "content"))
                model.objects.update(content="x" * (full + 600))
                response = self.download()
                self.assertContains(response, "too large", status_code=413)
                self.assertNotIn("Content-Disposition", response)
                self.assertNotContains(response, "xxxx", status_code=413)
                self.assertEqual(self.download(texts=False).status_code, 200)
                for pk, content in saved.items():
                    model.objects.filter(pk=pk).update(content=content)
        for limit, status in ((full, 200), (full - 1, 413)):
            with override_settings(VORNEQ_RESEARCH_MAX_EXPORT_BYTES=limit):
                self.assertEqual(self.download().status_code, status)

    def test_huge_texts_are_refused_before_they_are_loaded(self):
        Note.objects.update(content="x" * 5000)
        with override_settings(VORNEQ_RESEARCH_MAX_EXPORT_BYTES=3000), connection.execute_wrapper(self.watch):
            self.seen = []
            self.assertEqual(self.download().status_code, 413)
        self.assertFalse([sql for sql in self.seen if re.search(r'SELECT [^()]*"notes_note"\."content"', sql)])

    def test_many_messages_are_refused_while_reading(self):
        AIMessage.objects.update(content="x" * 2000)
        with override_settings(VORNEQ_RESEARCH_MAX_EXPORT_BYTES=3000), self.assertRaisesMessage(export.TooLarge, "messages"):
            export.collect(user=self.anna, project_id=self.project.pk, texts=True)

    @skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
    def test_the_project_cannot_change_during_the_export(self):
        self.seen = []
        with connection.execute_wrapper(self.watch):
            self.download()
        self.assertTrue([sql for sql in self.seen if "FOR UPDATE" in sql and "research_researchproject" in sql])

    def watch(self, execute, sql, params, many, context):
        self.seen.append(sql)
        return execute(sql, params, many, context)

    @override_settings(VORNEQ_RESEARCH_MAX_EXPORT_MESSAGES=2)
    def test_the_number_of_messages_is_limited(self):
        self.assertEqual(self.download().status_code, 413)

    def test_a_refused_export_is_not_recorded_as_reading(self):
        with override_settings(VORNEQ_RESEARCH_MAX_EXPORT_MESSAGES=1):
            self.download()
        self.assertEqual(DocumentAuditLog.objects.filter(event_type="viewed").count(), 0)

    def test_one_export_at_a_time_and_none_without_the_guard(self):
        key = f"vorneq:research-export:{self.anna.pk}"
        cache.add(key, 1)
        self.assertContains(self.download(), "still running", status_code=429)
        cache.delete(key)
        self.assertEqual(self.download().status_code, 200)
        with override_settings(VORNEQ_RESEARCH_MAX_EXPORT_BYTES=10):
            self.assertEqual(self.download().status_code, 413)
        self.assertEqual(self.download().status_code, 200)  # the guard is free again after a refusal
        with mock.patch("apps.research.views.cache.add", side_effect=ConnectionError("redis://SECRET")), \
                self.assertLogs("vorneq.research", "ERROR") as logs:
            self.assertEqual(self.download().status_code, 429)
        self.assertNotIn("SECRET", str(logs.output))


class MarkdownSafetyTests(SimpleTestCase):
    def test_marks_lose_their_meaning(self):
        for text, expected in (
            ("# title", "\\# title"), ("- item", "\\- item"), ("+ item", "\\+ item"), ("===", "\\==="), ("12. x", "12\\. x"),
            ("1) x", "1\\) x"), ("<script>", "&lt;script&gt;"), ("&lt;", "&amp;lt;"), ("**b** _i_", "\\*\\*b\\*\\* \\_i\\_"),
            ("[a](javascript:alert(1))", "\\[a\\](javascript:alert(1))"), ("![x](https://e.org)", "!\\[x\\](<https://e.org>)"),
            ("see https://e.org/a_b?c=d&e.", "see <https://e.org/a_b?c=d&e>."), ("http://e.org/a_b", "http&#58;//e.org/a\\_b"),
            ("https://u:p@e.org", "https&#58;//u:p@e.org"), ("www.e.org", "www&#46;e.org"),
            ("`code`", "\\`code\\`"), ("~~x~~ | $y$", "\\~\\~x\\~\\~ \\| \\$y\\$"), ("{{ x }}", "\\{\\{ x \\}\\}"),
            ("\\", "\\\\"), ("    code", "\u00a0" * 4 + "code"), ("a\x1bb\x00", "a b"), ("a\u202eb", "a(U+202E)b"),
            ("a\u2028# b", "a # b"), ("آیا می‌شود؟", "آیا می‌شود؟"),
        ):
            with self.subTest(text=text):
                self.assertEqual(export._escape(text), expected)

    def test_texts_stay_inside_their_block(self):
        self.assertEqual(export._quote("a\r\n\r\n# b\n> c\r---"), "> a  \n>\n> \\# b  \n> &gt; c  \n> \\---  ")

    def test_only_ordinary_web_addresses(self):
        for url in ("https://example.org/a?b=c&d=%20#e", "https://example.org/a(b)*c", "https://[2001:db8::1]/"):
            self.assertTrue(export._safe_url(url), url)
        for url in ("javascript:alert(1)", "http://example.org", "data:text/html,x", "https://user:pw@example.org/",
                    "https://user@example.org/", "https://", "https://a b", "https://a>b", "https://a\n", "file:///etc/passwd",
                    "//example.org", "https://a/" + "x" * 2001, "https://[bad/", "",
                    "https://a/%00", "https://a/%0d", "https://a/%E2%80%AE"):
            self.assertFalse(export._safe_url(url), url)

    def test_strange_stored_sources_are_survived(self):
        for raw in (None, "x", 5, [], {}, {"title": 5}, {"passages": "x"}, {"passages": [None, {"quote": 1}]}):
            self.assertIsNone(export._source(raw))
        self.assertEqual(export._source({"title": "t", "url": "javascript:alert(1)"}), {"title": "t", "url_refused": True})
        self.assertEqual(export._source({"url": "https://fa.wikipedia.org/wiki/حافظه"})["url"],
                         "https://fa.wikipedia.org/wiki/%D8%AD%D8%A7%D9%81%D8%B8%D9%87")
