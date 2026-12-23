"""MEMORY-02: memory page (/memory/) and restore from trash. Offline only."""
import re
from datetime import timedelta
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.audit.models import AuditEvent
from apps.memory import services
from apps.memory.models import MemoryRecord
from apps.memory.page_strings import LABELS, page_labels

from .test_memory_v1 import ON, Base


def page_url(language="en"):
    with translation.override(language):
        return reverse("memory_page")


@override_settings(**ON)
class PageTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.alice)

    def test_flag_off_is_404_and_has_no_link(self):
        with override_settings(VORNEQ_MEMORY_ENABLED=False):
            self.assertEqual(self.client.get(page_url()).status_code, 404)
            self.assertEqual(Client().get(page_url()).status_code, 404)
            self.assertNotContains(self.client.get(reverse("search_page")), 'data-vq-nav-capability="ai.memory"')

    def test_anonymous_is_sent_to_login(self):
        reply = Client().get(page_url())
        self.assertEqual(reply.status_code, 302)
        self.assertIn(reverse("account_login"), reply["Location"])

    def test_only_get(self):
        self.assertEqual(self.client.post(page_url()).status_code, 405)

    def test_private_headers_and_navigation(self):
        reply = self.client.get(page_url())
        self.assertIn("no-store", reply["Cache-Control"])
        self.assertIn("noindex", reply["X-Robots-Tag"])
        self.assertContains(reply, 'data-vq-nav-capability="ai.memory" aria-current="page"')

    def test_three_languages(self):
        for language, direction in (("en", "ltr"), ("de", "ltr"), ("fa", "rtl")):
            with self.subTest(language):
                reply = self.client.get(page_url(language))
                self.assertContains(reply, f'<html lang="{language}" dir="{direction}"')
                self.assertContains(reply, LABELS[language]["title"])
                self.assertContains(reply, LABELS[language]["consent_text"])

    def test_page_holds_no_note_content(self):
        self.grant(self.alice)
        services.create_memory(self.alice, content="zebra-marker-note")
        self.assertNotContains(self.client.get(page_url()), "zebra-marker-note")

    def test_says_whether_chat_uses_notes(self):
        self.assertContains(self.client.get(page_url()), LABELS["en"]["used"])
        with override_settings(VORNEQ_MEMORY_CONTEXT_ENABLED=False):
            self.assertContains(self.client.get(page_url()), LABELS["en"]["unused"])

    def test_no_inline_script(self):
        html = self.client.get(page_url()).content.decode()
        for attributes in re.findall(r"<script([^>]*)>", html):
            self.assertTrue("src=" in attributes or 'type="application/json"' in attributes, attributes)
        self.assertNotRegex(html, r"\son[a-z]+=")


@override_settings(**ON)
class RestoreTests(Base):
    def setUp(self):
        super().setUp()
        self.grant(self.alice)
        self.record = services.create_memory(self.alice, content="likes green tea")
        self.client.force_login(self.alice)
        self.url = reverse("memory:restore", args=[self.record.pk])

    def restore(self, client=None):
        return (client or self.client).post(self.url, data="{}", content_type="application/json")

    def test_restore_is_audited_and_works_without_consent(self):
        services.delete_memory(self.alice, self.record.pk)
        services.set_consent(self.alice, grant=False)
        reply = self.restore()
        self.assertEqual(reply.status_code, 200)
        self.assertIsNone(reply.json()["memory"]["deleted_at"])
        self.assertEqual(services.list_memories(self.alice)[1], 1)
        event = AuditEvent.objects.filter(event_name="memory.record.changed").latest("pk")
        self.assertEqual(event.reason_code, "USER_RESTORED")

    def test_live_foreign_and_expired_are_404(self):
        self.assertEqual(self.restore().status_code, 404)
        services.delete_memory(self.alice, self.record.pk)
        bob = Client()
        bob.force_login(self.bob)
        self.assertEqual(self.restore(bob).status_code, 404)
        MemoryRecord.objects.filter(pk=self.record.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.restore().status_code, 404)
        self.assertIsNotNone(MemoryRecord.objects.get(pk=self.record.pk).deleted_at)

    def test_duplicate_stays_in_trash(self):
        services.delete_memory(self.alice, self.record.pk)
        services.create_memory(self.alice, content="likes green tea")
        reply = self.restore()
        self.assertEqual((reply.status_code, reply.json()["error"]), (409, "duplicate_memory"))
        self.assertEqual(services.list_memories(self.alice, trash=True)[1], 1)

    def test_guards(self):
        services.delete_memory(self.alice, self.record.pk)
        self.assertEqual(self.restore(Client()).status_code, 401)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(self.restore(strict).status_code, 403)
        with override_settings(VORNEQ_MEMORY_ENABLED=False):
            self.assertEqual(self.restore().status_code, 404)


class CopyTests(SimpleTestCase):
    def test_same_keys_and_placeholders(self):
        fields = lambda text: sorted(re.findall(r"\{\w+\}", text))
        base = LABELS["en"]
        for language, labels in LABELS.items():
            self.assertEqual(set(labels), set(base), language)
            self.assertEqual(set(labels["script"]), set(base["script"]), language)
            for source, target in ((base, labels), (base["script"], labels["script"])):
                for key, value in source.items():
                    if key != "script":
                        self.assertTrue(target[key].strip(), key)
                        self.assertEqual(fields(target[key]), fields(value), (language, key))

    def test_unknown_language_falls_back_and_defaults_stay_unchanged(self):
        self.assertEqual(page_labels("xx", always=3, days=30)["title"], LABELS["en"]["title"])
        self.assertIn("{days}", LABELS["en"]["trash_hint"])

    def test_script_uses_known_texts_and_never_html(self):
        source = Path(finders.find("memory/memory.js")).read_text(encoding="utf-8")
        for key in re.findall(r"\btext\.([a-z_]+)", source):
            self.assertIn(key, LABELS["en"]["script"])
        self.assertNotRegex(source, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|localStorage|eval\(")
