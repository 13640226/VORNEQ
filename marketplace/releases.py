"""Releases of a product file, their delivery to people with access, and delivery holds.

Sale and delivery are separate: ``Product.status``/``is_published`` decide what is offered,
the release pinned to an entitlement decides what is delivered. Every function that writes
takes the product row lock, like ``grant_entitlement`` and the product form.
"""
import hashlib
import logging
import tempfile

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event
from apps.core.models import Entitlement
from apps.core.services.entitlement import has_valid_entitlement

from .models import DeliveryHold, Product, ProductRelease
from .publication import latest_valid_approval, transition_publication

logger = logging.getLogger(__name__)

CHUNK = 1024 * 1024
MEMORY_LIMIT = 4 * CHUNK  # per download; larger files wait in a temporary file


class ReleaseFileUnavailable(Exception):
    """The file cannot be read."""


class ReleaseFileChanged(Exception):
    """The file is not the one that was reviewed."""


def open_holds(product):
    return DeliveryHold.objects.filter(product_id=product.pk, lifted_at__isnull=True)


# ------------------------------------------------------------------
# Bytes
# ------------------------------------------------------------------

def _chunks(file):
    # Storage backends raise their own error types, so every failure counts as unreadable.
    try:
        with file.storage.open(file.name, "rb") as handle:
            while chunk := handle.read(CHUNK):
                yield chunk
    except Exception as error:
        # Neither name nor message: both may contain the storage address.
        logger.warning("Product file not readable: %s", type(error).__name__)
        raise ReleaseFileUnavailable from error


def fingerprint(file):
    digest, size = hashlib.sha256(), 0
    for chunk in _chunks(file):
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def verified_copy(file, expected):
    """A private copy whose bytes match ``expected`` (sha256, size); None skips the comparison.

    The copy itself is delivered. Opening the stored file again after a check would
    allow somebody to replace it in between.
    """
    digest, size = hashlib.sha256(), 0
    copy = tempfile.SpooledTemporaryFile(max_size=MEMORY_LIMIT)
    try:
        for chunk in _chunks(file):
            digest.update(chunk)
            size += len(chunk)
            if expected is not None and size > expected[1]:
                raise ReleaseFileChanged
            copy.write(chunk)
        if expected is not None and (digest.hexdigest(), size) != tuple(expected):
            raise ReleaseFileChanged
        copy.seek(0)
    except BaseException:
        copy.close()
        raise
    return copy


# ------------------------------------------------------------------
# Audit
# ------------------------------------------------------------------

def _audit_release(event_name, by, release, outcome, reason_code):
    record_audit_event(
        event_name=event_name,
        actor=by,
        target={"type": "ProductRelease", "identifier": release.pk},
        outcome=outcome,
        reason_code=reason_code,
        retention_class=AuditEvent.RetentionClass.SECURITY,
        metadata={"product_id": release.product_id, "number": release.number},
    )


def _audit_hold(event_name, actor, hold, outcome):
    record_audit_event(
        event_name=event_name,
        actor=_user(actor),
        target={"type": "DeliveryHold", "identifier": hold.pk},
        outcome=outcome,
        reason_code=f"HOLD_{hold.reason.upper()}",
        retention_class=AuditEvent.RetentionClass.SECURITY,
        metadata={"product_id": hold.product_id},
    )


def _user(actor):
    return {"type": "user", "identifier": actor.pk}


# ------------------------------------------------------------------
# Releases
# ------------------------------------------------------------------

def _create(product, review, found, *, by, file_reviewed):
    last = product.current_release()
    release = ProductRelease.objects.create(
        product=product, number=last.number + 1 if last else 1, file=product.digital_file.name,
        sha256=found[0], size=found[1], review=review, file_reviewed=file_reviewed,
    )
    _audit_release("marketplace.release.created", by, release, AuditEvent.Outcome.CREATED,
                   "FILE_APPROVED" if file_reviewed else "HISTORICAL_FILE_UNVERIFIED")
    return release


def _pin(release):
    return Entitlement.objects.filter(product_id=release.product_id, release__isnull=True).update(release=release)


def _approved_file(product_id):
    product = Product.objects.select_for_update().get(pk=product_id)
    review = latest_valid_approval(product)
    if product.status != Product.STATUS_APPROVED or review is None or not product.digital_file:
        return product, None
    return product, review


@transaction.atomic
def record_release(product_id, *, actor, seen):
    """Turn the file that was just reviewed into a release and pin access that has none yet.

    ``seen`` is the moderator's snapshot; other bytes raise ``ReleaseFileChanged``. Returns
    None if the product has no file or no valid approval. The same file is not released
    twice. Approval lifts a moderation hold.
    """
    product, review = _approved_file(product_id)
    if review is None:
        return None
    found = fingerprint(product.digital_file)
    if found != (seen.sha256, seen.size):
        raise ReleaseFileChanged
    release = product.current_release()
    if release is None or (release.file.name, release.sha256, release.file_reviewed) != (
        product.digital_file.name, found[0], True
    ):
        release = _create(product, review, found, by=_user(actor), file_reviewed=True)
    for hold in open_holds(product).filter(reason=DeliveryHold.MODERATION):
        _lift(hold, actor)
    _pin(release)
    return release


@transaction.atomic
def record_historical_release(product_id):
    """Freeze the present file of a product approved by code that knows no releases.

    That is every product from before this table, and a new file approved during a rollback.

    Access continues and the bytes cannot change any more, but the release is marked:
    that the moderator saw these bytes cannot be proven. Access that already has a release
    keeps it. None if there is nothing to do.
    """
    product, review = _approved_file(product_id)
    if review is None:
        return None
    if (present := product.release_of_present_file()) is not None:
        return present if _pin(present) else None
    release = _create(product, review, fingerprint(product.digital_file),
                      by={"type": "system", "identifier": "release-backfill"}, file_reviewed=False)
    _pin(release)
    return release


# ------------------------------------------------------------------
# Holds
# ------------------------------------------------------------------

def may_stop(user, reason):
    """Moderation belongs to changing products; security and legal have their own permission."""
    permission = "change_product" if reason == DeliveryHold.MODERATION else f"place_{reason}_hold"
    return user.is_active and user.is_staff and user.has_perm(f"marketplace.{permission}")


def may_lift(user, reason):
    """A moderation hold ends with a new approval; lifting it without one needs a superuser."""
    if reason == DeliveryHold.MODERATION:
        return user.is_active and user.is_superuser
    return user.is_active and user.is_staff and user.has_perm(f"marketplace.lift_{reason}_hold")


@transaction.atomic
def stop_delivery(*, actor, product_ids, reason):
    """Stop new downloads of these products for everyone and end their sale.

    Reasons are independent: each has its own hold, none replaces or hides another.
    """
    if reason not in dict(DeliveryHold.REASON_CHOICES):
        raise ValueError("Unsupported hold reason")
    if not may_stop(actor, reason):
        raise PermissionDenied("Stopping delivery for this reason requires its permission.")
    ids = list(Product.objects.select_for_update().filter(pk__in=product_ids).order_by("pk").values_list("pk", flat=True))
    transition_publication(
        actor=actor, product_ids=ids, publish=False, reason_code="PRODUCT_RESET", staff_revoke=True)
    if reason != DeliveryHold.MODERATION:
        # See DeliveryHold: also stops code that does not know holds, for example after a rollback.
        Product.objects.filter(pk__in=ids).update(status=Product.STATUS_REJECTED)
    held = set(DeliveryHold.objects.filter(
        product_id__in=ids, reason=reason, lifted_at__isnull=True).values_list("product_id", flat=True))
    for pk in ids:
        if pk not in held:
            hold = DeliveryHold.objects.create(product_id=pk, reason=reason)
            _audit_hold("marketplace.delivery.stopped", actor, hold, AuditEvent.Outcome.REVOKED)
    return len(ids) - len(held)


def _lift(hold, actor):
    hold.lifted_at = timezone.now()
    hold.save(update_fields=["lifted_at"])
    _audit_hold("marketplace.delivery.restored", actor, hold, AuditEvent.Outcome.CHANGED)


@transaction.atomic
def lift_holds(*, actor, hold_ids):
    """Lift exactly these holds. Any other hold, also one placed meanwhile, keeps delivery stopped.

    All or nothing: one hold without permission refuses the whole request.
    """
    products = DeliveryHold.objects.filter(pk__in=hold_ids).values("product_id")
    list(Product.objects.select_for_update().filter(pk__in=products).order_by("pk").values_list("pk", flat=True))
    holds = list(DeliveryHold.objects.filter(pk__in=hold_ids, lifted_at__isnull=True).order_by("pk"))
    if not all(may_lift(actor, hold.reason) for hold in holds):
        raise PermissionDenied("Lifting this hold requires its permission.")
    for hold in holds:
        _lift(hold, actor)
    return len(holds)


# ------------------------------------------------------------------
# Delivery
# ------------------------------------------------------------------

def deliverable(user, product):
    """(file, release) this person may download now, or None."""
    if not has_valid_entitlement(user, product) or open_holds(product).exists():
        return None
    entitlement = Entitlement.objects.select_related("release").get(user=user, product=product)
    release = entitlement.release or product.release_of_present_file()
    if release is not None:
        if release.product_id != product.pk:
            # Its own holds and entitlements were never asked. Nothing in this code creates this.
            logger.error("Entitlement %s names a release of another product", entitlement.pk)
            return None
        return (release.file, release) if release.file else None
    # A file approved by code without releases: the former rule, until the backfill has run.
    return (product.digital_file, None) if product.is_public and product.digital_file else None


def open_delivery(user, product_id):
    """Verified bytes for this person, ready to send, with their file name; or None.

    Access and holds are read again after the (possibly slow) copy. A hold therefore stops
    every download whose response has not started yet. A running transfer is not cancelled.
    """
    allowed = deliverable(user, Product.objects.get(pk=product_id))
    if allowed is None:
        return None
    file, release = allowed
    try:
        copy = verified_copy(file, (release.sha256, release.size) if release else None)
    except ReleaseFileUnavailable:
        return None
    except ReleaseFileChanged:
        _audit_release("marketplace.delivery.integrity_failed", {"type": "system", "identifier": "delivery"},
                       release, AuditEvent.Outcome.DENIED, "FILE_CHANGED")
        return None
    try:
        unchanged = deliverable(user, Product.objects.get(pk=product_id)) == allowed
    except BaseException:
        copy.close()
        raise
    if not unchanged:
        copy.close()
        return None
    return copy, file.name
