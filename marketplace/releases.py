"""Reviewed releases of a product file and their delivery to people with access.

Sale and delivery are separate: ``Product.status``/``is_published`` decide what is offered,
the release pinned to an entitlement decides what is delivered. Every function that writes
expects or takes the product row lock, like ``grant_entitlement`` and the product form.
"""
import hashlib

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event
from apps.core.models import Entitlement
from apps.core.services.entitlement import has_valid_entitlement

from .models import Product, ProductRelease
from .publication import latest_valid_approval, transition_publication


class ReleaseFileUnavailable(Exception):
    """The file that was approved cannot be read, so it cannot become a release."""


def current_release(product):
    return product.releases.order_by("-number").first()


def _fingerprint(file):
    digest, size = hashlib.sha256(), 0
    try:
        with file.storage.open(file.name, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
    except OSError as error:
        raise ReleaseFileUnavailable(file.name) from error
    return digest.hexdigest(), size


def _audit(event_name, actor, release, outcome, reason_code):
    record_audit_event(
        event_name=event_name,
        actor=actor,
        target={"type": "ProductRelease", "identifier": release.pk},
        outcome=outcome,
        reason_code=reason_code,
        retention_class=AuditEvent.RetentionClass.SECURITY,
        metadata={"product_id": release.product_id, "number": release.number},
    )


def _user(actor):
    return {"type": "user", "identifier": actor.pk}


@transaction.atomic
def record_release(product_id, *, actor=None):
    """Turn the approved file into a release and pin access that has none yet.

    Returns None if the product has no file or no valid approval. The same file is not
    released twice; approving it again only lifts a moderation hold.
    """
    product = Product.objects.select_for_update().get(pk=product_id)
    review = latest_valid_approval(product)
    if product.status != Product.STATUS_APPROVED or review is None or not product.digital_file:
        return None
    by = _user(actor) if actor else {"type": "system", "identifier": "release-backfill"}
    sha256, size = _fingerprint(product.digital_file)
    release = current_release(product)
    if release is None or (release.file.name, release.sha256) != (product.digital_file.name, sha256):
        release = ProductRelease.objects.create(
            product=product, number=release.number + 1 if release else 1, file=product.digital_file.name,
            sha256=sha256, size=size, review=review,
        )
        _audit("marketplace.release.created", by, release, AuditEvent.Outcome.CREATED, "FILE_APPROVED")
    elif release.hold_reason == ProductRelease.HOLD_MODERATION:
        _lift(release, by)
    Entitlement.objects.filter(product=product, release__isnull=True).update(release=release)
    return release


def _lift(release, by):
    reason = release.hold_reason
    release.hold_reason, release.held_at = "", None
    release.save(update_fields=["hold_reason", "held_at"])
    _audit("marketplace.delivery.restored", by, release, AuditEvent.Outcome.CHANGED, f"HOLD_{reason.upper()}")


@transaction.atomic
def stop_delivery(*, actor, product_ids, reason):
    """Stop delivery of every release at once, for everyone. Also ends the sale."""
    if not (actor.is_active and actor.is_staff):
        raise PermissionDenied("Stopping delivery requires staff.")
    if reason not in dict(ProductRelease.HOLD_CHOICES):
        raise ValueError("Unsupported hold reason")
    ids = list(Product.objects.select_for_update().filter(pk__in=product_ids).order_by("pk").values_list("pk", flat=True))
    transition_publication(
        actor=actor, product_ids=ids, publish=False, reason_code="PRODUCT_RESET", staff_revoke=True)
    count = 0
    for release in ProductRelease.objects.filter(product_id__in=ids).order_by("pk"):
        # A security or legal hold is never weakened to a moderation hold.
        if release.hold_reason == reason or (release.hold_reason and reason == ProductRelease.HOLD_MODERATION):
            continue
        release.hold_reason, release.held_at = reason, timezone.now()
        release.save(update_fields=["hold_reason", "held_at"])
        _audit("marketplace.delivery.stopped", _user(actor), release, AuditEvent.Outcome.REVOKED,
               f"HOLD_{reason.upper()}")
        count += 1
    return count


@transaction.atomic
def restore_delivery(*, actor, release_ids):
    """Lift any hold. A superuser decision, because it hands the file out again."""
    if not (actor.is_active and actor.is_superuser):
        raise PermissionDenied("Restoring delivery requires a superuser.")
    products = ProductRelease.objects.filter(pk__in=release_ids).values("product_id")
    list(Product.objects.select_for_update().filter(pk__in=products).order_by("pk").values_list("pk", flat=True))
    held = ProductRelease.objects.filter(pk__in=release_ids).exclude(hold_reason="").order_by("pk")
    count = 0
    for release in held:
        _lift(release, _user(actor))
        count += 1
    return count


def deliverable_file(user, product):
    """The file this person may download now, or None."""
    if not has_valid_entitlement(user, product):
        return None
    entitlement = Entitlement.objects.select_related("release").get(user=user, product=product)
    release = entitlement.release or current_release(product)
    if release is not None:
        return release.file if release.file and not release.hold_reason else None
    # Products approved before releases existed: the former rule, until the backfill has run.
    return product.digital_file if product.is_public and product.digital_file else None
