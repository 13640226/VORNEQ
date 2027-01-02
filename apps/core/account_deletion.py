"""ACCOUNT-01: account deletion requested by the account holder.

Request: the account is deactivated at once and an append-only audit event is
written. Restore: an administrator sets the account to active again. Erasure:
the nightly ``privacy_purge`` removes personal data once the period is over.

The user row stays as a nameless placeholder. Append-only document, reputation
and cost records refer to it by number and must not be rewritten.
"""
import logging
from datetime import timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.ai_core.models import AIChatJob, AIConversation, AIImageJob
from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event
from apps.core.models import (
    Artifact, ArtifactBinding, ArtifactIdentityRole, Entitlement, Identity, IdentityHandle,
)
from apps.documents.models import Document, DocumentAccess, DocumentLifecycleState, RetentionHold
from apps.memory.models import MemoryConsent, MemoryRecord
from apps.music_studio.models import MusicProject
from apps.notes.models import Note
from apps.profiles.models import UserProfile
from apps.research import services as research_services
from marketplace.models import Product, ProductRelease

logger = logging.getLogger(__name__)

GRACE_DAYS = 14
REQUESTED = "account.deletion.requested"
CANCELLED = "account.deletion.cancelled"
COMPLETED = "account.deletion.completed"
EVENTS = (REQUESTED, CANCELLED, COMPLETED)

STAFF, PRODUCTS = "staff", "products"


class DeletionBlocked(Exception):
    """The request cannot be accepted; ``reason`` is STAFF or PRODUCTS."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Held(Exception):
    """Erasure has to wait; nothing of the account was changed in the database."""


def _record(name, user_id, outcome, reason, *, actor=None, **metadata):
    return record_audit_event(
        event_name=name,
        actor=actor or {"type": "system", "identifier": "account_deletion"},
        target={"type": "User", "identifier": user_id},
        outcome=outcome, reason_code=reason, metadata=metadata,
        retention_class=AuditEvent.RetentionClass.SECURITY,
    )


def _latest_event(user_id):
    return (AuditEvent.objects.filter(event_name__in=EVENTS, target__identifier=user_id)
            .order_by("-timestamp", "-pk").first())


def _due_at(event):
    # The period promised on the day of the request applies, not a later setting.
    return event.timestamp + timedelta(days=event.metadata["grace_days"])


def blocked_reason(user):
    """Why this account cannot be deleted by its holder right now, or None."""
    if user.is_staff or user.is_superuser:
        return STAFF
    products = Product.objects.filter(seller=user)
    if products.filter(is_published=True).exists():
        return PRODUCTS
    # Somebody else holds access to a product of this account.
    if Entitlement.objects.filter(product__in=products).exclude(user=user).exists():
        return PRODUCTS
    return None


def _delete_local_files(user):
    """Profile photo and product files are on the web server's own disk.

    The nightly job runs on another machine and cannot reach them, so they are
    removed with the request.
    """
    files = [profile.avatar for profile in UserProfile.objects.filter(user=user)]
    for product in Product.objects.filter(seller=user):
        files += [product.image, product.digital_file]
        files += [release.file for release in product.releases.all()]
    # A release usually names the same file as its product.
    files = list(dict.fromkeys((item.storage, item.name) for item in files if item))
    UserProfile.objects.filter(user=user).update(avatar="")
    Product.objects.filter(seller=user).update(image="", digital_file="")
    ProductRelease.objects.filter(product__seller=user).update(file="")

    def delete_files():
        for storage, name in files:
            try:
                storage.delete(name)
            except Exception as error:  # the account is already closed; report and go on
                logger.error("File of a closed account not deleted: %s", type(error).__name__)

    transaction.on_commit(delete_files)


@transaction.atomic
def request_deletion(user):
    """Close the account now; returns the time of the final deletion."""
    account = get_user_model().objects.select_for_update().get(pk=user.pk)
    reason = blocked_reason(account)
    if reason:
        raise DeletionBlocked(reason)
    account.is_active = False
    account.save(update_fields=["is_active"])
    event = _record(REQUESTED, account.pk, AuditEvent.Outcome.CHANGED, "ACCOUNT_HOLDER",
                    actor={"type": "user", "identifier": account.pk}, grace_days=GRACE_DAYS)
    _delete_local_files(account)
    return _due_at(event)


def cancel_if_pending(user_id):
    """An active account has no pending deletion."""
    event = _latest_event(user_id)
    if event is None or event.event_name != REQUESTED:
        return False
    _record(CANCELLED, user_id, AuditEvent.Outcome.REVOKED, "ACCOUNT_REACTIVATED", erased=False)
    return True


def _latest_events():
    latest = {}
    for event in AuditEvent.objects.filter(event_name__in=EVENTS).order_by("timestamp", "pk").iterator():
        latest[event.target["identifier"]] = event
    return latest


def erase_research_leftovers(*, dry_run=False):
    """Projects of accounts that were erased by a release which did not know projects yet.

    The nightly job is deployed separately and an account is erased only once, so a later
    run has to look again. An erased account can be made active again and later be closed
    without a request, so only projects unchanged since the erasure count. Returns their number.
    """
    if not research_services.tables_exist():
        return 0
    erased = {pk: event.timestamp for pk, event in _latest_events().items() if event.event_name == COMPLETED}
    identities = Identity.objects.filter(user_binding__user__in=erased, user_binding__user__is_active=False)
    return research_services.erase_unchanged_since(
        {pk: erased[user_id] for pk, user_id in identities.values_list("pk", "user_binding__user_id")}, dry_run=dry_run)


def due_account_ids(now=None):
    """Closed accounts whose latest event is a request with an expired period."""
    now, latest = now or timezone.now(), _latest_events()
    ids = [pk for pk, event in latest.items() if event.event_name == REQUESTED and _due_at(event) <= now]
    return list(get_user_model().objects.filter(pk__in=ids, is_active=False)
                .order_by("pk").values_list("pk", flat=True))


def _check_holds(user, identities):
    if blocked_reason(user):
        raise Held("blocked")
    if RetentionHold.objects.filter(document__owner_identity__in=identities, released_at__isnull=True).exists():
        raise Held("retention_hold")
    if (AIChatJob.objects.filter(owner=user, status__in=AIChatJob.ACTIVE).exists()
            or AIImageJob.objects.filter(owner=user, status__in=(AIImageJob.STATUS_QUEUED,
                                                                 AIImageJob.STATUS_RUNNING)).exists()):
        raise Held("running_job")


def _erase_ai(user):
    jobs = AIImageJob.objects.filter(owner=user)
    stored = list(jobs.exclude(storage_key="").values_list("pk", flat=True))
    if stored:
        from apps.ai_core.image_generation.storage import durable_storage_ready, image_storage
        if not durable_storage_ready():
            raise Held("image_storage")
        for pk in stored:
            # Same derived key as the download view; the row is never trusted alone.
            image_storage().delete(f"ai-generated/{user.pk}/{pk.hex}.png")
    # The job itself stays as a cost record without any content.
    jobs.update(prompt="", prompt_digest="", image_digest="", storage_key="")
    MemoryRecord.objects.filter(owner=user).delete()
    MemoryConsent.objects.filter(user=user).delete()
    AIConversation.objects.filter(owner=user).delete()


def _erase_documents(identities):
    documents = Document.objects.filter(owner_identity__in=identities)
    ids = list(documents.values_list("pk", flat=True))
    DocumentAccess.objects.filter(Q(document__in=ids) | Q(identity__in=identities)).delete()
    documents.update(
        title="deleted", content="", tags=[], is_active=False,
        lifecycle_state=DocumentLifecycleState.DEACTIVATED, previous_lifecycle_state=None,
        deletion_requested_at=None, deletion_requested_by=None,
    )
    bindings = ArtifactBinding.objects.filter(
        content_type=ContentType.objects.get_for_model(Document), object_id__in=[str(pk) for pk in ids])
    Artifact.objects.filter(binding__in=bindings).update(is_active=False, metadata={})


def _erase_notes(identities):
    owned = list(ArtifactIdentityRole.objects.filter(
        identity__in=identities, role=ArtifactIdentityRole.Role.OWNER).values_list("artifact_id", flat=True))
    notes = Note.objects.filter(artifact__in=owned)
    artifacts = list(notes.values_list("artifact_id", flat=True))
    notes.delete()
    Artifact.objects.filter(pk__in=artifacts).update(is_active=False)


def _erase_products(user):
    products = Product.objects.filter(seller=user)
    bindings = ArtifactBinding.objects.filter(
        content_type=ContentType.objects.get_for_model(Product),
        object_id__in=[str(pk) for pk in products.values_list("pk", flat=True)])
    Artifact.objects.filter(binding__in=bindings).update(is_active=False, metadata={})
    Entitlement.objects.filter(user=user).delete()
    products.delete()


def _erase_identity(user, identities):
    placeholder = f"deleted-{uuid4().hex}"
    for pk in identities:
        IdentityHandle.objects.filter(identity=pk).update(handle=f"deleted-{uuid4().hex[:20]}")
    Identity.objects.filter(pk__in=identities).update(
        display_name="Deleted account", is_active=False, metadata={})
    for model in (AccessAttempt, AccessFailureLog, AccessLog):
        names = {user.username, user.email} - {""}
        names |= set(EmailAddress.objects.filter(user=user).values_list("email", flat=True))
        for name in names:
            model.objects.filter(username__iexact=name).delete()
    # Admin history shows the name of the edited object.
    for model, ids in ((get_user_model(), [user.pk]), (Identity, identities)):
        LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(model),
                                object_id__in=[str(pk) for pk in ids]).update(object_repr=placeholder)
    SocialAccount.objects.filter(user=user).delete()
    EmailAddress.objects.filter(user=user).delete()
    UserProfile.objects.filter(user=user).delete()
    user.groups.clear()
    user.user_permissions.clear()
    user.username, user.email, user.first_name, user.last_name = placeholder, "", "", ""
    user.last_login = None
    user.set_unusable_password()
    user.save()


@transaction.atomic
def erase_account(user_id):
    """Remove the personal data of one due account, or raise Held."""
    user = get_user_model().objects.select_for_update().get(pk=user_id)
    if user.is_active:
        return False
    identities = list(Identity.objects.filter(user_binding__user=user).values_list("pk", flat=True))
    _check_holds(user, identities)
    _erase_documents(identities)
    _erase_notes(identities)
    _erase_products(user)
    MusicProject.objects.filter(owner=user).delete()
    research_services.erase_owned_by(identities)
    _erase_identity(user, identities)
    _record(COMPLETED, user_id, AuditEvent.Outcome.SUCCEEDED, "PERIOD_ENDED", erased=True)
    # Last step: files in the image storage cannot be rolled back.
    _erase_ai(user)
    return True


def purge_due_accounts(now=None):
    """Returns (erased, held, failed); one account never stops the others."""
    erased = held = failed = 0
    for user_id in due_account_ids(now):
        try:
            erased += erase_account(user_id)
        except Held as reason:
            logger.warning("Account erasure waits: %s", reason)
            if str(reason) == "retention_hold":
                held += 1
            else:
                failed += 1
        except DatabaseError:
            logger.error("Account erasure failed")
            failed += 1
        except Exception as error:  # image storage raises heterogeneous errors
            logger.error("Account erasure failed: %s", type(error).__name__)
            failed += 1
    return erased, held, failed
