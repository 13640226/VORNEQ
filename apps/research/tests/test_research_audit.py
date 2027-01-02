"""AR-12: what a deletion leaves in the audit, and what it must not leave there."""
import json
import logging
from datetime import timedelta, timezone as tz
from unittest import mock, skipUnless

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError
from django.db import DatabaseError, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from apps.audit.models import AuditEvent, AuditEventMutationForbidden
from apps.audit.services import EVENT_SCHEMAS, expire_audit_events, record_audit_event
from apps.core import account_deletion
from apps.core.models import UserIdentity
from apps.research import audit, services
from apps.research.models import ResearchProject
from apps.research.services import Conflict, NotFound, ResearchService as Research

from . import test_research_service as base

User = get_user_model()


def events():
    return list(AuditEvent.objects.filter(event_name=audit.EVENT).order_by("pk"))


def entries():
    """(reason, permanent, actor) of all events in their order."""
    return [(event.reason_code, event.metadata["permanent"], event.actor["identifier"]) for event in events()]


class AuditTests(base.Base):
    purge, close = base.CleanupTests.purge, base.CleanupTests.close

    def trash(self, project=None, user=None):
        project = project or self.project
        Research.delete(user=user or self.anna, project_id=project.pk, revision=self.revision(project))

    def expire(self):
        ResearchProject.objects.filter(deleted_at__isnull=False).update(deleted_at=timezone.now() - timedelta(days=31))

    def test_an_event_holds_exactly_what_is_allowed(self):
        before = timezone.now()
        self.trash()
        event = events()[0]
        self.assertEqual(event.target, {"type": "ResearchProject", "identifier": str(self.project.pk)})
        self.assertEqual(event.actor, {"type": "user", "identifier": "owner"})
        self.assertEqual((event.outcome, event.reason_code, event.metadata),
                         ("succeeded", "OWNER_TRASHED", {"permanent": False}))
        self.assertEqual((event.retention_class, event.correlation_id), ("standard", None))
        self.assertTrue(event.event_id)
        self.assertEqual(event.timestamp.utcoffset(), timedelta(0))
        self.assertTrue(before <= event.timestamp <= timezone.now().astimezone(tz.utc))

    def test_every_way_of_deleting_has_its_own_reason(self):
        self.trash()
        self.expire()
        self.purge()
        self.assertEqual(entries(), [("OWNER_TRASHED", False, "owner"), ("TRASH_EXPIRED", True, "privacy_purge")])

        Research.create(user=self.ben, title="b")
        account_deletion.purge_due_accounts(self.close(self.ben))
        self.assertEqual(entries()[2:], [("ACCOUNT_ERASED", True, "account_deletion")])

        cleo, dan = base.person("cleo"), base.person("dan")
        Research.create(user=cleo, title="c")
        with mock.patch.object(services, "erase_owned_by"):  # a release that does not know projects
            account_deletion.purge_due_accounts(self.close(cleo))
        self.purge()
        self.assertEqual(entries()[3:], [("ACCOUNT_LEFTOVER", True, "privacy_purge")])

        Research.create(user=dan, title="d")
        UserIdentity.objects.filter(user=dan).update(user=None)
        self.purge()
        self.assertEqual(entries()[4:], [("ACCOUNT_MISSING", False, "privacy_purge")])
        self.expire()
        self.purge()
        self.assertEqual(entries()[5:], [("TRASH_EXPIRED", True, "privacy_purge")])

    def test_deleting_for_good_by_hand(self):
        def erase(revision=None):
            Research.erase(user=self.anna, project_id=self.project.pk, revision=revision or self.revision())
        with self.assertRaises(NotFound):
            erase()  # not in the trash
        self.trash()
        with self.assertRaises(Conflict):
            erase(revision=99)
        for target in (mock.patch.object(audit, "record_audit_event", side_effect=DatabaseError),
                       mock.patch.object(ResearchProject, "delete", side_effect=DatabaseError)):
            with target, self.assertRaises(DatabaseError), transaction.atomic():
                erase()
        self.assertEqual((ResearchProject.objects.count(), len(events())), (1, 1))
        erase()
        with self.assertRaises(NotFound):
            erase(revision=2)
        self.assertEqual(entries(), [("OWNER_TRASHED", False, "owner"), ("OWNER_ERASED", True, "owner")])
        self.assertEqual({event.target["identifier"] for event in events()}, {str(self.project.pk)})

    def test_one_event_for_each_project_and_none_twice(self):
        projects = [self.project, *(Research.create(user=self.anna, title="p") for _ in range(3))]
        account_deletion.purge_due_accounts(self.close(self.anna))
        for _ in range(3):
            self.purge()
        self.assertCountEqual([event.target["identifier"] for event in events()], [str(p.pk) for p in projects])

    def test_what_deletes_nothing_leaves_no_event(self):
        with self.assertRaises(Conflict):
            Research.delete(user=self.anna, project_id=self.project.pk, revision=99)
        with self.assertRaises(NotFound):
            Research.delete(user=self.ben, project_id=self.project.pk, revision=1)
        note = self.add("note", base.NoteService.create_note(user=self.anna, title="n", content="").pk)
        Research.remove_item(user=self.anna, project_id=self.project.pk, revision=self.revision(), item_id=note.pk)
        self.purge()
        self.assertEqual(events(), [])
        self.trash()
        self.expire()
        self.purge("--dry-run")
        self.assertEqual(len(events()), 1)

    def test_the_audit_holds_nothing_a_person_wrote_or_linked(self):
        secret = "Zyxw-9981"
        things = base.things(self.anna, secret)
        project = Research.create(user=self.anna, title=secret, question=secret)
        for kind, thing in things.items():
            project.refresh_from_db()
            Research.add_item(user=self.anna, project_id=project.pk, revision=project.revision,
                              kind=kind, object_id=thing.pk, comment=secret)
        owner = UserIdentity.objects.get(user=self.anna).identity_id
        User.objects.filter(pk=self.anna.pk).update(email="anna@example.org", first_name="Annabella")
        self.trash(project)
        self.expire()
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("vorneq").debug("start")
            self.purge()
        text = json.dumps([[str(value) for value in row.values()] for row in
                           AuditEvent.objects.filter(event_name=audit.EVENT).values()])
        self.assertIn(str(project.pk), text)
        for private in (secret, "anna", "example.org", "Annabella", str(owner), *(str(t.pk) for t in things.values()
                                                                                 if len(str(t.pk)) > 30)):
            self.assertNotIn(private, text)
        self.assertNotIn(secret, "".join(logs.output))

    def test_free_text_is_refused(self):
        good = {"event_name": audit.EVENT, "actor": {"type": "user", "identifier": "owner"},
                "target": {"type": "ResearchProject", "identifier": "x"}, "outcome": "succeeded",
                "reason_code": "OWNER_TRASHED", "metadata": {"permanent": False}}
        for change in ({"reason_code": "because of my illness"}, {"reason_code": ""}, {"outcome": "failed"},
                       {"metadata": {"permanent": False, "title": "t"}}, {"metadata": {"permanent": "a text"}},
                       {"metadata": {}}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                record_audit_event(**{**good, **change})
        with self.assertRaises(KeyError):
            audit.record_deletion([self.project.pk], "because of my illness")
        self.assertEqual(events(), [])

    def test_without_the_event_there_is_no_deletion(self):
        other = Research.create(user=self.anna, title="second")
        before = list(ResearchProject.objects.order_by("pk").values())
        real, calls = record_audit_event, []

        def second_fails(**kwargs):
            calls.append(1)
            if len(calls) % 2 == 0:
                raise DatabaseError("audit down")
            return real(**kwargs)

        with mock.patch.object(audit, "record_audit_event", side_effect=DatabaseError):
            with self.assertRaises(DatabaseError), transaction.atomic():
                self.trash()
        self.assertEqual(list(ResearchProject.objects.order_by("pk").values()), before)
        self.trash()
        self.trash(other)
        self.expire()
        recorded = len(events())
        with mock.patch.object(audit, "record_audit_event", side_effect=second_fails):
            with self.assertRaisesMessage(CommandError, "research_projects"):
                self.purge()
        self.assertEqual((ResearchProject.objects.count(), len(events())), (2, recorded))
        self.purge()  # the next night does it
        self.assertEqual((ResearchProject.objects.count(), len(events())), (0, recorded + 2))

    def test_a_project_without_an_account_moves_with_the_event_or_not_at_all(self):
        UserIdentity.objects.filter(user=self.anna).update(user=None)
        with mock.patch.object(audit, "record_audit_event", side_effect=DatabaseError):
            with self.assertRaisesMessage(CommandError, "research_without_owner"):
                self.purge()
        project = ResearchProject.objects.get()
        self.assertEqual((project.deleted_at, project.revision, events()), (None, 1, []))

    def test_an_account_is_erased_with_the_event_or_not_at_all(self):
        later = self.close(self.anna)
        with mock.patch.object(audit, "record_audit_event", side_effect=DatabaseError), \
                self.assertLogs(account_deletion.logger):
            with transaction.atomic():
                self.assertEqual(account_deletion.purge_due_accounts(later), (0, 0, 1))
        self.anna.refresh_from_db()
        self.assertEqual((self.anna.username, ResearchProject.objects.count(), events()), ("anna", 1, []))
        # A later step of the erasure fails: the event of the project must go with it.
        with mock.patch.object(account_deletion, "_erase_identity", side_effect=DatabaseError), \
                self.assertLogs(account_deletion.logger):
            with transaction.atomic():
                self.assertEqual(account_deletion.purge_due_accounts(later), (0, 0, 1))
        self.assertEqual((ResearchProject.objects.count(), events()), (1, []))
        self.assertEqual(account_deletion.purge_due_accounts(later), (1, 0, 0))
        self.assertEqual(entries(), [("ACCOUNT_ERASED", True, "account_deletion")])

    def test_an_undone_transaction_leaves_no_event(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.trash()
            self.assertEqual(len(events()), 1)
            raise RuntimeError
        self.assertEqual(events(), [])
        self.assertIsNone(ResearchProject.objects.get().deleted_at)

    def test_nobody_reads_the_events_in_the_application(self):
        self.assertFalse(admin.site.is_registered(AuditEvent))

    def aged(self, days, event_name=audit.EVENT):
        """One event of this age; the time cannot be changed afterwards."""
        event = AuditEvent(event_name=event_name, actor={"type": "system", "identifier": "t"}, outcome="succeeded",
                           target={"type": "t", "identifier": self.anna.pk}, timestamp=timezone.now() - timedelta(days=days))
        event.save()
        return event.pk

    def test_events_end_after_their_time_and_only_these(self):
        others = [self.aged(4000, name) for name in (account_deletion.COMPLETED, "memory.record.deleted", "unknown")]
        old, young = self.aged(91), self.aged(89)
        self.assertIn("DRY_RUN research_audit_events=1\n", self.purge("--dry-run"))
        self.assertTrue(AuditEvent.objects.filter(pk=old).exists())
        self.assertIn("PURGE research_audit_events=1\n", self.purge())
        self.assertCountEqual(AuditEvent.objects.values_list("pk", flat=True), [*others, young])
        self.assertIn("PURGE research_audit_events=0\n", self.purge())

    def test_no_other_kind_of_event_can_be_ended(self):
        self.aged(4000, account_deletion.COMPLETED)
        for name in (set(EVENT_SCHEMAS) - {audit.EVENT}) | {"unknown", ""}:
            with self.subTest(name=name), self.assertRaises(ValidationError):
                expire_audit_events(name, before=timezone.now())
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_the_events_cannot_be_changed_or_deleted_otherwise(self):
        self.trash()
        rows = AuditEvent.objects.filter(event_name=audit.EVENT)
        for call in (rows.delete, rows.get().delete, rows.get().save, lambda: rows.update(reason_code="x")):
            with self.assertRaises(AuditEventMutationForbidden):
                call()
        self.assertEqual(entries(), [("OWNER_TRASHED", False, "owner")])

    def test_a_failure_to_end_events_is_reported(self):
        with mock.patch.object(audit, "expire_audit_events", side_effect=DatabaseError):
            with self.assertRaisesMessage(CommandError, "research_audit_events"):
                self.purge()


@skipUnless(connection.vendor == "postgresql", "row locks need PostgreSQL")
class AuditRaceTests(TransactionTestCase):
    setUp, expired_project = base.RaceTests.setUp, base.RaceTests.expired_project
    second_waits_for_first = base.RaceTests.second_waits_for_first

    def test_two_cleanups_at_once_leave_one_event(self):
        pk = self.expired_project()
        deleted = []
        waited, errors = self.second_waits_for_first(
            lambda: deleted.append(services.purge_expired()), lambda: deleted.append(services.purge_expired()))
        self.assertEqual((waited, errors, deleted), (True, {}, [1, 0]))
        self.assertEqual([event.target["identifier"] for event in events() if event.metadata["permanent"]], [str(pk)])

    def test_a_restored_project_has_no_event_of_a_final_deletion(self):
        pk = self.expired_project()
        waited, errors = self.second_waits_for_first(
            lambda: Research.restore(user=self.anna, project_id=pk, revision=3), services.purge_expired)
        self.assertEqual((waited, errors), (True, {}))
        self.assertEqual(entries(), [("OWNER_TRASHED", False, "owner")])

    def test_two_ownerless_runs_at_once_leave_one_event(self):
        Research.create(user=self.anna, title="p")
        UserIdentity.objects.filter(user=self.anna).update(user=None)
        found = []
        waited, errors = self.second_waits_for_first(
            lambda: found.append(services.trash_ownerless()), lambda: found.append(services.trash_ownerless()))
        self.assertEqual((waited, errors, found), (True, {}, [1, 0]))
        self.assertEqual(entries(), [("ACCOUNT_MISSING", False, "privacy_purge")])
        self.assertEqual(ResearchProject.objects.get().revision, 2)

    def test_by_hand_and_by_the_nightly_job_at_once_leave_one_event(self):
        by_hand = lambda: Research.erase(user=self.anna, project_id=pk, revision=3)  # noqa: E731
        for first, second, reason, error in (
                (by_hand, services.purge_expired, "OWNER_ERASED", {}),
                (services.purge_expired, by_hand, "TRASH_EXPIRED", {"second": NotFound})):
            with self.subTest(reason=reason):
                pk = self.expired_project()
                self.assertEqual(self.second_waits_for_first(first, second), (True, error))
                self.assertEqual([event.reason_code for event in events()
                                  if event.metadata["permanent"] and event.target["identifier"] == str(pk)], [reason])
