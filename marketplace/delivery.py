from pathlib import PurePosixPath

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache

from .models import Product
from .releases import deliverable_file


def _attachment(file):
    try:
        if not file.storage.exists(file.name):
            raise Http404("File not found.")
        handle = file.storage.open(file.name, "rb")
    except OSError as exc:
        raise Http404("File not found.") from exc
    return FileResponse(handle, as_attachment=True, filename=PurePosixPath(file.name).name)


@login_required
def download_product(request, product_id):
    """Deliver by access, not by sale state: see ``releases.deliverable_file``."""
    file = deliverable_file(request.user, get_object_or_404(Product, pk=product_id))
    if file is None:
        raise Http404("File not found.")
    return _attachment(file)


@never_cache
@staff_member_required
def review_file(request, pk):
    """The file a moderator is about to decide on; only while the product waits for review."""
    product = get_object_or_404(Product, pk=pk, status=Product.STATUS_PENDING)
    if not product.digital_file:
        raise Http404("File not found.")
    return _attachment(product.digital_file)
