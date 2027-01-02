"""K-01a, part 1. Numbers refer to docs/architecture/FORSCHUNGSPROJEKT_K01A_V1.md, section 11."""
import threading
import time
import uuid
from datetime import timedelta
from io import StringIO
from unittest import mock, skipUnless

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, close_old_connections, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.ai_core.models import AIConversation
from apps.audit.models import AuditEvent
from apps.core import account_deletion
from apps.core.models import Identity, UserIdentity
from apps.core.services.registry import register_user_identity
from apps.documents.identity_resolver import IdentityResolver
from apps.documents.models import Document, DocumentAccess, DocumentAuditLog
from apps.documents.services import DocumentService
from apps.notes.models import Note
from apps.notes.services import NoteService
from apps.research import services
from apps.research.models import ProjectItem, ResearchProject
from apps.research.services import Conflict, Invalid, LimitReached, NotFound, ResearchService as Research

User = get_user_model()


def person(name):
    user = User.objects.create_user(name)
    register_user_identity(user)
    return user


def things(user, label):
    """One document, note and conversation: {kind: object}."""
    return {
        "document": DocumentService.create_document(user=user, title=f"{label} document", content="x"),
        "note": NoteService.create_note(user=user, title=f"{label} note", content="x"),
        "conversation": AIConversation.objects.create(owner=user, title=f"{label} chat"),
    }


class Base(TestCase):
    def setUp(self):
        self.anna, self.ben = person("anna"), person("ben")
        self.project = Research.create(user=self.anna, title="Music", question="Does it help?\nWhen?")

    def revision(self, project=None):
        return ResearchProject.objects.get(pk=(project or self.project).pk).revision

    def add(self, kind, object_id, user=None, **extra):
        return Research.add_item(user=user or self.anna, project_id=self.project.pk, revision=self.revision(),
                                 kind=kind, object_id=object_id, **extra)

    def titles(self):
        return [entry.title for entry in Research.overview(user=self.anna, project_id=self.project.pk)[1]]


class ProjectTests(Base):
    def test_r01_create_edit_and_read(self):
        Research.edit(user=self.anna, project_id=self.project.pk, revision=1, title="  موسیقی  ", question="")
        project = Research.get(user=self.anna, project_id=self.project.pk)
        self.assertEqual((project.title, project.question, project.revision), ("موسیقی", "", 2))
        self.assertEqual(list(Research.projects(user=self.anna)), [project])
        self.assertEqual(list(Research.projects(user=self.ben)), [])

    def test_r01_texts_have_limits(self):
        for title in ("", "   ", "x" * 201, "a\nb", "a\x00b", "a\ud800", None, 5):
            with self.subTest(title=title), self.assertRaises(Invalid):
                Research.create(user=self.anna, title=title)
        for question in ("x" * 2001, "a\x1bb", None):
            with self.subTest(question=question), self.assertRaises(Invalid):
                Research.edit(user=self.anna, project_id=self.project.pk, revision=1, title="ok", question=question)
        self.assertEqual(ResearchProject.objects.get().revision, 1)

    def test_r02_foreign_deleted_and_invented_projects_answer_alike(self):
        item = self.add("note", NoteService.create_note(user=self.anna, title="n", content="").pk)
        gone = Research.create(user=self.ben, title="gone")
        Research.delete(user=self.ben, project_id=gone.pk, revision=1)
        before = list(ResearchProject.objects.order_by("pk").values()), list(ProjectItem.objects.values())
        for project_id in (self.project.pk, gone.pk, uuid.uuid4(), "nonsense", "", None):
            known = {"user": self.ben, "project_id": project_id}
            calls = [
                lambda: Research.get(**known),
                lambda: Research.overview(**known),
                lambda: Research.edit(**known, revision=2, title="x", question=""),
                lambda: Research.add_item(**known, revision=2, kind="note", object_id="1"),
                lambda: Research.comment_item(**known, revision=2, item_id=item.pk, comment="x"),
                lambda: Research.remove_item(**known, revision=2, item_id=item.pk),
                lambda: Research.delete(**known, revision=2),
            ]
            if project_id != gone.pk:
                calls.append(lambda: Research.restore(**known, revision=2))
            for number, call in enumerate(calls):
                with self.subTest(project_id=project_id, call=number), self.assertRaises(NotFound) as caught:
                    call()
                self.assertEqual(str(caught.exception), "project")
        self.assertEqual(
            before, (list(ResearchProject.objects.order_by("pk").values()), list(ProjectItem.objects.values())))

    def test_r02_an_item_is_only_found_in_its_own_project(self):
        item = self.add("note", NoteService.create_note(user=self.anna, title="n", content="").pk)
        other = Research.create(user=self.anna, title="other")
        for item_id in (item.pk, uuid.uuid4(), "nonsense"):
            with self.subTest(item_id=item_id), self.assertRaises(NotFound):
                Research.remove_item(user=self.anna, project_id=other.pk, revision=1, item_id=item_id)
        self.assertTrue(ProjectItem.objects.filter(pk=item.pk).exists())

    def test_r03_needs_an_active_identity(self):
        Identity.objects.filter(pk=IdentityResolver.resolve(self.anna).pk).update(is_active=False)
        for user in (self.anna, User.objects.create_user("unbound"), AnonymousUser(), None):
            with self.subTest(user=str(user)):
                for call in (lambda: Research.get(user=user, project_id=self.project.pk),
                             lambda: Research.projects(user=user),
                             lambda: Research.create(user=user, title="x")):
                    with self.assertRaises(PermissionDenied):
                        call()

    def test_r09_an_outdated_change_writes_nothing(self):
        note = NoteService.create_note(user=self.anna, title="n", content="")
        item = self.add("note", note.pk)
        row = ResearchProject.objects.values().get()
        known = {"user": self.anna, "project_id": self.project.pk}
        for revision in (1, 3, "2", None, True):
            for call in (
                lambda: Research.edit(**known, revision=revision, title="x", question=""),
                lambda: Research.add_item(**known, revision=revision, kind="note", object_id=note.pk),
                lambda: Research.comment_item(**known, revision=revision, item_id=item.pk, comment="x"),
                lambda: Research.remove_item(**known, revision=revision, item_id=item.pk),
                lambda: Research.delete(**known, revision=revision),
            ):
                with self.subTest(revision=revision), self.assertRaises(Conflict):
                    call()
        self.assertEqual(ResearchProject.objects.values().get(), row)
        self.assertEqual(ProjectItem.objects.get().comment, "")

    @override_settings(VORNEQ_RESEARCH_MAX_PROJECTS=2)
    def test_the_trash_counts_towards_the_limit(self):
        second = Research.create(user=self.anna, title="second")
        Research.delete(user=self.anna, project_id=second.pk, revision=1)
        with self.assertRaises(LimitReached):
            Research.create(user=self.anna, title="third")
        Research.create(user=self.ben, title="other people are not affected")

    def test_private_data_is_not_in_the_administration_and_has_no_title_as_text(self):
        for model in (ResearchProject, ProjectItem):
            self.assertFalse(admin.site.is_registered(model))
        self.assertNotIn("Music", f"{self.project} {self.project!r}")


class ItemTests(Base):
    def test_r04_own_objects_show_their_title_of_today(self):
        own = things(self.anna, "own")
        for kind, thing in own.items():
            self.add(kind, thing.pk, comment=" why ")
        self.assertEqual(self.titles(), ["own document", "own note", "own chat"])
        self.assertEqual(set(ProjectItem.objects.values_list("comment", flat=True)), {"why"})
        Note.objects.update(title="renamed")
        self.assertEqual(self.titles()[1], "renamed")

    def test_r05_foreign_and_merely_shared_objects_look_invented(self):
        foreign = things(self.ben, "foreign")
        DocumentAccess.objects.create(document=foreign["document"], identity=IdentityResolver.resolve(self.anna),
                                      role=DocumentAccess.Role.EDITOR, granted_by=self.ben)
        cases = [(kind, thing.pk) for kind, thing in foreign.items()]
        cases += [("document", 10**9), ("note", 10**9), ("conversation", uuid.uuid4())]
        for kind, object_id in cases:
            with self.subTest(kind=kind), self.assertRaises(NotFound) as caught:
                self.add(kind, object_id)
            self.assertEqual(str(caught.exception), "object")
        self.assertEqual((ProjectItem.objects.count(), self.revision()), (0, 1))

    def test_r05_a_foreign_reference_in_the_table_still_shows_nothing(self):
        for kind, thing in things(self.ben, "foreign").items():
            self.project.items.create(kind=kind, object_id=str(thing.pk))
        self.assertEqual(self.titles(), [None, None, None])

    def test_r06_unknown_kinds_and_malformed_ids(self):
        for kind in ("artifact", "", None, "Document"):
            with self.subTest(kind=kind), self.assertRaises(Invalid):
                self.add(kind, "1")
        for kind, object_id in (("note", "1 OR 1=1"), ("note", "-1"), ("note", "0"), ("note", "۱"), ("note", "9" * 19),
                                ("note", "9" * 40), ("note", None), ("document", ""), ("conversation", "1")):
            with self.subTest(kind=kind, object_id=object_id), self.assertRaises(NotFound):
                self.add(kind, object_id)
        for row in ({"kind": "artifact", "object_id": "1"}, {"kind": "note", "object_id": ""}):
            with self.subTest(row=row), self.assertRaises(IntegrityError), transaction.atomic():
                self.project.items.create(**row)

    def test_r07_the_same_object_is_added_once_however_it_is_written(self):
        own = things(self.anna, "own")
        first = self.add("note", own["note"].pk, comment="first")
        chat = self.add("conversation", own["conversation"].pk)
        revision = self.revision()
        self.assertEqual(self.add("note", f"00{own['note'].pk}").pk, first.pk)
        self.assertEqual(self.add("conversation", own["conversation"].pk.hex.upper()).pk, chat.pk)
        self.assertEqual((ProjectItem.objects.count(), self.revision()), (2, revision))
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.project.items.create(kind="note", object_id=first.object_id)

    @override_settings(VORNEQ_RESEARCH_MAX_ITEMS=1)
    def test_r08_the_collection_is_limited(self):
        own = things(self.anna, "own")
        self.add("note", own["note"].pk)
        with self.assertRaises(LimitReached):
            self.add("document", own["document"].pk)

    def test_r10_objects_that_are_gone_leave_no_title(self):
        own = things(self.anna, "own")
        for kind, thing in own.items():
            self.add(kind, thing.pk)
        DocumentService.deactivate_document(user=self.anna, document_id=own["document"].pk)
        NoteService.delete_note(user=self.anna, note_id=own["note"].pk)
        AIConversation.objects.update(deleted_at=timezone.now())
        project, entries = Research.overview(user=self.anna, project_id=self.project.pk)
        self.assertEqual([(entry.available, entry.title) for entry in entries], [(False, None)] * 3)
        self.assertNotIn("own ", str(list(ProjectItem.objects.values())))
        Research.remove_item(user=self.anna, project_id=project.pk, revision=project.revision, item_id=entries[0].item.pk)
        self.assertEqual(len(self.titles()), 2)

    def test_comment_and_remove_touch_only_the_reference(self):
        note = NoteService.create_note(user=self.anna, title="n", content="text")
        item = self.add("note", note.pk)
        Research.comment_item(user=self.anna, project_id=self.project.pk, revision=2, item_id=item.pk, comment="main")
        self.assertEqual(ProjectItem.objects.get().comment, "main")
        with self.assertRaises(Invalid):
            Research.comment_item(user=self.anna, project_id=self.project.pk, revision=3, item_id=item.pk, comment="x" * 501)
        Research.remove_item(user=self.anna, project_id=self.project.pk, revision=3, item_id=item.pk)
        self.assertEqual((ProjectItem.objects.count(), self.revision()), (0, 4))
        self.assertTrue(Note.objects.get(pk=note.pk).is_active)

    def test_r18_the_number_of_queries_does_not_grow(self):
        own = things(self.anna, "own")
        for kind, thing in own.items():
            self.add(kind, thing.pk)

        def queries():
            with self.assertNumQueries(8):  # project, items, three times the identity, one per kind
                Research.overview(user=self.anna, project_id=self.project.pk)
        queries()
        for number in range(20):
            self.add("note", NoteService.create_note(user=self.anna, title=f"n{number}", content="").pk)
        queries()

    def test_looking_at_a_project_is_not_recorded_as_opening_its_documents(self):
        document = things(self.anna, "own")["document"]
        self.add("document", document.pk)
        before = DocumentAuditLog.objects.count()
        self.titles()
        self.assertEqual(DocumentAuditLog.objects.count(), before)

    def test_r19_errors_and_logs_never_contain_what_a_person_wrote(self):
        with self.assertNoLogs(level="INFO"):
            for call in (lambda: Research.create(user=self.anna, title="SECRET" * 50),
                         lambda: self.add("note", "SECRET"), lambda: self.add("SECRET", "1"),
                         lambda: Research.get(user=self.anna, project_id="SECRET")):
                with self.assertRaises(services.ResearchError) as caught:
                    call()
                self.assertNotIn("SECRET", str(caught.exception))


class DeletionTests(Base):
    def setUp(self):
        super().setUp()
        self.own = things(self.anna, "own")
        for kind, thing in self.own.items():
            self.add(kind, thing.pk)

    def linked(self):
        return (Document.objects.filter(is_active=True).count(), Note.objects.filter(is_active=True).count(),
                AIConversation.objects.filter(deleted_at=None).count())

    def trash(self):
        Research.delete(user=self.anna, project_id=self.project.pk, revision=self.revision())

    def test_r11_trash_and_restore(self):
        self.trash()
        with self.assertRaises(NotFound):
            Research.get(user=self.anna, project_id=self.project.pk)
        self.assertEqual(list(Research.projects(user=self.anna)), [])
        self.assertEqual(Research.projects(user=self.anna, trash=True).count(), 1)
        Research.restore(user=self.anna, project_id=self.project.pk, revision=self.revision())
        self.assertEqual(self.titles(), ["own document", "own note", "own chat"])
        with self.assertRaises(NotFound):
            Research.restore(user=self.anna, project_id=self.project.pk, revision=self.revision())

    def test_r11_the_nightly_job_deletes_only_what_is_due_and_no_linked_object(self):
        alive = Research.create(user=self.anna, title="alive")
        before = self.linked()

        def purge(*options):
            out = StringIO()
            call_command("privacy_purge", *options, stdout=out)
            self.assertNotIn("Music", out.getvalue())
            return out.getvalue()

        self.trash()
        for days, due in ((29, 0), (31, 1)):
            ResearchProject.objects.exclude(pk=alive.pk).update(deleted_at=timezone.now() - timedelta(days=days))
            self.assertIn(f"DRY_RUN research_projects={due}\n", purge("--dry-run"))
            self.assertEqual(ResearchProject.objects.count(), 2)
            self.assertIn(f"PURGE research_projects={due}\n", purge())
            self.assertEqual(ResearchProject.objects.count(), 2 - due)
        self.assertEqual(list(ResearchProject.objects.all()), [alive])
        self.assertEqual(ProjectItem.objects.count(), 0)
        self.assertEqual(self.linked(), before)

    def test_r12_closing_the_account_leaves_no_project_behind(self):
        bens = Research.create(user=self.ben, title="stays")
        Research.create(user=self.anna, title="second")
        self.trash()
        User.objects.filter(pk=self.anna.pk).update(is_active=False)
        self.assertTrue(account_deletion.erase_account(self.anna.pk))
        self.assertEqual(list(ResearchProject.objects.all()), [bens])
        self.assertEqual(ProjectItem.objects.count(), 0)

    def test_r12_a_legal_hold_keeps_everything_until_it_ends(self):
        User.objects.filter(pk=self.anna.pk).update(is_active=False)
        with mock.patch.object(account_deletion, "_check_holds", side_effect=account_deletion.Held("retention_hold")):
            with self.assertRaises(account_deletion.Held):
                account_deletion.erase_account(self.anna.pk)
        self.assertEqual((ResearchProject.objects.count(), ProjectItem.objects.count()), (1, 3))


class CleanupTests(Base):
    """Review of PR 969: AR-01, AR-03, AR-04 and AR-10."""

    def setUp(self):
        super().setUp()
        self.note = NoteService.create_note(user=self.anna, title="n", content="text")
        self.add("note", self.note.pk)

    def purge(self, *options):
        out = StringIO()
        call_command("privacy_purge", *options, stdout=out)
        return out.getvalue()

    def close(self, user, days=15):
        """The holder asked for deletion ``days`` ago."""
        account_deletion.request_deletion(user)
        event = AuditEvent.objects.get(event_name=account_deletion.REQUESTED, target__identifier=user.pk)
        return event.timestamp + timedelta(days=days)

    def rename(self, back=False):
        names = [("research_projectitem", "gone_item"), ("research_researchproject", "gone_project")]
        with connection.cursor() as cursor:
            for old, new in names:
                cursor.execute("ALTER TABLE %s RENAME TO %s" % ((new, old) if back else (old, new)))

    # AR-01
    def test_without_the_tables_an_account_is_still_erased_completely(self):
        ResearchProject.objects.all().delete()
        later = self.close(self.anna)
        self.rename()
        self.assertFalse(services.tables_exist())
        with mock.patch("apps.core.management.commands.privacy_purge.timezone.now", return_value=later):
            output = self.purge()
        self.assertIn("PRIVACY_PURGE research_tables=missing\n", output)
        for step in ("research_projects=0", "research_leftovers=0", "research_without_owner=0", "accounts=1"):
            self.assertIn(f"PRIVACY_PURGE {step}\n", output)
        self.assertFalse(Note.objects.filter(pk=self.note.pk).exists())
        self.anna.refresh_from_db()
        self.assertTrue(self.anna.username.startswith("deleted-"))

    def test_any_other_database_error_still_stops_the_erasure(self):
        later = self.close(self.anna)
        for target in ("tables_exist", "_erase"):
            with self.subTest(target=target), mock.patch.object(services, target, side_effect=DatabaseError), \
                    self.assertLogs(account_deletion.logger):
                with transaction.atomic():
                    self.assertEqual(account_deletion.purge_due_accounts(later), (0, 0, 1))
            self.anna.refresh_from_db()
            self.assertEqual(self.anna.username, "anna")
            self.assertEqual(ResearchProject.objects.count(), 1)
            self.assertEqual(Note.objects.get(pk=self.note.pk).content, "text")

    def test_with_the_tables_nothing_is_reported_missing(self):
        self.assertTrue(services.tables_exist())
        self.assertNotIn("missing", self.purge("--dry-run"))

    # AR-03
    def test_projects_left_by_an_older_release_disappear_the_next_night(self):
        later = self.close(self.anna)
        with mock.patch.object(services, "erase_owned_by"):  # a release that does not know projects
            self.assertEqual(account_deletion.purge_due_accounts(later), (1, 0, 0))
        self.assertEqual(ResearchProject.objects.count(), 1)
        self.assertEqual(account_deletion.due_account_ids(later), [])  # the account itself is never visited again
        bens = Research.create(user=self.ben, title="stays")
        self.assertIn("DRY_RUN research_leftovers=1\n", self.purge("--dry-run"))
        self.assertEqual(ResearchProject.objects.count(), 2)
        self.assertIn("PURGE research_leftovers=1\n", self.purge())
        self.assertEqual(list(ResearchProject.objects.all()), [bens])
        self.assertEqual(ProjectItem.objects.count(), 0)

    def test_projects_of_all_other_accounts_stay(self):
        waiting, closed, back = person("waiting"), person("closed"), person("back")
        for user in (waiting, closed, back):
            Research.create(user=user, title="stays")
        self.close(waiting)
        User.objects.filter(pk=closed.pk).update(is_active=False)  # closed by an administrator, no request
        self.close(back)
        back.refresh_from_db()
        back.is_active = True
        back.save()
        before = list(ResearchProject.objects.order_by("pk").values())
        output = self.purge()
        for step in ("research_projects", "research_leftovers", "research_without_owner"):
            self.assertIn(f"PURGE {step}=0\n", output)
        self.assertEqual(list(ResearchProject.objects.order_by("pk").values()), before)

    def test_an_erased_account_that_is_active_again_keeps_new_projects(self):
        account_deletion.purge_due_accounts(self.close(self.anna))
        self.anna.refresh_from_db()
        self.anna.is_active = True
        self.anna.save()
        Identity.objects.filter(user_binding__user=self.anna).update(is_active=True)
        Research.create(user=self.anna, title="new start")
        self.assertIn("research_leftovers=0", self.purge())
        self.assertEqual(ResearchProject.objects.count(), 1)

    # AR-14
    def reopen(self, user=None):
        """An administrator makes the erased account usable again."""
        user = user or self.anna
        user.refresh_from_db()
        user.is_active = True
        user.save()
        Identity.objects.filter(user_binding__user=user).update(is_active=True)

    def test_projects_made_after_the_erasure_stay_when_the_account_is_closed_again(self):
        account_deletion.purge_due_accounts(self.close(self.anna))
        self.reopen()
        note = NoteService.create_note(user=self.anna, title="n", content="text")
        kept, trashed = (Research.create(user=self.anna, title=title) for title in ("kept", "trashed"))
        for project in (kept, trashed):
            Research.add_item(user=self.anna, project_id=project.pk, revision=1, kind="note", object_id=note.pk)
        Research.delete(user=self.anna, project_id=trashed.pk, revision=2)
        User.objects.filter(pk=self.anna.pk).update(is_active=False)  # by an administrator, no request
        before = [list(model.objects.order_by("pk").values()) for model in (ResearchProject, ProjectItem)]
        self.assertIn("DRY_RUN research_leftovers=0\n", self.purge("--dry-run"))
        self.assertIn("PURGE research_leftovers=0\n", self.purge())
        self.assertEqual([list(model.objects.order_by("pk").values()) for model in (ResearchProject, ProjectItem)], before)

    def test_only_what_is_unchanged_since_the_erasure_is_a_leftover(self):
        later = self.close(self.anna)
        with mock.patch.object(services, "erase_owned_by"):  # a release that does not know projects
            self.assertEqual(account_deletion.purge_due_accounts(later), (1, 0, 0))
        self.reopen()
        new = Research.create(user=self.anna, title="new start")
        self.assertIn("PURGE research_leftovers=0\n", self.purge())  # never from an account in use
        self.assertEqual(ResearchProject.objects.count(), 2)
        User.objects.filter(pk=self.anna.pk).update(is_active=False)
        self.assertIn("DRY_RUN research_leftovers=1\n", self.purge("--dry-run"))
        self.assertIn("PURGE research_leftovers=1\n", self.purge())
        self.assertEqual(list(ResearchProject.objects.all()), [new])

    def test_a_leftover_somebody_worked_on_again_stays(self):
        used = {"edited": lambda p: Research.edit(user=self.ben, project_id=p.pk, revision=1, title="new", question=""),
                "added": lambda p: Research.add_item(user=self.ben, project_id=p.pk, revision=1, kind="note", object_id=note),
                "trashed": lambda p: Research.delete(user=self.ben, project_id=p.pk, revision=1)}
        unused = {"untouched": lambda p: None,
                  "read": lambda p: Research.overview(user=self.ben, project_id=p.pk),
                  "refused": lambda p: self.assertRaises(Conflict, Research.delete, user=self.ben, project_id=p.pk, revision=9)}
        projects = {name: Research.create(user=self.ben, title=name) for name in (*used, *unused)}
        later = self.close(self.ben)
        with mock.patch.object(services, "erase_owned_by"):
            self.assertEqual(account_deletion.purge_due_accounts(later), (1, 0, 0))
        self.reopen(self.ben)
        note = NoteService.create_note(user=self.ben, title="n", content="").pk
        for name, act in (used | unused).items():
            act(projects[name])
        User.objects.filter(pk=self.ben.pk).update(is_active=False)
        self.assertIn("DRY_RUN research_leftovers=3\n", self.purge("--dry-run"))
        self.assertIn("PURGE research_leftovers=3\n", self.purge())
        left = ResearchProject.objects.exclude(pk=self.project.pk).values_list("pk", flat=True)
        self.assertCountEqual(left, [projects[name].pk for name in used])

    def test_every_account_has_its_own_moment_of_erasure(self):
        account_deletion.purge_due_accounts(self.close(self.anna))
        self.reopen()
        new = Research.create(user=self.anna, title="new start")
        User.objects.filter(pk=self.anna.pk).update(is_active=False)
        Research.create(user=self.ben, title="left behind")  # older than the erasure of ben, younger than the one of anna
        later = self.close(self.ben)
        with mock.patch.object(services, "erase_owned_by"):
            self.assertEqual(account_deletion.purge_due_accounts(later), (1, 0, 0))
        self.assertIn("PURGE research_leftovers=1\n", self.purge())
        self.assertEqual(list(ResearchProject.objects.all()), [new])

    def test_a_second_erasure_leaves_no_project(self):
        account_deletion.purge_due_accounts(self.close(self.anna))
        self.reopen()
        Research.create(user=self.anna, title="new start")
        due = account_deletion.request_deletion(self.anna)
        self.purge()
        self.assertEqual(ResearchProject.objects.count(), 1)  # the period of the new request has just begun
        self.assertEqual(account_deletion.purge_due_accounts(due), (1, 0, 0))
        self.assertEqual(ResearchProject.objects.count(), 0)

    # AR-04
    def test_projects_without_an_account_go_to_the_trash_and_then_away(self):
        self.anna.delete()
        bens = Research.create(user=self.ben, title="stays")
        self.assertIn("DRY_RUN research_without_owner=1\n", self.purge("--dry-run"))
        self.assertIsNone(ResearchProject.objects.get(pk=self.project.pk).deleted_at)
        self.assertIn("PURGE research_without_owner=1\n", self.purge())
        self.assertIsNotNone(ResearchProject.objects.get(pk=self.project.pk).deleted_at)
        self.assertIn("PURGE research_without_owner=0\n", self.purge())  # the time does not start again
        ResearchProject.objects.filter(pk=self.project.pk).update(deleted_at=timezone.now() - timedelta(days=31))
        self.assertIn("PURGE research_projects=1\n", self.purge())
        self.assertEqual(list(ResearchProject.objects.all()), [bens])

    def test_a_link_cut_by_mistake_loses_nothing(self):
        binding = UserIdentity.objects.get(user=self.anna)
        UserIdentity.objects.filter(pk=binding.pk).update(user=None)
        self.purge()
        UserIdentity.objects.filter(pk=binding.pk).update(user=self.anna)
        row = Research.projects(user=self.anna, trash=True).get()
        self.assertEqual(row.revision, 3)
        Research.restore(user=self.anna, project_id=row.pk, revision=row.revision)
        self.assertEqual(self.titles(), ["n"])

    # AR-10
    def test_a_comment_is_never_dropped_silently(self):
        item = ProjectItem.objects.get()
        before = ResearchProject.objects.values().get(), ProjectItem.objects.values().get()
        with self.assertRaises(Invalid) as caught:
            self.add("note", self.note.pk, comment="important")
        self.assertEqual(str(caught.exception), "present")
        self.assertEqual((ResearchProject.objects.values().get(), ProjectItem.objects.values().get()), before)
        Research.comment_item(user=self.anna, project_id=self.project.pk, revision=2, item_id=item.pk, comment="same")
        for comment in ("", "same", " same "):
            self.assertEqual(self.add("note", self.note.pk, comment=comment).pk, item.pk)
        self.assertEqual(ProjectItem.objects.get().comment, "same")


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class RaceTests(TransactionTestCase):
    def setUp(self):
        self.anna = person("anna")

    def together(self, *calls):
        """Runs all calls at the same time; returns their errors or None."""
        barrier, results = threading.Barrier(len(calls)), [None] * len(calls)

        def run(number, call):
            close_old_connections()
            try:
                barrier.wait(10)
                call()
            except Exception as error:
                results[number] = type(error)
            finally:
                connection.close()
        threads = [threading.Thread(target=run, args=pair) for pair in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        return results

    def test_r08_only_one_of_two_additions_succeeds(self):
        project = Research.create(user=self.anna, title="p")
        notes = [NoteService.create_note(user=self.anna, title="n", content="").pk for _ in range(2)]
        results = self.together(*[
            lambda pk=pk: Research.add_item(user=self.anna, project_id=project.pk, revision=1, kind="note", object_id=pk)
            for pk in notes])
        self.assertCountEqual(results, [None, Conflict])
        self.assertEqual(ProjectItem.objects.count(), 1)

    @override_settings(VORNEQ_RESEARCH_MAX_PROJECTS=3)
    def test_r08_the_project_limit_holds_under_load(self):
        results = self.together(*[lambda: Research.create(user=self.anna, title="p")] * 8)
        self.assertEqual(results.count(None), 3)
        self.assertEqual(results.count(LimitReached), 5)
        self.assertEqual(ResearchProject.objects.count(), 3)

    def second_waits_for_first(self, first, second):
        """``first`` runs and keeps its locks until ``second`` really waits for them."""
        done, errors = threading.Event(), {}

        def run(name, call, before=None, after=None):
            close_old_connections()
            try:
                if before:
                    self.assertTrue(before.wait(10))
                with transaction.atomic():
                    call()
                    done.set()
                    if after:
                        after()
            except Exception as error:
                errors[name] = type(error)
            finally:
                done.set()
                connection.close()

        def until_somebody_waits():
            for _ in range(200):
                with connection.cursor() as cursor:
                    cursor.execute("SELECT count(*) FROM pg_locks WHERE NOT granted")
                    if cursor.fetchone()[0]:
                        waited.append(True)
                        return
                time.sleep(0.05)
        waited = []
        threads = [threading.Thread(target=run, args=("first", first), kwargs={"after": until_somebody_waits}),
                   threading.Thread(target=run, args=("second", second), kwargs={"before": done})]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        return bool(waited), errors

    def expired_project(self):
        project = Research.create(user=self.anna, title="p")
        note = NoteService.create_note(user=self.anna, title="n", content="").pk
        Research.add_item(user=self.anna, project_id=project.pk, revision=1, kind="note", object_id=note)
        Research.delete(user=self.anna, project_id=project.pk, revision=2)
        ResearchProject.objects.update(deleted_at=timezone.now() - timedelta(days=31))
        return project.pk

    def test_ar06_a_project_restored_first_survives_the_final_deletion(self):
        pk, deleted = self.expired_project(), []
        waited, errors = self.second_waits_for_first(
            lambda: Research.restore(user=self.anna, project_id=pk, revision=3),
            lambda: deleted.append(services.purge_expired()))
        self.assertEqual((waited, errors, deleted), (True, {}, [0]))
        self.assertIsNone(ResearchProject.objects.get().deleted_at)
        self.assertEqual(ProjectItem.objects.count(), 1)

    def test_ar06_a_project_deleted_first_cannot_be_restored(self):
        pk, deleted = self.expired_project(), []
        waited, errors = self.second_waits_for_first(
            lambda: deleted.append(services.purge_expired()),
            lambda: Research.restore(user=self.anna, project_id=pk, revision=3))
        self.assertEqual((waited, errors, deleted), (True, {"second": NotFound}, [1]))
        self.assertEqual((ResearchProject.objects.count(), ProjectItem.objects.count()), (0, 0))

    def test_ar05_restoring_and_deleting_for_good_at_the_same_time(self):
        calls = {"restore": lambda pk: Research.restore(user=self.anna, project_id=pk, revision=3),
                 "erase": lambda pk: Research.erase(user=self.anna, project_id=pk, revision=3),
                 "purge": lambda pk: services.purge_expired()}
        for first, second, error, left in (("restore", "erase", NotFound, 1), ("erase", "restore", NotFound, 0),
                                           ("erase", "erase", NotFound, 0), ("purge", "erase", NotFound, 0),
                                           ("erase", "purge", None, 0)):
            with self.subTest(first=first, second=second):
                ResearchProject.objects.all().delete()
                pk = self.expired_project()
                waited, errors = self.second_waits_for_first(lambda: calls[first](pk), lambda: calls[second](pk))
                self.assertEqual((waited, errors), (True, {"second": error} if error else {}))
                self.assertEqual((ResearchProject.objects.count(), ProjectItem.objects.count()), (left, left))
                self.assertEqual(Note.objects.filter(is_active=True).count(), Note.objects.count())

    def test_ar14_a_change_at_the_last_moment_keeps_the_project(self):
        project = Research.create(user=self.anna, title="p")
        moments, deleted = {project.owner_identity_id: timezone.now()}, []
        waited, errors = self.second_waits_for_first(
            lambda: Research.edit(user=self.anna, project_id=project.pk, revision=1, title="new", question=""),
            lambda: deleted.append(services.erase_unchanged_since(moments)))
        self.assertEqual((waited, errors, deleted), (True, {}, [0]))
        self.assertEqual(ResearchProject.objects.get().title, "new")

    def test_ar11_creating_a_project_does_not_hold_up_a_new_document(self):
        def document():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout = '2s'")
            DocumentService.create_document(user=self.anna, title="d", content="")
        ready, errors = threading.Event(), []

        def other():
            close_old_connections()
            try:
                with transaction.atomic():
                    document()
            except Exception as error:
                errors.append(type(error))
            finally:
                ready.set()
                connection.close()
        with transaction.atomic():
            Research.create(user=self.anna, title="p")
            thread = threading.Thread(target=other)
            thread.start()
            self.assertTrue(ready.wait(15))
        thread.join(15)
        self.assertEqual(errors, [])
        self.assertEqual(Document.objects.count(), 1)
