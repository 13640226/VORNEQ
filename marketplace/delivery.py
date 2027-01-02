from pathlib import PurePosixPath

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from . import snapshot
from .models import Product
from .releases import ReleaseFileChanged, ReleaseFileUnavailable, open_delivery, verified_copy


def _attachment(copy, name):
    return FileResponse(copy, as_attachment=True, filename=PurePosixPath(name).name)


@never_cache
@login_required
def download_product(request, product_id):
    """Deliver by access, not by sale state: see ``releases.open_delivery``."""
    get_object_or_404(Product, pk=product_id)
    found = open_delivery(request.user, product_id)
    if found is None:
        raise Http404("File not found.")
    return _attachment(*found)


@never_cache
@staff_member_required
def review_file(request, pk):
    """Exactly the file the open review page stands for; only while the product waits for review."""
    product = get_object_or_404(Product, pk=pk, status=Product.STATUS_PENDING)
    if not product.digital_file:
        raise Http404("File not found.")
    seen = snapshot.read(request.GET.get("seen"), product, request.user)
    try:
        if seen is None or seen.state != snapshot.state(product):
            raise ReleaseFileChanged
        copy = verified_copy(product.digital_file, (seen.sha256, seen.size))
    except ReleaseFileUnavailable as error:
        raise Http404("File not found.") from error
    except ReleaseFileChanged:
        messages.error(request, _("The seller changed this product meanwhile. Please check it again."))
        return redirect("marketplace:review_product", pk=pk)
    return _attachment(copy, product.digital_file.name)
