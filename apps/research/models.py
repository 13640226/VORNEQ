"""Research projects (K-01a), see docs/architecture/FORSCHUNGSPROJEKT_K01A_V1.md.

Private data. Deliberately not registered in the admin and not part of any search.
All writes go through ``services.ResearchService``.
"""
import uuid

from django.db import models
from django.db.models import Q


class ResearchProject(models.Model):
    """One question and the things its owner collected for it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_identity = models.ForeignKey(
        "core.Identity", on_delete=models.PROTECT, related_name="research_projects")
    title = models.CharField(max_length=200)
    question = models.TextField(blank=True)
    # Rises with every change of the project or its collection; see ``Conflict``.
    revision = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "id"]
        indexes = [
            models.Index(fields=["owner_identity", "deleted_at", "updated_at"], name="research_owner_list_idx"),
            models.Index(fields=["deleted_at"], name="research_deleted_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(title=""), name="research_title_not_empty"),
        ]

    def __str__(self):
        return str(self.pk)  # never the title: this text reaches logs and error reports


class ProjectItem(models.Model):
    """A reference to something the owner has elsewhere.

    It grants nothing and copies nothing: the app that owns the object decides at every
    display whether it may be seen, and a deleted object leaves no title behind.
    """

    class Kind(models.TextChoices):
        DOCUMENT = "document"
        NOTE = "note"
        CONVERSATION = "conversation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(ResearchProject, on_delete=models.CASCADE, related_name="items")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    object_id = models.CharField(max_length=36)
    comment = models.CharField(max_length=500, blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["project", "kind", "object_id"], name="research_item_unique"),
            models.CheckConstraint(
                condition=Q(kind__in=["document", "note", "conversation"]), name="research_item_kind_known"),
            models.CheckConstraint(condition=~Q(object_id=""), name="research_item_object_not_empty"),
        ]

    def __str__(self):
        return f"{self.kind}:{self.object_id}"
