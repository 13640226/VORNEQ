"""The only way to read or change research projects.

Every query contains the owner. A foreign, deleted or invented project answers exactly
like a missing one, and so does a foreign object that somebody tries to add.
"""
import re
import unicodedata
import uuid
from datetime import timedelta
from typing import NamedTuple

from django.conf import settings
from django.db import connections, router, transaction
from django.db.models import Count, F
from django.utils import timezone

from apps.ai_core.conversations import repository as conversations
from apps.core.models import Identity
from apps.documents.identity_resolver import IdentityResolver
from apps.documents.services import DocumentService
from apps.notes.services import NoteService

from . import audit
from .models import ProjectItem, ResearchProject

Kind = ProjectItem.Kind

# Each answers {id: title} for those ids that exist, are active and belong to this person.
_TITLES = {
    Kind.DOCUMENT: lambda user, ids: DocumentService.owned_titles(user=user, document_ids=ids),
    Kind.NOTE: lambda user, ids: NoteService.owned_titles(user=user, note_ids=ids),
    Kind.CONVERSATION: lambda user, ids: conversations.owned_titles(user, ids),
}

# The same rule as a list, for choosing something new.
OWNED = {
    Kind.DOCUMENT: lambda user: DocumentService.owned_documents(user=user),
    Kind.NOTE: NoteService.list_notes,
    Kind.CONVERSATION: conversations.owned_conversations,
}
CHOICES_PER_PAGE = 20


class ResearchError(Exception):
    """Messages are fixed codes and never contain anything a person wrote."""


class NotFound(ResearchError):
    pass


class Invalid(ResearchError):
    pass


class LimitReached(ResearchError):
    pass


class Conflict(ResearchError):
    """The project changed since it was read; nothing was written."""


class Entry(NamedTuple):
    item: ProjectItem
    title: str | None  # None: not available any more

    @property
    def available(self):
        return self.title is not None


def clean_text(value, *, limit, lines=False, required=False):
    if not isinstance(value, str):
        raise Invalid("text")
    value = value.replace("\r\n", "\n").strip()
    if any(unicodedata.category(c) in ("Cc", "Cs") and not (lines and c in "\n\t") for c in value):
        raise Invalid("characters")
    if len(value) > limit or (required and not value):
        raise Invalid("length")
    return value


def _object_id(kind, value):
    """One spelling per object, so the same object cannot be added twice."""
    if kind not in Kind.values:
        raise Invalid("kind")
    value = str(value)
    if kind == Kind.CONVERSATION:
        try:
            return str(uuid.UUID(value))
        except ValueError as error:
            raise NotFound("object") from error
    if not re.fullmatch(r"[0-9]{1,19}", value) or not 0 < int(value) < 2**63:
        raise NotFound("object")
    return str(int(value))


class ResearchService:
    # -- reading -------------------------------------------------------------

    @staticmethod
    def _owned(user):
        return ResearchProject.objects.filter(owner_identity=IdentityResolver.resolve(user))

    @classmethod
    def _find(cls, user, project_id, *, trash=False, lock=False):
        projects = cls._owned(user).filter(deleted_at__isnull=not trash)
        if lock:
            projects = projects.select_for_update()
        try:
            return projects.get(pk=uuid.UUID(str(project_id)))
        except (ResearchProject.DoesNotExist, ValueError) as error:
            raise NotFound("project") from error

    @classmethod
    def get(cls, *, user, project_id):
        return cls._find(user, project_id)

    @classmethod
    def projects(cls, *, user, trash=False):
        """Last changed first. Said explicitly: grouping drops the order of the model."""
        return (cls._owned(user).filter(deleted_at__isnull=not trash)
                .annotate(item_count=Count("items")).order_by("-updated_at", "id"))

    @classmethod
    def trashed(cls, *, user, project_id):
        """One project in the trash, with ``item_count``."""
        project = cls._find(user, project_id, trash=True)
        project.item_count = project.items.count()
        return project

    @classmethod
    def overview(cls, *, user, project_id):
        """The project and its collection with the titles of today."""
        project = cls._find(user, project_id)
        items = list(project.items.all())
        titles = {
            kind: lookup(user, ids) if (ids := [i.object_id for i in items if i.kind == kind]) else {}
            for kind, lookup in _TITLES.items()
        }
        return project, [Entry(item, titles[item.kind].get(item.object_id)) for item in items]

    @classmethod
    def locked(cls, *, user, project_id):
        """The project, unchanged until the surrounding transaction ends."""
        return cls._find(user, project_id, lock=True)

    @classmethod
    def entry(cls, *, user, project_id, item_id):
        """The project and one entry of its collection."""
        project, entries = cls.overview(user=user, project_id=project_id)
        for entry in entries:
            if str(entry.item.pk) == str(item_id):
                return project, entry
        raise NotFound("item")

    @classmethod
    def choices(cls, *, user, project_id, kind, query="", page=1):
        """(project, own objects with ``chosen`` set, whether more follow), newest first."""
        project = cls._find(user, project_id)
        if kind not in Kind.values:
            raise Invalid("kind")
        found = OWNED[kind](user).select_related(None).filter(title__icontains=query).order_by("-updated_at", "pk")
        start = (page - 1) * CHOICES_PER_PAGE
        rows = list(found.only("pk", "title", "updated_at")[start:start + CHOICES_PER_PAGE + 1])
        chosen = set(project.items.filter(kind=kind).values_list("object_id", flat=True))
        for row in rows:
            row.chosen = str(row.pk) in chosen
        return project, rows[:CHOICES_PER_PAGE], len(rows) > CHOICES_PER_PAGE

    # -- changing ------------------------------------------------------------

    @classmethod
    def _change(cls, user, project_id, revision, *, trash=False):
        """The locked project, if the caller has seen its present state."""
        project = cls._find(user, project_id, trash=trash, lock=True)
        if type(revision) is not int or revision != project.revision:
            raise Conflict("revision")
        return project

    @staticmethod
    def _save(project, *fields):
        project.revision += 1
        project.save(update_fields=[*fields, "revision", "updated_at"])
        return project

    @classmethod
    @transaction.atomic
    def create(cls, *, user, title, question=""):
        title = clean_text(title, limit=200, required=True)
        question = clean_text(question, limit=2000, lines=True)
        owner = IdentityResolver.resolve(user)
        # Serializes the count. The trash counts too, so restoring never exceeds the limit.
        # ``no_key``: other rows that point to this identity can still be added meanwhile.
        Identity.objects.select_for_update(no_key=True).get(pk=owner.pk)
        if ResearchProject.objects.filter(owner_identity=owner).count() >= settings.VORNEQ_RESEARCH_MAX_PROJECTS:
            raise LimitReached("projects")
        return ResearchProject.objects.create(owner_identity=owner, title=title, question=question)

    @classmethod
    @transaction.atomic
    def edit(cls, *, user, project_id, revision, title, question):
        title = clean_text(title, limit=200, required=True)
        question = clean_text(question, limit=2000, lines=True)
        project = cls._change(user, project_id, revision)
        project.title, project.question = title, question
        return cls._save(project, "title", "question")

    @classmethod
    @transaction.atomic
    def add_item(cls, *, user, project_id, revision, kind, object_id, comment=""):
        """Returns the item; the same object again changes nothing.

        A different comment for it is refused instead of being dropped; see ``comment_item``.
        """
        comment = clean_text(comment, limit=500)
        project = cls._change(user, project_id, revision)
        object_id = _object_id(kind, object_id)
        if object_id not in _TITLES[kind](user, [object_id]):
            raise NotFound("object")
        if (present := project.items.filter(kind=kind, object_id=object_id).first()) is not None:
            if comment and comment != present.comment:
                raise Invalid("present")
            return present
        if project.items.count() >= settings.VORNEQ_RESEARCH_MAX_ITEMS:
            raise LimitReached("items")
        item = project.items.create(kind=kind, object_id=object_id, comment=comment)
        cls._save(project)
        return item

    @staticmethod
    def _item(project, item_id):
        try:
            return project.items.get(pk=uuid.UUID(str(item_id)))
        except (ProjectItem.DoesNotExist, ValueError) as error:
            raise NotFound("item") from error

    @classmethod
    @transaction.atomic
    def comment_item(cls, *, user, project_id, revision, item_id, comment):
        comment = clean_text(comment, limit=500)
        project = cls._change(user, project_id, revision)
        item = cls._item(project, item_id)
        item.comment = comment
        item.save(update_fields=["comment"])
        cls._save(project)
        return item

    @classmethod
    @transaction.atomic
    def remove_item(cls, *, user, project_id, revision, item_id):
        """Removes the reference only, never the object."""
        project = cls._change(user, project_id, revision)
        cls._item(project, item_id).delete()
        return cls._save(project)

    @classmethod
    @transaction.atomic
    def delete(cls, *, user, project_id, revision):
        project = cls._change(user, project_id, revision)
        project.deleted_at = timezone.now()
        cls._save(project, "deleted_at")
        audit.record_deletion([project.pk], audit.OWNER_TRASHED)
        return project

    @classmethod
    @transaction.atomic
    def restore(cls, *, user, project_id, revision):
        project = cls._change(user, project_id, revision, trash=True)
        project.deleted_at = None
        return cls._save(project, "deleted_at")

    @classmethod
    @transaction.atomic
    def erase(cls, *, user, project_id, revision):
        """Deletes a project for good, but only out of the trash. The linked originals stay."""
        project = cls._change(user, project_id, revision, trash=True)
        audit.record_deletion([project.pk], audit.OWNER_ERASED)
        project.delete()


# -- cleaning up, called by the nightly job and by the account deletion ---------

def tables_exist():
    """False as long as the migration of this app was not applied.

    Then there is no project either, and nothing to clean up. Only this one case is
    skipped; every other database error still stops the caller.
    """
    connection = connections[router.db_for_write(ResearchProject)]
    return ResearchProject._meta.db_table in connection.introspection.table_names()


@transaction.atomic
def _erase(projects, reason):
    """Locked first: a project restored at this very moment does not match any more."""
    ids = list(projects.select_for_update().order_by("pk").values_list("pk", flat=True))
    ResearchProject.objects.filter(pk__in=ids).delete()
    audit.record_deletion(ids, reason)
    return len(ids)


def erase_owned_by(identities):
    """Permanently delete all projects of these identities; returns their number."""
    if not tables_exist():
        return 0
    return _erase(ResearchProject.objects.filter(owner_identity__in=list(identities)), audit.ACCOUNT_ERASED)


@transaction.atomic
def erase_unchanged_since(moments, *, dry_run=False):
    """Permanently delete projects last changed before the moment of their owner, {identity id: moment}."""
    if not tables_exist():
        return 0
    projects = ResearchProject.objects.filter(owner_identity__in=moments).order_by("pk")
    if not dry_run:
        projects = projects.select_for_update()  # a change at this very moment counts
    rows = projects.values_list("pk", "owner_identity_id", "updated_at")
    old = [pk for pk, owner, updated_at in rows if updated_at < moments[owner]]
    return len(old) if dry_run else _erase(ResearchProject.objects.filter(pk__in=old), audit.ACCOUNT_LEFTOVER)


def purge_expired(*, now=None, dry_run=False):
    """Permanently delete projects whose time in the trash is over; returns their number."""
    if not tables_exist():
        return 0
    before = (now or timezone.now()) - timedelta(days=settings.VORNEQ_RESEARCH_TRASH_DAYS)
    expired = ResearchProject.objects.filter(deleted_at__isnull=False, deleted_at__lt=before)
    return expired.count() if dry_run else _erase(expired, audit.TRASH_EXPIRED)


@transaction.atomic
def trash_ownerless(*, now=None, dry_run=False):
    """Projects nobody can open, because their identity belongs to no account any more.

    They go to the trash and not away at once: if an administrator only cut the link by
    mistake, the person finds them there for the usual time.
    """
    if not tables_exist():
        return 0
    now = now or timezone.now()
    nobody = Identity.objects.filter(user_binding__user__isnull=True)
    projects = ResearchProject.objects.filter(owner_identity__in=nobody, deleted_at__isnull=True)
    if dry_run:
        return projects.count()
    ids = list(projects.select_for_update().order_by("pk").values_list("pk", flat=True))
    ResearchProject.objects.filter(pk__in=ids).update(deleted_at=now, updated_at=now, revision=F("revision") + 1)
    audit.record_deletion(ids, audit.OWNERLESS)
    return len(ids)
