from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import BooleanField, Case, Q, Value, When
from django.utils import timezone

from apps.core.models import Identity

from .artifact_sync import DocumentArtifactSync
from .audit_service import CAPABILITY_READ_AUDIT_SOURCE, RESEARCH_EXPORT_AUDIT_SOURCE, DocumentAuditService
from .identity_resolver import IdentityResolver
from .models import (
    Document,
    DocumentAccess,
    DocumentAuditLog,
    DocumentLifecycleState,
    DocumentPreviousLifecycleState,
)


class DocumentService:
    """Domain service for Documents CRUD and identity-based authorization."""

    OWNER_ROLE = "owner"
    READ_ROLES = {OWNER_ROLE, DocumentAccess.Role.EDITOR, DocumentAccess.Role.VIEWER}
    WRITE_ROLES = {OWNER_ROLE, DocumentAccess.Role.EDITOR}

    @classmethod
    def _role_for(cls, *, user, document):
        identity = IdentityResolver.resolve(user)
        if identity.pk == document.owner_identity_id:
            return cls.OWNER_ROLE
        try:
            return DocumentAccess.objects.only("role").get(
                document=document,
                identity=identity,
            ).role
        except DocumentAccess.DoesNotExist:
            return None

    @classmethod
    def can_read(cls, *, user, document):
        """Domain-owned read-role decision for the capability; fail closed.

        The separate document lifecycle/active check remains mandatory in the
        calling read path. This method does not alter existing Documents CRUD.
        """
        try:
            identity = IdentityResolver.resolve(user)
        except PermissionDenied:
            return False
        if not identity.is_active:
            return False
        return cls._role_for(user=user, document=document) in cls.READ_ROLES

    @classmethod
    def _require_role(cls, *, user, document, allowed_roles):
        role = cls._role_for(user=user, document=document)
        if role not in allowed_roles:
            raise PermissionDenied("You do not have permission to perform this action.")
        return role

    @staticmethod
    def _get_active_document(document_id):
        try:
            return Document.objects.get(pk=document_id, is_active=True)
        except Document.DoesNotExist as exc:
            raise PermissionDenied("Document is unavailable or inaccessible.") from exc

    @staticmethod
    def _get_document(document_id):
        try:
            return Document.objects.get(pk=document_id)
        except Document.DoesNotExist as exc:
            raise PermissionDenied("Document is unavailable or inaccessible.") from exc

    @classmethod
    @transaction.atomic
    def create_document(cls, *, user, title, content="", tags=None):
        identity = IdentityResolver.resolve(user)
        document = Document(
            title=title,
            content=content,
            tags=[] if tags is None else tags,
            created_by=user,
            owner_identity=identity,
        )
        document.full_clean()
        document.save()
        DocumentArtifactSync.create(document=document, user=user)
        DocumentAuditService.record(
            document=document,
            actor_identity=identity,
            event_type=DocumentAuditLog.EventType.CREATED,
        )
        return document

    @classmethod
    @transaction.atomic
    def get_document(cls, *, user, document_id):
        document = cls._get_active_document(document_id)
        cls._require_role(user=user, document=document, allowed_roles=cls.READ_ROLES)
        DocumentAuditService.record(
            document=document,
            actor_identity=IdentityResolver.resolve(user),
            event_type=DocumentAuditLog.EventType.VIEWED,
        )
        return document

    @classmethod
    def list_documents(cls, *, user):
        identity = IdentityResolver.resolve(user)
        return Document.objects.filter(is_active=True).filter(
            Q(owner_identity=identity)
            | Q(
                access_entries__identity=identity,
                access_entries__role__in={
                    DocumentAccess.Role.EDITOR,
                    DocumentAccess.Role.VIEWER,
                },
            )
        ).distinct()

    @classmethod
    def owned_documents(cls, *, user):
        """Active documents this user owns; documents others share are not included."""
        return Document.objects.filter(is_active=True, owner_identity=IdentityResolver.resolve(user))

    @classmethod
    def record_research_export(cls, *, user, documents):
        """Every read of a text is recorded, also when it leaves with a research project."""
        identity = IdentityResolver.resolve(user)
        for document in documents:
            DocumentAuditService.record(
                document=document, actor_identity=identity, event_type=DocumentAuditLog.EventType.VIEWED,
                metadata={"source": RESEARCH_EXPORT_AUDIT_SOURCE})

    @classmethod
    def owned_titles(cls, *, user, document_ids):
        """{id as text: title} of those documents that are active and owned, not only shared."""
        return {str(pk): title for pk, title in
                cls.owned_documents(user=user).filter(pk__in=document_ids).values_list("pk", "title")}

    @classmethod
    def personal_home_recent_documents(cls, *, user, limit=5):
        """Return currently readable documents ordered by creation time."""
        if limit <= 0:
            return []
        return list(cls.list_documents(user=user).order_by("-created_at", "-id")[:limit])

    @classmethod
    def personal_home_recently_viewed(cls, *, user, limit=5):
        """Return distinct, currently readable documents by the user's latest views."""
        if limit <= 0:
            return []

        identity = IdentityResolver.resolve(user)
        readable_ids = cls.list_documents(user=user).values("pk")
        view_events = (
            DocumentAuditLog.objects.filter(
                actor_identity=identity,
                event_type=DocumentAuditLog.EventType.VIEWED,
                document__is_active=True,
                document_id__in=readable_ids,
            )
            # Explicit CASE avoids NULL/missing-JSON-key semantics of exclude().
            # Legacy VIEWED events with metadata={} stay included on SQLite
            # and PostgreSQL. Only positively marked reads without opening vanish.
            .annotate(
                _is_capability_read=Case(
                    When(metadata__source__in=(CAPABILITY_READ_AUDIT_SOURCE, RESEARCH_EXPORT_AUDIT_SOURCE), then=Value(True)),
                    default=Value(False),
                    output_field=BooleanField(),
                )
            )
            .filter(_is_capability_read=False)
            .select_related("document")
            .order_by("-timestamp", "-id")
        )

        documents = []
        seen_document_ids = set()
        for event in view_events.iterator():
            if event.document_id in seen_document_ids:
                continue
            seen_document_ids.add(event.document_id)
            documents.append(event.document)
            if len(documents) >= limit:
                break
        return documents

    @classmethod
    @transaction.atomic
    def update_document(cls, *, user, document_id, title=None, content=None, tags=None):
        document = cls._get_active_document(document_id)
        cls._require_role(user=user, document=document, allowed_roles=cls.WRITE_ROLES)

        update_fields = []
        if title is not None:
            document.title = title
            update_fields.append("title")
        if content is not None:
            document.content = content
            update_fields.append("content")
        if tags is not None:
            document.tags = tags
            update_fields.append("tags")

        if update_fields:
            document.full_clean()
            document.save(update_fields=[*update_fields, "updated_at"])
            if {"title", "tags"}.intersection(update_fields):
                DocumentArtifactSync.update(document=document)
            DocumentAuditService.record(
                document=document,
                actor_identity=IdentityResolver.resolve(user),
                event_type=DocumentAuditLog.EventType.UPDATED,
                metadata={"changed_fields": sorted(update_fields)},
            )
        return document

    @classmethod
    @transaction.atomic
    def share_document(cls, *, user, document_id, collaborator, role):
        document = cls._get_active_document(document_id)
        cls._require_role(
            user=user,
            document=document,
            allowed_roles={cls.OWNER_ROLE},
        )
        actor_identity = IdentityResolver.resolve(user)
        collaborator_identity = IdentityResolver.resolve_subject(collaborator)

        if collaborator_identity.pk == document.owner_identity_id:
            raise ValidationError("The document owner cannot be added as a collaborator.")
        if (
            getattr(collaborator, "is_active", False) is not True
            or collaborator_identity.is_active is not True
            or collaborator_identity.kind != Identity.Kind.HUMAN
        ):
            raise ValidationError("This collaborator cannot receive access.")
        if role not in {DocumentAccess.Role.EDITOR, DocumentAccess.Role.VIEWER}:
            raise ValidationError("Shared access role must be editor or viewer.")

        access, created = DocumentAccess.objects.get_or_create(
            document=document,
            identity=collaborator_identity,
            defaults={"role": role, "granted_by": user},
        )
        if created:
            access.full_clean()
        elif access.role != role or access.granted_by_id != user.pk:
            access.role = role
            access.granted_by = user
            access.full_clean()
            access.save(update_fields=["role", "granted_by", "updated_at"])

        DocumentAuditService.record(
            document=document,
            actor_identity=actor_identity,
            event_type=DocumentAuditLog.EventType.SHARED,
            metadata={
                "target_identity": str(collaborator_identity.pk),
                "role": role,
            },
        )
        return access

    @classmethod
    @transaction.atomic
    def revoke_access(cls, *, user, document_id, collaborator):
        document = cls._get_active_document(document_id)
        cls._require_role(
            user=user,
            document=document,
            allowed_roles={cls.OWNER_ROLE},
        )
        actor_identity = IdentityResolver.resolve(user)
        # Target lookup only: an owner must be able to revoke an inactive collaborator.
        collaborator_identity = IdentityResolver.resolve_subject(collaborator)
        if collaborator_identity.pk == document.owner_identity_id:
            raise ValidationError("Owner access cannot be revoked.")

        access = DocumentAccess.objects.filter(
            document=document,
            identity=collaborator_identity,
        ).first()
        if access is None:
            return

        previous_role = access.role
        access.delete()
        DocumentAuditService.record(
            document=document,
            actor_identity=actor_identity,
            event_type=DocumentAuditLog.EventType.REVOKED,
            metadata={
                "target_identity": str(collaborator_identity.pk),
                "previous_role": previous_role,
            },
        )

    @classmethod
    @transaction.atomic
    def deactivate_document(cls, *, user, document_id):
        document = cls._get_active_document(document_id)
        cls._require_role(
            user=user,
            document=document,
            allowed_roles={cls.OWNER_ROLE},
        )
        actor_identity = IdentityResolver.resolve(user)
        document.is_active = False
        document.lifecycle_state = DocumentLifecycleState.DEACTIVATED
        document.full_clean()
        document.save(update_fields=["is_active", "lifecycle_state", "updated_at"])
        DocumentArtifactSync.deactivate(document=document)
        DocumentAuditService.record(
            document=document,
            actor_identity=actor_identity,
            event_type=DocumentAuditLog.EventType.DEACTIVATED,
        )
        return document

    @classmethod
    @transaction.atomic
    def request_deletion(cls, *, user, document_id):
        document = cls._get_document(document_id)
        cls._require_role(
            user=user,
            document=document,
            allowed_roles={cls.OWNER_ROLE},
        )
        if document.lifecycle_state not in {
            DocumentLifecycleState.ACTIVE,
            DocumentLifecycleState.DEACTIVATED,
        }:
            raise ValidationError("Document cannot enter pending deletion from its current state.")

        actor_identity = IdentityResolver.resolve(user)
        previous_state = document.lifecycle_state
        document.previous_lifecycle_state = previous_state
        document.lifecycle_state = DocumentLifecycleState.PENDING_DELETION
        document.deletion_requested_at = timezone.now()
        document.deletion_requested_by = actor_identity
        document.is_active = False
        document.full_clean()
        document.save(
            update_fields=[
                "previous_lifecycle_state",
                "lifecycle_state",
                "deletion_requested_at",
                "deletion_requested_by",
                "is_active",
                "updated_at",
            ]
        )
        if previous_state == DocumentLifecycleState.ACTIVE:
            DocumentArtifactSync.deactivate(document=document)
        DocumentAuditService.record(
            document=document,
            actor_identity=actor_identity,
            event_type=DocumentAuditLog.EventType.DELETION_REQUESTED,
            metadata={"previous_lifecycle_state": previous_state},
        )
        return document

    @classmethod
    @transaction.atomic
    def cancel_deletion(cls, *, user, document_id):
        document = cls._get_document(document_id)
        cls._require_role(
            user=user,
            document=document,
            allowed_roles={cls.OWNER_ROLE},
        )
        if document.lifecycle_state != DocumentLifecycleState.PENDING_DELETION:
            raise ValidationError("Only a pending deletion request can be cancelled.")
        if document.previous_lifecycle_state not in {
            DocumentPreviousLifecycleState.ACTIVE,
            DocumentPreviousLifecycleState.DEACTIVATED,
        }:
            raise ValidationError("Pending deletion is missing its previous lifecycle state.")

        actor_identity = IdentityResolver.resolve(user)
        restored_state = document.previous_lifecycle_state
        document.lifecycle_state = restored_state
        document.previous_lifecycle_state = None
        document.deletion_requested_at = None
        document.deletion_requested_by = None
        document.is_active = restored_state == DocumentPreviousLifecycleState.ACTIVE
        document.full_clean()
        document.save(
            update_fields=[
                "lifecycle_state",
                "previous_lifecycle_state",
                "deletion_requested_at",
                "deletion_requested_by",
                "is_active",
                "updated_at",
            ]
        )
        if document.is_active:
            DocumentArtifactSync.reactivate(document=document)
        DocumentAuditService.record(
            document=document,
            actor_identity=actor_identity,
            event_type=DocumentAuditLog.EventType.DELETION_CANCELLED,
            metadata={"restored_lifecycle_state": restored_state},
        )
        return document

    @classmethod
    def get_audit_history(cls, *, user, document_id):
        document = cls._get_document(document_id)
        cls._require_role(user=user, document=document, allowed_roles=cls.READ_ROLES)
        return DocumentAuditService.history_for_document(document=document)
