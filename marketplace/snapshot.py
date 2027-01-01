"""What exactly a moderator has seen: page content and file, signed by the server.

The file link on the review page and the decision both carry this value, so the file that
is read, the file that is approved and the file that becomes a release are the same bytes.
"""
import hashlib
import json
from typing import NamedTuple

from django.core import signing

from .releases import ReleaseFileUnavailable, fingerprint

SALT = "marketplace.review"
SHOWN = ("seller_id", "title", "short_description", "description", "category", "tags", "version",
         "price", "image", "digital_file", "updated_at")


class Snapshot(NamedTuple):
    product: int
    moderator: int
    state: str
    sha256: str  # empty without a readable file
    size: int


def state(product):
    """Everything the page shows plus the last decision, so a used snapshot is never valid again."""
    last = product.reviews.order_by("-pk").values_list("pk", flat=True).first()
    values = [str(getattr(product, name)) for name in SHOWN] + [last]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def take(product, moderator):
    try:
        found = fingerprint(product.digital_file) if product.digital_file else ("", 0)
    except ReleaseFileUnavailable:
        found = ("", 0)
    return signing.dumps(Snapshot(product.pk, moderator.pk, state(product), *found), salt=SALT)


def read(value, product, moderator):
    """The snapshot, or None if it is not genuine or belongs to another product or person."""
    try:
        seen = Snapshot(*signing.loads(value or "", salt=SALT))
    except signing.BadSignature:
        return None
    return seen if (seen.product, seen.moderator) == (product.pk, moderator.pk) else None
