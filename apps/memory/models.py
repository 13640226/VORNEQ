"""MEMORY-01 models.

Privacy: memory content is never logged, never written to audit metadata and
never registered in Django admin (same policy as AIConversation). Every query
MUST be owner-bound (see apps.memory.services).
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class MemoryConsent(models.Model):
    """Persistent, versioned consent. The row is also the per-user lock that
    serializes quota, consent and deduplication decisions (PostgreSQL row lock).
    """

    NOT_GRANTED = "not_granted"
    GRANTED = "granted"
    REVOKED = "revoked"
    STATES = [(NOT_GRANTED, NOT_GRANTED), (GRANTED, GRANTED), (REVOKED, REVOKED)]
    POLICY_VERSION = 1

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="memory_consent")
    state = models.CharField(max_length=12, choices=STATES, default=NOT_GRANTED)
    policy_version = models.PositiveSmallIntegerField(default=0)
    granted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(state__in=["not_granted", "granted", "revoked"]),
                                   name="memory_consent_state_valid"),
        ]

    @property
    def is_valid_grant(self):
        return self.state == self.GRANTED and self.policy_version == self.POLICY_VERSION


class MemoryRecord(models.Model):
    SCOPE_USER = "user"
    SCOPE_CONVERSATION = "conversation"
    SCOPES = [(SCOPE_USER, SCOPE_USER), (SCOPE_CONVERSATION, SCOPE_CONVERSATION)]
    SOURCE_MANUAL = "manual"
    SOURCES = [(SOURCE_MANUAL, SOURCE_MANUAL)]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name="memory_records")
    scope = models.CharField(max_length=16, choices=SCOPES, default=SCOPE_USER)
    conversation = models.ForeignKey("ai_core.AIConversation", on_delete=models.CASCADE,
                                     null=True, blank=True, related_name="memory_records")
    content = models.TextField()
    content_hash = models.CharField(max_length=64)
    search_text = models.TextField()
    tags = models.JSONField(default=list, blank=True)
    importance = models.PositiveSmallIntegerField(default=5)
    # Provenance: origin of the record (MVP: manual only) and a bounded opaque reference.
    source_type = models.CharField(max_length=16, choices=SOURCES, default=SOURCE_MANUAL)
    source_ref = models.CharField(max_length=128, blank=True, default="")
    # Bytes charged against the owner's quota (content + tags + source_ref).
    stored_bytes = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner", "deleted_at", "scope"], name="memory_owner_live_idx"),
            models.Index(fields=["owner", "conversation"], name="memory_owner_conv_idx"),
            models.Index(fields=["expires_at"], name="memory_expires_idx"),
            models.Index(fields=["deleted_at"], name="memory_deleted_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(Q(scope="user", conversation__isnull=True)
                           | Q(scope="conversation", conversation__isnull=False)),
                name="memory_scope_conversation_valid"),
            models.CheckConstraint(condition=Q(importance__lte=10), name="memory_importance_range"),
            models.CheckConstraint(condition=Q(source_type__in=["manual"]), name="memory_source_type_valid"),
            # Deduplication policy: identical normalized content may exist once per
            # live user scope and once per live conversation scope; different scopes
            # never block each other. Trashed rows do not block re-creation.
            models.UniqueConstraint(fields=["owner", "content_hash"],
                                    condition=Q(scope="user", deleted_at__isnull=True),
                                    name="memory_unique_live_user"),
            models.UniqueConstraint(fields=["owner", "conversation", "content_hash"],
                                    condition=Q(scope="conversation", deleted_at__isnull=True),
                                    name="memory_unique_live_conversation"),
        ]
