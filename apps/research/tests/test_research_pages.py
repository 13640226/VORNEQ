"""K-01a, part 2: the pages. Numbers refer to the table of acceptance tests in the design."""
import os
import re
import subprocess
import sys
import uuid
from datetime import timedelta
from html import unescape
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation

from apps.ai_core.models import AIConversation
from apps.core.models import Identity
from apps.documents.identity_resolver import IdentityResolver
from apps.documents.models import Document, DocumentAccess
from apps.notes.models import Note
from apps.notes.services import NoteService
from apps.platform_shell.registry import PlatformRegistry
from apps.research.models import ProjectItem, ResearchProject
from apps.research.services import ResearchService as Research
from apps.research.vorneq_app import MANIFEST, register

from .test_research_service import person, things

User = get_user_model()
GET_PAGES = ("list", "create", "trash", "project", "edit", "add", "comment", "export")
POST_PAGES = ("create", "edit", "add", "comment", "delete", "restore", "remove", "export", "erase")


@override_settings(VORNEQ_RESEARCH_ENABLED=True, ROOT_URLCONF="apps.research.tests.urls")
class Pages(TestCase):
    def setUp(self):
        self.anna, self.ben = person("anna"), person("ben")
        self.own = things(self.anna, "own")
        self.project = Research.create(user=self.anna, title="Music & reading", question="Does it help?")
        self.item = Research.add_item(
            user=self.anna, project_id=self.project.pk, revision=1, kind="note", object_id=self.own["note"].pk)
        self.client.force_login(self.anna)

    def url(self, name, project=None, item=None, language="en"):
        known = {}
        if name not in ("list", "create", "trash"):
            known["project_id"] = project or self.project.pk
        if name in ("comment", "remove"):
            known["item_id"] = item or self.item.pk
        with translation.override(language):
            return reverse(f"research:{name}", kwargs=known)

    def revision(self):
        return ResearchProject.objects.get(pk=self.project.pk).revision

    def post(self, name, query="", **data):
        data.setdefault("revision", self.revision())
        return self.client.post(self.url(name) + query, data)

    def state(self):
        return list(ResearchProject.objects.order_by("pk").values()), list(ProjectItem.objects.order_by("pk").values())


class AccessTests(Pages):
    def everywhere(self, client, project=None, item=None):
        for name in GET_PAGES:
            yield name, client.get(self.url(name, project, item))
        for name in POST_PAGES:
            yield name, client.post(self.url(name, project, item), {
                "title": "x", "comment": "x", "object_id": self.own["note"].pk, "revision": self.revision()})

    def test_r16_switched_off_nothing_exists_not_even_the_sign_in(self):
        before = self.state()
        with override_settings(VORNEQ_RESEARCH_ENABLED=False):
            for client in (self.client, Client()):
                for name, response in self.everywhere(client):
                    with self.subTest(name=name):
                        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.state(), before)

    def test_r03_visitors_have_to_sign_in(self):
        before = self.state()
        for name, response in self.everywhere(Client()):
            with self.subTest(name=name):
                self.assertEqual(response.status_code, 302)
                self.assertIn("/accounts/login/", response["Location"])
        self.assertEqual(self.state(), before)

    def test_r02_foreign_and_invented_projects_look_the_same(self):
        other = Client()
        other.force_login(self.ben)
        before, answers = self.state(), {}
        for label, project, item in (("foreign", self.project.pk, self.item.pk), ("invented", uuid.uuid4(), uuid.uuid4())):
            answers[label] = [
                (name, response.status_code) for name, response in self.everywhere(other, project, item)
                if name not in ("list", "create", "trash")]
        self.assertEqual(answers["foreign"], answers["invented"])
        self.assertEqual({code for name, code in answers["foreign"]}, {404})
        self.assertEqual(self.state()[1], before[1])
        self.assertEqual(ResearchProject.objects.get(pk=self.project.pk).title, "Music & reading")
        for name in ("list", "trash"):
            self.assertNotContains(other.get(self.url(name)), "Music")

    def test_r02_a_deleted_project_is_only_in_the_trash(self):
        self.post("delete")
        for name in ("project", "edit", "add", "comment"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 404, name)
        self.assertNotContains(self.client.get(self.url("list")), "Music")
        self.assertContains(self.client.get(self.url("trash")), "Music &amp; reading")

    def test_r03_an_account_without_active_identity_gets_an_explanation(self):
        stranger = Client()
        stranger.force_login(User.objects.create_user("unbound"))
        Identity.objects.filter(pk=IdentityResolver.resolve(self.anna).pk).update(is_active=False)
        for client in (stranger, self.client):
            for name, response in self.everywhere(client):
                with self.subTest(name=name):
                    self.assertContains(response, "no active identity", status_code=403)
                    self.assertNotContains(response, "Music", status_code=403)

    def test_r17_changes_need_post_and_a_token(self):
        before = self.state()
        for name in ("delete", "restore", "remove"):
            self.assertEqual(self.client.get(self.url(name)).status_code, 405, name)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.anna)
        for name, response in self.everywhere(strict):
            if response.request["REQUEST_METHOD"] == "POST":
                self.assertEqual(response.status_code, 403, name)
        self.assertEqual(self.state(), before)

    def test_private_pages_are_never_stored(self):
        for name in GET_PAGES:
            response = self.client.get(self.url(name))
            self.assertEqual(response.status_code, 200, name)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertIn("private", response["Cache-Control"])


class ProjectPageTests(Pages):
    def test_create_edit_and_see(self):
        response = self.client.post(self.url("create"), {"title": " New one ", "question": "a\r\nb"})
        project = ResearchProject.objects.get(title="New one")
        self.assertRedirects(response, self.url("project", project.pk))
        self.assertEqual(project.question, "a\nb")
        response = self.client.post(self.url("edit", project.pk), {"title": "Changed", "question": "", "revision": 1}, follow=True)
        self.assertContains(response, "Changed")
        self.assertContains(response, "Project saved.")

    def test_the_project_changed_last_comes_first(self):
        others = [Research.create(user=self.anna, title=f"p{number}") for number in range(5)]
        ResearchProject.objects.filter(pk=self.project.pk).update(updated_at=timezone.now() + timedelta(minutes=1))
        for number, project in enumerate(others):
            ResearchProject.objects.filter(pk=project.pk).update(updated_at=timezone.now() - timedelta(days=number))
        found = re.findall(r"<h2><a [^>]+><bdi>([^<]+)", self.client.get(self.url("list")).content.decode())
        self.assertEqual(found, ["Music &amp; reading", "p0", "p1", "p2", "p3", "p4"])

    def test_invalid_input_is_explained_and_kept(self):
        for data, text in (({"title": ""}, "required"), ({"title": "x" * 201}, "at most 200"),
                           ({"title": "ok", "question": "y" * 2001}, "at most 2000"), ({"title": "a\x1bb"}, "control characters")):
            for name in ("create", "edit"):
                with self.subTest(name=name, text=text):
                    response = self.post(name, **data)
                    self.assertContains(response, text, status_code=400)
                    self.assertContains(response, 'aria-invalid="true"', status_code=400)
        self.assertContains(self.post("edit", title="", question="keep me"), "keep me", status_code=400)
        self.assertEqual(ResearchProject.objects.count(), 1)

    def test_line_breaks_of_a_browser_count_once(self):
        response = self.client.post(self.url("create"), {"title": "long", "question": "a\r\n" * 999 + "ab"})
        self.assertEqual(response.status_code, 302)

    @override_settings(VORNEQ_RESEARCH_MAX_PROJECTS=1)
    def test_the_limit_is_explained(self):
        self.assertContains(self.client.post(self.url("create"), {"title": "x"}), "limit of 1 projects", status_code=409)

    def test_r09_a_second_window_does_not_overwrite(self):
        self.post("edit", title="From window one")
        for revision in (2, "", "-1", "abc", "9" * 30):
            with self.subTest(revision=revision):
                response = self.post("edit", title="From window two", revision=revision)
                self.assertContains(response, "Nothing was saved", status_code=409)
                self.assertContains(response, "From window one", status_code=409)
                self.assertContains(response, 'value="From window two"', status_code=409)
                self.assertContains(response, 'name="revision" value="3"', status_code=409)
        for name in ("delete", "remove"):
            self.assertContains(self.client.post(self.url(name), {"revision": 2}, follow=True), "Nothing was saved")
        self.assertContains(self.post("comment", comment="x", revision=2), "Nothing was saved", status_code=409)
        self.assertEqual(ResearchProject.objects.get().title, "From window one")
        self.assertEqual(ProjectItem.objects.get().comment, "")

    def test_r11_trash_restore_and_the_originals(self):
        response = self.client.post(self.url("delete"), {"revision": self.revision()}, follow=True)
        self.assertContains(response, "moved to the trash")
        ResearchProject.objects.update(deleted_at=timezone.now())
        page = self.client.get(self.url("trash"))
        self.assertContains(page, (timezone.localtime() + timedelta(days=30)).strftime("%Y-%m-%d"))
        self.assertContains(self.client.post(self.url("restore"), {"revision": 1}, follow=True), "Nothing was saved")
        response = self.client.post(self.url("restore"), {"revision": self.revision()}, follow=True)
        self.assertContains(response, "own note")
        self.assertEqual(Note.objects.filter(is_active=True).count(), 1)
        self.assertEqual(Document.objects.filter(is_active=True).count(), 1)
        self.assertEqual(AIConversation.objects.filter(deleted_at=None).count(), 1)

    def test_r14_texts_stay_texts(self):
        nasty = '<script>alert(1)</script>"\'\u202e {{ 7|add:7 }}'
        Research.edit(user=self.anna, project_id=self.project.pk, revision=2, title=nasty, question=nasty)
        Note.objects.update(title=nasty)
        Research.comment_item(user=self.anna, project_id=self.project.pk, revision=3, item_id=self.item.pk, comment=nasty)
        for name in GET_PAGES:
            response = self.client.get(self.url(name) + "?kind=note&q=" + "%3Cscript%3Ealert(1)")
            self.assertNotContains(response, "<script>alert(1)")
        self.assertContains(self.client.get(self.url("project")), "{{ 7|add:7 }}")


class EraseTests(Pages):
    """AR-05: deleting a project for good, only out of the trash and only after asking."""

    def setUp(self):
        super().setUp()
        Research.delete(user=self.anna, project_id=self.project.pk, revision=self.revision())

    def erase(self, client=None, **data):
        return (client or self.client).post(self.url("erase"), {"revision": self.revision(), "confirm": "on", **data}, follow=True)

    def originals(self):
        return (list(Document.objects.values()), list(Note.objects.values()), list(AIConversation.objects.values()))

    def test_after_the_confirmation_the_project_is_gone_and_the_originals_stay(self):
        other = Research.create(user=self.anna, title="other")
        before = self.originals()
        self.assertContains(self.client.get(self.url("trash")), self.url("erase"))
        page = self.client.get(self.url("erase"))
        for text in ("Music &amp; reading", "1 entry", "you cannot undo it", "stay where they are"):
            self.assertContains(page, text)
        response = self.erase()
        self.assertRedirects(response, self.url("trash"))
        self.assertContains(response, "deleted for good")
        self.assertEqual(list(ResearchProject.objects.all()), [other])
        self.assertEqual(ProjectItem.objects.count(), 0)
        self.assertEqual(self.originals(), before)
        self.assertEqual(self.client.get(self.url("erase")).status_code, 404)

    def test_nothing_happens_without_the_confirmation(self):
        before = self.state()
        self.client.get(self.url("erase") + "?confirm=on")
        for data in ({}, {"confirm": ""}, {"confirm": "false"}):
            response = self.client.post(self.url("erase"), {"revision": self.revision(), **data})
            self.assertContains(response, "Please tick the box", status_code=400)
        self.assertEqual(self.state(), before)

    def test_an_outdated_page_asks_again_with_an_empty_box(self):
        Research.restore(user=self.anna, project_id=self.project.pk, revision=self.revision())
        Research.edit(user=self.anna, project_id=self.project.pk, revision=self.revision(), title="Newer", question="")
        Research.delete(user=self.anna, project_id=self.project.pk, revision=self.revision())
        before = self.state()
        for revision in (3, "", "-1", "abc"):
            response = self.erase(revision=revision)
            self.assertContains(response, "Nothing was saved", status_code=409)
            self.assertContains(response, "Newer", status_code=409)
            self.assertNotContains(response, "checked", status_code=409)
        self.assertEqual(self.state(), before)

    def test_a_project_outside_the_trash_cannot_be_deleted_for_good(self):
        Research.restore(user=self.anna, project_id=self.project.pk, revision=self.revision())
        before = self.state()
        self.assertEqual(self.client.get(self.url("erase")).status_code, 404)
        self.assertEqual(self.erase().status_code, 404)
        self.assertEqual(self.state(), before)

    def test_other_people_visitors_and_forged_requests_change_nothing(self):
        other, strict = Client(), Client(enforce_csrf_checks=True)
        other.force_login(self.ben)
        strict.force_login(self.anna)
        before = self.state()
        self.assertEqual(other.get(self.url("erase")).status_code, 404)
        self.assertEqual(self.erase(other).status_code, 404)
        self.assertEqual(other.post(self.url("erase", uuid.uuid4()), {"confirm": "on", "revision": 1}).status_code, 404)
        self.assertIn("/accounts/login/", Client().post(self.url("erase"), {"confirm": "on"})["Location"])
        self.assertEqual(self.erase(strict).status_code, 403)
        with override_settings(VORNEQ_RESEARCH_ENABLED=False):
            self.assertEqual(self.client.get(self.url("erase")).status_code, 404)
            self.assertEqual(self.erase().status_code, 404)
        self.assertEqual(self.state(), before)

    @override_settings(VORNEQ_RESEARCH_MAX_PROJECTS=1)
    def test_it_makes_room_for_a_new_project(self):
        self.assertEqual(self.client.post(self.url("create"), {"title": "new"}).status_code, 409)
        self.erase()
        self.assertEqual(self.client.post(self.url("create"), {"title": "new"}).status_code, 302)

    def test_the_question_is_asked_in_three_languages(self):
        for language, words in (("en", "Delete for good"), ("de", "Endgültig löschen"), ("fa", "حذف دائمی")):
            page = self.client.get(self.url("erase", language=language))
            self.assertContains(page, words)
            self.assertIn("no-store", page["Cache-Control"])
            self.assertEqual(len(re.findall(r"<h1\b", page.content.decode())), 1)


class CollectionPageTests(Pages):
    def test_r04_choose_add_comment_and_remove(self):
        page = self.client.get(self.url("add") + "?kind=document")
        self.assertContains(page, "own document")
        self.assertNotContains(page, "own note")
        response = self.client.post(self.url("add") + "?kind=document&q=own",
                                    {"object_id": self.own["document"].pk, "revision": 2})
        self.assertEqual(response["Location"], self.url("add") + "?kind=document&q=own&page=1")
        page = self.client.get(response["Location"])
        self.assertContains(page, "In the project")
        self.assertNotContains(page, 'name="object_id"')
        self.post("add", "?kind=conversation", object_id=self.own["conversation"].pk)
        self.assertEqual(ProjectItem.objects.count(), 3)
        self.assertContains(self.client.post(self.url("comment"), {"comment": "main source", "revision": self.revision()},
                                             follow=True), "main source")
        response = self.client.post(self.url("remove"), {"revision": self.revision()}, follow=True)
        self.assertContains(response, "The original is unchanged")
        self.assertNotContains(response, "own note")
        self.assertTrue(Note.objects.get().is_active)

    def test_r05_foreign_things_are_neither_listed_nor_added(self):
        foreign = things(self.ben, "foreign")
        DocumentAccess.objects.create(document=foreign["document"], identity=IdentityResolver.resolve(self.anna),
                                      role=DocumentAccess.Role.EDITOR, granted_by=self.ben)
        for kind, thing in foreign.items():
            with self.subTest(kind=kind):
                page = self.client.get(self.url("add") + f"?kind={kind}&q=f")
                self.assertNotContains(page, "foreign")
                foreign_answer = self.post("add", f"?kind={kind}", object_id=thing.pk)
                invented = uuid.uuid4() if kind == "conversation" else 10**9
                self.assertEqual(foreign_answer.status_code, 404)
                self.assertEqual(self.post("add", f"?kind={kind}", object_id=invented).status_code, 404)
        self.assertEqual(ProjectItem.objects.count(), 1)

    def test_r10_things_that_are_gone_show_no_title(self):
        Note.objects.update(title="VERY PRIVATE")
        NoteService.delete_note(user=self.anna, note_id=self.own["note"].pk)
        for name, query in (("project", ""), ("comment", ""), ("add", "?kind=note")):
            self.assertNotContains(self.client.get(self.url(name) + query), "VERY PRIVATE")
        self.assertContains(self.client.get(self.url("project")), "No longer available")
        self.assertEqual(self.post("remove").status_code, 302)
        self.assertEqual(ProjectItem.objects.count(), 0)

    @override_settings(VORNEQ_RESEARCH_MAX_ITEMS=1)
    def test_the_limit_is_explained(self):
        response = self.client.post(self.url("add") + "?kind=document",
                                    {"object_id": self.own["document"].pk, "revision": 2}, follow=True)
        self.assertContains(response, "maximum of 1 entries")

    def test_long_lists_have_pages(self):
        for number in range(25):
            NoteService.create_note(user=self.anna, title=f"note {number:02}", content="")
        first = self.client.get(self.url("add") + "?kind=note&q=note")
        second = self.client.get(self.url("add") + "?kind=note&q=note&page=2")
        titles = [set(re.findall(r"<bdi>(note \d\d|own note)</bdi>", page.content.decode())) for page in (first, second)]
        self.assertEqual([len(found) for found in titles], [20, 6])
        self.assertFalse(titles[0] & titles[1])
        self.assertContains(first, "Older")
        self.assertNotContains(second, "Older")

    def test_strange_addresses_are_harmless(self):
        for query in ("?kind=artifact", "?page=0", "?page=-1", "?page=999999", "?page=abc", "?q=%00", "?q=%ff", "?q=" + "x" * 900,
                      "?kind=note&q=%25", "?kind=%00"):
            with self.subTest(query=query[:20]):
                self.assertEqual(self.client.get(self.url("add") + query).status_code, 200)
        self.assertEqual(self.post("add", "?kind=note", object_id="\x00").status_code, 404)

    def test_chats_are_linked_only_where_the_person_can_open_them(self):
        Research.add_item(user=self.anna, project_id=self.project.pk, revision=2, kind="conversation",
                          object_id=self.own["conversation"].pk)
        link = f"c={self.own['conversation'].pk}"
        self.assertNotContains(self.client.get(self.url("project")), link)
        with mock.patch("apps.ai_core.presentation.navigation_context",
                        return_value={"chat_destination": "/api/ai/v1/chat/"}):
            self.assertContains(self.client.get(self.url("project")), f"/api/ai/v1/chat/?lang=en&amp;{link}")

    def test_r18_the_number_of_queries_does_not_grow(self):
        def count(name):
            with CaptureQueriesContext(connection) as queries:
                self.client.get(self.url(name))
            return len(queries)
        before = [count(name) for name in ("list", "project", "add")]
        for number in range(10):
            note = NoteService.create_note(user=self.anna, title=f"n{number}", content="")
            Research.add_item(user=self.anna, project_id=self.project.pk, revision=self.revision(), kind="note", object_id=note.pk)
            Research.create(user=self.anna, title=f"p{number}")
        self.assertEqual([count(name) for name in ("list", "project", "add")], before)


class RenderedFormTests(Pages):
    """Sends exactly what the forms on the pages contain, with the token check switched on."""

    def submit(self, client, page, target, **typed):
        html = client.get(page).content.decode()
        for attributes, body in re.findall(r'<form ([^>]*method="post"[^>]*)>(.*?)</form>', html, re.S):
            action = re.search(r'action="([^"]*)"', attributes)
            action = unescape(action[1]) if action else page
            if action.split("?")[0] == target:
                hidden = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', body))
                response = client.post(action, {**hidden, **typed}, follow=True)
                self.assertEqual(response.status_code, 200)
                return response
        self.fail(f"{page} has no form for {target}")

    def test_the_whole_way_through_the_pages(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.anna)
        url = self.url
        self.submit(client, url("create"), url("create"), title="Second")
        self.assertTrue(ResearchProject.objects.filter(title="Second").exists())
        self.submit(client, url("edit"), url("edit"), title="Renamed", question="")
        self.submit(client, url("add") + "?kind=document", url("add"))
        self.assertEqual(ProjectItem.objects.count(), 2)
        self.submit(client, url("comment"), url("comment"), comment="read first")
        self.assertEqual(ProjectItem.objects.get(pk=self.item.pk).comment, "read first")
        self.submit(client, url("project"), url("remove"))
        self.assertFalse(ProjectItem.objects.filter(pk=self.item.pk).exists())
        self.submit(client, url("project"), url("delete"))
        self.assertIsNotNone(ResearchProject.objects.get(pk=self.project.pk).deleted_at)
        self.submit(client, url("trash"), url("restore"))
        project = ResearchProject.objects.get(pk=self.project.pk)
        self.assertEqual((project.title, project.deleted_at), ("Renamed", None))
        self.submit(client, url("project"), url("delete"))
        self.submit(client, url("erase"), url("erase"), confirm="on")
        self.assertFalse(ResearchProject.objects.filter(pk=self.project.pk).exists())


class LanguageTests(Pages):
    def test_r01_every_page_in_three_languages_and_both_directions(self):
        words = {"en": ("ltr", "My research", "Add something"), "de": ("ltr", "Meine Forschung", "Etwas hinzufügen"),
                 "fa": ("rtl", "پژوهش‌های من", "افزودن")}
        for language, (direction, title, add) in words.items():
            for name in GET_PAGES:
                with self.subTest(language=language, name=name):
                    response = self.client.get(self.url(name, language=language))
                    self.assertContains(response, f'<html lang="{language}" dir="{direction}"')
                    self.assertEqual(len(re.findall(r"<h1\b", response.content.decode())), 1)
            self.assertContains(self.client.get(self.url("list", language=language)), title)
            self.assertContains(self.client.get(self.url("project", language=language)), add)

    def test_no_english_sentence_is_left_in_german_or_persian(self):
        english = {re.sub(r"<[^>]+>|\s+", " ", text).strip() for name in GET_PAGES for text in
                   re.findall(r'<section class="rs".*?</section>', self.client.get(self.url(name)).content.decode(), re.S)}
        words = {word for text in english for word in re.findall(r"\b(?:your|you|the|project|projects|trash|Add|Save)\b", text)}
        self.assertTrue(words)
        for language in ("de", "fa"):
            for name in GET_PAGES:
                page = self.client.get(self.url(name, language=language)).content.decode()
                text = " ".join(re.sub(r"<[^>]+>", " ", part) for part in re.findall(r'<section class="rs".*?</section>', page, re.S))
                self.assertFalse(words & set(re.findall(r"\b\w+\b", text)), (language, name))


class RegistrationTests(SimpleTestCase):
    def test_registers_only_with_the_exact_flag(self):
        for value, expected in ((False, False), (None, False), ("true", False), (1, False), (True, True)):
            target = PlatformRegistry()
            with override_settings(VORNEQ_RESEARCH_ENABLED=value):
                self.assertIs(register(target), expected)
            self.assertEqual(target.get("research") is not None, expected)
        self.assertTrue(MANIFEST.requires_authentication)

    def test_r16_a_real_start_has_routes_only_with_the_flag(self):
        code = ("from django.urls import reverse, NoReverseMatch\n"
                "try: print('ROUTE', reverse('research:list'))\n"
                "except NoReverseMatch: print('ROUTE none')")
        for value, expected in ((None, "ROUTE none"), ("false", "ROUTE none"), ("true", "ROUTE /fa/research/")):
            env = {key: val for key, val in os.environ.items() if key != "VORNEQ_RESEARCH_ENABLED"}
            if value:
                env["VORNEQ_RESEARCH_ENABLED"] = value
            done = subprocess.run([sys.executable, "manage.py", "shell", "-c", code], cwd=settings.BASE_DIR, env=env,
                                  capture_output=True, text=True, timeout=120)
            self.assertIn(expected, done.stdout, done.stderr[-500:])
